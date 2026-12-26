# Architecture

## Overview

```mermaid
flowchart LR
    UI["Next.js interface"] -- "REST and SSE" --> API["FastAPI routers"]
    API --> ING["Ingestion service<br/>one background worker"]
    API --> RET["Retrieval service"]
    API --> CHAT["Chat service"]
    API --> RUNS["Run service<br/>evaluation, benchmark"]
    CHAT --> RET
    CHAT --> LLM["Ollama or an<br/>OpenAI-compatible server"]
    RUNS --> ISO["Isolated in-memory corpus"]
    ING --> IDX
    RET --> IDX["Corpus index"]
    IDX --> FAISS[("FAISS")]
    IDX --> BM25[("BM25")]
    IDX --> SQL[("SQLite")]
    ING --> M["Model registry"]
    RET --> M
    ISO --> M
```

One process serves everything. There is no message broker and no separate vector database,
because a single-user application on one machine gains nothing from them.

## Where things are

| Path in `backend/app` | Responsibility |
|---|---|
| `core/container.py` | Creates every service once at startup. The only place with wiring. |
| `core/config.py`, `core/settings_store.py` | Fixed configuration from the environment; settings changeable at runtime, stored in SQLite |
| `core/model_registry.py` | Loads models on first use and shares them |
| `ingestion/` | `validation`, `convert` (Word, HTML, text and CSV to Markdown), `extractors`, `layout` (columns and tables in PDFs), `cleaning`, `chunking`, `pipeline` (one file, no state), `service` (queue and lifecycle) |
| `embeddings/`, `reranking/` | A protocol and one implementation each |
| `retrieval/` | `text` (tokenizer), `vector_store` (protocol), `faiss_store`, `bm25`, `fusion`, `index` (keeps them in step), `engine` (the four strategies) |
| `generation/` | `context` (prompt), `citations` (checking), `rewrite` (follow-ups), `providers/`, `service` |
| `conversations/` | Keeping, searching, exporting and deleting conversations |
| `evaluation/` | `metrics`, `statistics`, `dataset`, `corpus`, `faithfulness`, `runner`, `runs` (history) |
| `benchmarking/` | `runner`, `environment`, `export` |
| `api/` | Routers, middleware and error mapping. No logic. |
| `mcp.py`, `backup.py` | Separate programs: access for other programs, backup and restore |

The frontend's API types in `frontend/types/api.d.ts` are generated from the backend's OpenAPI
schema with `make types`, so a changed field breaks the type check instead of the page.

## Decisions

### SQLite is the source of truth

FAISS and BM25 can always be rebuilt from the chunk table. A document is replaced in this order:
the database transaction, then the in-memory indexes, then the index files. If the process dies in
between, the next start compares the ids in all three and repairs the difference
(`CorpusIndex.open`). Making lost vectors again can take minutes, so it happens after the server has started. Every batch
is saved, what is ready can be searched, and the interface shows how far it is. Files are written under a temporary name and renamed, so they are never half
written. Chunk row ids are never reused, which rules out a leftover vector pointing to the wrong
text.

### An upgrade never costs a library

`database/migrations.py` holds one function per schema change, and `PRAGMA user_version` counts how many a
library has seen. Before the first change the file is copied to `data/backups/` through SQLite's backup API. All
pending migrations then run in one transaction, so a failure leaves the library as it was. A library written by a
newer version is refused instead of being damaged. A new library is created from the tables directly, and a test
checks that both ways lead to the same schema. Alembic would add configuration and a second description of the
schema without adding anything one database on one machine needs.

The backup contains everything the library contains, including a saved API key. It is readable only by you.

### Documents know how they were built

Each document records the embedding model, the chunking settings and the version of the pipeline it was indexed
with. Comparing them with the current settings tells which documents a rebuild would change, and why.

### From a sentence back to its page

A citation is only useful if it leads to the place it came from. Cleaning joins lines, drops hyphens and
replaces ligatures, so an offset in the cleaned text says nothing about the original. Extraction therefore keeps a
map from the cleaned text to the printed characters of a PDF or to the lines of a Markdown file
(`ingestion/positions.py`), and every chunk stores where it is: rectangles as shares of the displayed page, or line
ranges.

