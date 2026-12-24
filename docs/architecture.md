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
| `ingestion/` | `validation`, `extractors`, `cleaning`, `chunking`, `pipeline` (one file, no state), `service` (queue and lifecycle) |
| `embeddings/`, `reranking/` | A protocol and one implementation each |
| `retrieval/` | `text` (tokenizer), `vector_store` (protocol), `faiss_store`, `bm25`, `fusion`, `index` (keeps them in step), `engine` (the four strategies) |
| `generation/` | `context` (prompt), `citations` (checking), `providers/`, `service` |
| `evaluation/` | `metrics`, `statistics`, `dataset`, `corpus`, `faithfulness`, `runner`, `runs` (history) |
| `benchmarking/` | `runner`, `environment`, `export` |
| `api/` | Routers, middleware and error mapping. No logic. |

The frontend's API types in `frontend/types/api.d.ts` are generated from the backend's OpenAPI
schema with `make types`, so a changed field breaks the type check instead of the page.

## Decisions

### SQLite is the source of truth

FAISS and BM25 can always be rebuilt from the chunk table. A document is replaced in this order:
the database transaction, then the in-memory indexes, then the index files. If the process dies in
between, the next start compares the ids in all three and repairs the difference
(`CorpusIndex.open`). Files are written under a temporary name and renamed, so they are never half
written. Chunk row ids are never reused, which rules out a leftover vector pointing to the wrong
text.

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
are not the same.

### Rank fusion

Cosine similarities and BM25 scores have different scales that also change with every query, so they
are never added. Reciprocal Rank Fusion uses only the positions:

```
score(d) = w_dense / (k + rank_dense(d)) + w_bm25 / (k + rank_bm25(d))
```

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
passage or removes it. This guarantees that a citation points to a passage that was retrieved; it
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
- Questions are not stored or logged. The query log contains strategy and timings.
- Models are loaded without `trust_remote_code`. Images in generated answers are not rendered,
  because loading one could leak data to its server.
- Text in documents can try to instruct the language model. The prompt tells it to ignore that, which
  reduces the risk but does not remove it.