The rule is that a mark is exactly right or missing. If cleaned and printed characters do not agree, the chunk has
no position and only the page is shown. The tests read the text back from under the stored rectangles and compare
it with the chunk, also on rotated pages.

Chunks from 1.0 have no positions. Indexing a document again adds them, and vectors of chunks whose text did not
change are reused, so this takes little time.

### One text format for everything except PDF

Word, HTML, text and CSV files are written as Markdown first (`ingestion/convert.py`) and then read by the same code as
Markdown files. Headings, lists, tables and exact positions work the same way for all of them, and the interface shows
them with one component. The conversion depends only on the file, so its result is not stored. The interface says
that it shows the text without the layout of the file, and offers the original.

- A Word file is a ZIP archive with XML. It is read with the standard library: headings are recognised by the style's
  name and not by its translated id, tracked changes are read as accepted. XML definitions are refused.
- A row of a CSV file repeats the names of the columns. A row alone means nothing, and a chunk usually starts far below
  the first line.
- Every character that means something in Markdown is escaped. A test sends all of them through and back.

### The order on a PDF page

A PDF stores where characters are, not what they form. `ingestion/layout.py` looks for an empty vertical band between two
sides with several long lines each, and reads one side after the other. If there is no such band, the page is read from top
to bottom. A table is recognised by a closed grid of drawn lines that does not cut through a word. PyMuPDF can find more
tables with a neural network, but that part of it states no licence and needs about 0.4 s per page.

### The page is shown, not described

The interface draws the original with PDF.js, or renders the Markdown file, and marks the passage on it. PDF.js,
its fonts and character tables are served by the interface itself. Scripts and forms in PDFs stay off. The text of a
PDF lies invisibly over its picture, so it can be selected and read by a screen reader.

A Markdown file is rendered in the browser. Each element knows its lines in the file, and the stored offsets are
counted in the visible text the same way in both languages (`lib/source-lines.ts`). The marks are painted with the CSS
Custom Highlight API and do not change the text.

A passage is marked in the colour of the strategy that ranked it. This keeps the rule that colour always means a
strategy, and it is why the default mark looks like a yellow highlighter.

### Tuning needs no request

The Lab loads the complete dense and BM25 rankings once. Weights, the RRF constant and all limits are then applied in
the browser (`lib/fusion.ts`), which takes no noticeable time. Only passages the reranker has not read yet need a
request. The browser and the backend are tested with the same cases, so the Lab cannot show an order that a search
would not produce.

### Follow-up questions

"And how long does that take?" finds nothing by itself. If a question seems to need the conversation (a pronoun, an
"and" at the beginning, very few words), the configured model rewrites it first. The rewritten question is
searched, answered and shown. If the model is slow, fails or answers instead of rewriting, the original question is
used.

### Stages are reported when they finish

The engine calls an observer after every stage, and search and chat pass this on as events. The interface can
only draw what has really happened. Benchmarks run without an observer.

### Scope is a filter inside the search

Collections, tags and single documents are resolved to chunk ids, which FAISS and BM25 use while searching.
Filtering the best results afterwards could leave none. How rare a word is still refers to the whole library.

### Exact vector search

The index is `IndexFlatIP` over normalised vectors, i.e. exact cosine similarity. An approximate
index would add tuning, lose some recall and make deletion difficult, and it only pays off beyond
some hundred thousand chunks. In the benchmark, vector search takes about 0.1 ms while embedding
the query takes about 14 ms.

### BM25 with an inverted index

`rank-bm25` scores every document in a Python loop. `PostingsBM25` inherits its statistics and
replaces the loop with precomputed per-term contributions. A test compares the two on random
corpora: the scores are equal.

The tokenizer keeps identifiers whole and also indexes their parts: `ERR-4012` becomes `err-4012`,
`err`, `4012`. Stemming is limited to plurals, because stronger stemmers merge technical terms that
are not the same. In French, accents and elisions are ignored as well; in Arabic, vowel marks and common prefixes and
suffixes.

### Rank fusion

Cosine similarities and BM25 scores have different scales that also change with every query, so they
are never added. Reciprocal Rank Fusion uses only the positions:

```
score(d) = w_dense / (k + rank_dense(d)) + w_bm25 / (k + rank_bm25(d))
```

Other ways to merge were measured and were not better for certain; see [Experiments](experiments.md).

### Models for one language or for several

The default models are small and made for English. For Arabic they are worse than no search by meaning at all, because
fusion mixes their ranking with the good one of BM25. The application recognises the language of every document from
its beginning, and says so if the current model does not suit it. The user decides, because the other models are four times
as large and the library has to be rebuilt.

### Chunks do not cross pages

This makes every page number in a citation exact. The price is that a sentence running over a page
break is split. Chunks also stay within one heading section, and the heading path is embedded and
indexed together with the text.

### The embedding model belongs to the index

Queries are embedded with the model recorded in the index, not with the one in the settings. After
the setting changes, search continues to work with the old model until the library is rebuilt. The
rebuild prepares everything first and swaps at the end.

### Citations are checked, not trusted

A language model can cite a source that does not exist. `CitationFilter` holds back every bracket
in the token stream until it is complete. It then rewrites it from the metadata of the retrieved
passage or removes it. Ranges, other bracket styles and the word for "source" in other languages are treated the same
way, because a reader would take them for citations too. Earlier answers go into the prompt without their citations:
their numbers belong to other passages, and a repeated one would pass the check. This guarantees that a citation points to a passage that was retrieved; it
does **not** guarantee that the passage supports the sentence. Faithfulness evaluation estimates
that.

### Prompts are written for small models

Three details matter in practice and came out of tests with a real 1B model:

- Source headers are XML-like tags. When they looked like citations (`[Source 1] (file: ...)`), the model
  copied them instead of answering.
- The main instruction is repeated after the sources, because small models follow what they read last.
- Declined questions are left out of the history. Otherwise the model repeats the refusal for the next
  question.

### Threads

Model inference runs in worker threads and never on the event loop. Each model has a lock, because
tokenizers are not safe to share; parallel requests would compete for the same cores anyway.

### A start does not wait for models

PyTorch alone needs almost a second to load. It is imported when the first model is loaded, which happens in the
background, so the interface can be used before that.

### Other programs ask the running backend

The server for the Model Context Protocol (`mcp.py`) is a client of the API. A second process with its own indexes
would return outdated passages. It speaks the few messages it needs itself instead of adding a library, and it was tested
with the official client. It refuses to contact another computer.

## Adding Qdrant

1. Implement the `VectorStore` protocol from `retrieval/vector_store.py`. Its integer ids map
   directly to Qdrant point ids, and `metadata` can be kept in a collection alias or a payload.
2. Return the new class from `create_vector_store`.

Nothing else refers to FAISS.

## Security

The application is meant for one person on one machine. It has no login, so do not expose it to a
network.

- It listens on 127.0.0.1, answers only to known host names (against DNS rebinding) and allows
  browser requests only from the interface's own origin.
- Uploads are limited in size and number, checked by content as well as by extension, and stored
  under generated names.
- The API key for an LLM server is stored in `data/rag.db` in plain text, readable by your user
  account. It is never returned by the API, is filtered from logs, and is deleted when the server
  address changes, so it cannot be sent somewhere else by accident.
- Conversations are stored only after you have chosen it, in `data/rag.db` and in plain text like everything
  else there. Until then, and for every question asked without keeping it, nothing but strategy and timings is
  recorded. Questions are never logged. Deleting a conversation overwrites its text in the database file;
  "delete everything" also removes backups that contain conversations. This does not reach copies made by other
  programs, such as a backup of your home folder.
- Uploaded files are not trusted. The original is found by document id, only a PDF is sent as what it is, and
  everything else is sent as plain text with a sandbox policy, so an uploaded page cannot run scripts.
- A backup made with `make backup` contains documents and conversations but no API key. The library that a restore
  replaces is kept in `data/replaced-…`, with its conversations, until you delete it. "Delete everything" does not
  reach it.
- With Docker, both ports are published on 127.0.0.1 only.
- Models are loaded without `trust_remote_code`. Images in generated answers are not rendered,
  because loading one could leak data to its server.
- Text in documents can try to instruct the language model. The prompt tells it to ignore that, which
  reduces the risk but does not remove it.
