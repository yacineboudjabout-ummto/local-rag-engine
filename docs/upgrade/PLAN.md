# Upgrade to 2.0: plan

Status: **approved on 25 December 2026** with the order in section 3 and the multilingual models. Steps 1 and 2A are finished. In step 3.0 direction A was
chosen, with the stage panel of B in the Lab ([design/index.html](design/index.html)). All steps are finished; what is
left out is listed in section 9.

**Goal:** turn 1.0 into a product for daily use whose character is visible evidence: every sentence of an
answer can be followed to the passage and the original page it came from.

**Approach:** keep the 1.0 architecture (one process, SQLite as the source of truth, checked citations,
typed contracts). Add what tracing needs: text positions, the original file, stored conversations and
real stage events. Then build the new interface on top.

## 1. Baseline

Measured on 25 December 2026 at commit `f6ef03f`, on the reference laptop (Ryzen 5 5625U, no GPU).

| Check | Result |
|---|---|
| `make lint` | Passes, 11 s |
| `make test` | 238 backend and 24 frontend tests pass, 44 s |
| Example library | 14 documents, 83 chunks, 6.4 s including loading the model |
| Benchmark, 1 pass | MRR@10: dense 0.802, BM25 0.636, hybrid 0.749, reranked 0.848. Same as published |
| Retrieval latency, 1 pass | Dense 18.5 ms, hybrid 18.6 ms, reranked 349 ms. Slower than the published 262 ms; other programs were running |
| Start-up, 83 chunks | Server answers after 3.4 s, both models loaded after 7.6 s |

Every page was used on a temporary library, in both themes, and spot-checked at 390 and 1920 px.
Chat was tried with a **simulated** Ollama server, because no language model is installed here.

## 2. Findings

### Defects you listed

All ten are real. "Ran" means reproduced by running code or the app, "code" means confirmed by reading.

| Defect | How | Evidence |
|---|---|---|
| No migrations | Ran | A copy of the database plus one new column: `no such column: documents.language` |
| Sentences not split | Ran | Four French sentences become two units; three Arabic ones become one |
| Refusals only in English | Ran | A French question gets the English sentence; `is_refusal` does not know a French one |
| Token estimate | Ran | An Arabic prompt keeps 10,561 characters for 3,328 tokens, about 5,300 to 7,000 tokens at 1.5 to 2 characters each (assumed ratio) |
| Changed chunking forgotten | Ran | Chunk size 100 saved, all documents still at 220, `index_stale: false` |
| Discard leaves old text | Ran | The field still shows `2, 4` and nothing is marked unsaved |
| Dataset hardcoded | Code | `benchmarks.tsx:24`, `evaluation.tsx:20` |
| Rank flow needs a mouse | Ran | 0 focusable elements in the figure, 0 of 5 results focusable |
| Long answers leave the view | Ran | Page grew to 1,336 px in an 860 px window, scroll position stayed 0 |
| Wrong test file name | Code | `bm25.py:5` |

### More defects of the same kind

| # | Defect | How |
|---|---|---|
| N1 | **A stale citation can pass the check.** Earlier answers go into the prompt with their old labels, for example `[Source 1, Page 2]`. If the model repeats one, `CitationFilter` maps it to the *new* source 1, a different passage | Ran (prompt), code (mapping) |
| N2 | **Citation forms that skip or lose the check.** `[Source 1-3]` loses source 2. `[1–2]`, `【1】`, `(Source 2)`, `[Quelle 1]` and `[Page 2, Source 1]` reach the reader unchecked | Ran |
| N3 | **BM25 tokens outside English.** Arabic vowel marks cut a word into single letters, `l'équipe` never matches `équipe`, and `GW‑504` with a non-breaking hyphen loses its exact form | Ran |
| N4 | **The relevance limit declines French questions about English documents.** The best passage scored −11.33 against a limit of −10.5. The limit is a number for one reranker but is stored independently of it | Ran |
| N5 | One broken file in `data/evaluation/` makes the whole dataset list fail | Ran |
| N6 | Dropping more than 20 files rejects all of them | Ran |
| N7 | A file dropped beside the drop zone makes the browser leave the application | Code |
| N8 | One unknown or invalid saved value discards **all** saved settings. This matters for the 1.0 upgrade | Ran |
| N9 | Lost index files are rebuilt before the server answers, without progress. A large library looks like a crash | Code |
| N10 | A screen reader is told about the answer again for every token (`aria-live` on the streaming text) | Code |
| N11 | On a phone, half of the navigation and the status and actions of documents are off screen | Seen |
| N12 | The system's light or dark preference is ignored | Code |
| N13 | `make dev` is the only way to run it, so daily use runs on the Next.js development server | Code |

### Facts that shape the plan

- **Almost all search time is reranking.** Embedding took about 20 ms, vector search, BM25 and fusion usually
  below 1 ms, reranking 280 to 390 ms. The rank flow therefore has two visible moments: both rankings and
  their merge arrive almost together, the reordering a third of a second later. The drawing will show
  exactly that and will not stretch the first part.
- **Filtering inside FAISS is exact and faster.** 500 allowed chunks out of 100,000: 9.6 ms instead of
  31.9 ms, with the same result as an exhaustive check.
- **Two-column PDFs are read across the columns** (left 0, right 0, left 1, ...), as the limitations say.
- **Atkinson Hyperlegible has no Arabic letters.** The interface needs a second font family for Arabic anyway.
- **PyMuPDF 2.3 installs `pymupdf_layout`,** which states no licence in its package data. It will not be used.
- The `backend` entry in `.claude/launch.json` uses the real `data/`. Development must not start it.

## 3. Order of work

You ranked the work as Phase 1, Ask with the source reader, follow-up questions, Lab, everything else. Ask
needs some of Phase 2, so Phase 2 is split. This is the main change to your outline.

| Step | Content | Stop |
|---|---|---|
| 1 | Foundations and defects | |
| 2A | What Ask needs: positions, original file, follow-ups, conversations, stage events, scope | |
| 3.0 | Two design directions as mockups | **Stop: you choose** |
| 3A | Tokens, components, shell, Ask with the source reader | |
| 3B | Lab | |
| 3C | Library, settings, first run, command palette, languages | |
| 2B | Retrieval experiments, multilingual search, formats, support check | |
| 4 | Speed, MCP, Docker, backup, docs, README, media | |

Each step ends with passing tests and lint, use in the running app, an update of this file, a commit and a
short summary. Each fix starts with a failing test. Detailed tasks for a step are added here when it begins.

## 4. The steps

### Step 1: foundations and defects

1. **Migrations first.** New `database/migrations.py`: an ordered list of `(version, function)` tracked in
   SQLite's `PRAGMA user_version`. 1.0 databases have version 0. Before migrating, the SQLite backup API copies
   the file to `data/backups/`. Every migration is one transaction. A database newer than the program is
   refused with an explanation. No Alembic: one database, one direction.
   Tests: a 1.0 database written by the 1.0 code keeps documents, chunks, settings and runs; a failing migration
   leaves the original untouched; a second start changes nothing; a fresh database equals a migrated one.
2. **Settings load per section** (N8), so one bad value costs one section and is reported.
3. **Sentences.** Split after `. ! ? … ؟ ۔ 。` and closing quotes unless a lowercase letter follows. French
   abbreviations are added. Test: the chunks of the example documents stay identical to 1.0, so the published
   benchmark remains comparable.
4. **Refusals.** The prompt offers the sentence in the language of the question (English, French, Arabic) and
   `is_refusal` knows all of them. The English prompt does not change by a character.
5. **Token estimate by script,** with a test per script against an upper bound.
6. **What is out of date.** `index_stale` becomes a list of reasons (model, chunking, extraction version), taken
   from what each document was built with.
7. **Citations** (N1, N2). Old labels are removed from the history. Ranges, other brackets and translated or
   reordered labels are resolved or removed.
8. **Tokenizer** (N3) with `TOKENIZER_VERSION` 2: vowel marks, Arabic letter forms, elision, hyphen variants.
9. **Relevance limit per reranker** (N4), off for a reranker without a measured value and for a question
   in another language than the reranker was trained on.
10. **Interface defects:** discard, dataset choice, keyboard and touch in the rank flow, following the stream,
    N5, N6, N7, N10.
11. **CI** (lint, types, tests, cached models) and a **Playwright smoke test**: upload, ask, open a citation, with a
    simulated LLM server kept in `backend/tests/`.

### Step 2A: what Ask needs

- **Positions.** Extraction keeps an offset map from the cleaned text back to the PDF lines or Markdown source
  lines. Each chunk stores rectangles per page or line ranges in a new nullable column. Documents without
  positions open on the right page and offer reindexing. If the new chunk texts equal the stored ones, the
  vectors are kept, so this is quick.
- **Original file.** `GET /api/documents/{id}/original` looks up the path by id only. PDFs are sent as PDF,
  everything else as plain text, with `nosniff` and a sandbox policy, so an uploaded HTML file can never run in
  the API's origin.
- **Follow-ups.** `generation/rewrite.py`: skipped without history or when the question stands alone, a short
  time limit, the original question on any failure. The rewritten question is sent as an event and shown.
- **Conversations.** Tables `conversations` and `messages`. Nothing is stored until you choose at first use.
  "Delete everything" also overwrites the freed pages and removes the text from the WAL file. Backups
  that contain conversations are listed and offered for deletion.
- **Stage events.** The engine reports each finished stage to an observer. Search and chat send them as events.
  Benchmarks pass no observer, so measurements are not affected.
- **Scope.** Collections and tags, resolved to chunk ids and applied inside FAISS and BM25.

### Step 3: the interface

**3.0 Design proposal.** Two static mockups in `docs/upgrade/design/`, each with Ask and Lab, light and dark, real
example text, colours, type scale and one sentence about the idea. Then I stop.

**3A Shell and Ask.** Four destinations; old addresses redirect in `next.config.ts` (`/chat` to `/`, `/documents`
to `/library`, `/playground`, `/evaluation` and `/benchmarks` to `/lab/...`). PDF.js is bundled and loaded only when
a source opens. It fetches nothing from outside, and scripts inside PDFs stay off. Language and theme are read
from a cookie on the server, so Arabic does not first appear left to right. Without a language model, Ask
shows the passages as the result.

**3B Lab.** The API returns the complete rankings, so weights, RRF constant and candidate count are recomputed in
the browser at once. A fixture shared by the Python and TypeScript tests keeps both versions equal. "Why is this
passage not here?" uses the full dense and BM25 rankings and names the stage where the passage dropped out.
Compare all becomes one figure. Datasets can be built from your own documents, and two runs can be compared.

**3C The rest.** Library with window-wide drop, retry, bulk actions, undo (deletion is delayed, not reversed),
chunks drawn on the original and a preview of new boundaries. Settings by goal with presets. First run,
command palette, shortcuts, English, French and Arabic.

### Step 2B: retrieval experiments

| Idea | Decided by |
|---|---|
| Fusion that adapts to the question | MRR@10 and Recall@5 |
| Neighbouring chunks or parent section, near-duplicates removed | Context recall, plus answers if a model is available |
| French and Arabic stopwords and light stemming | BM25 and hybrid on French and Arabic questions |
| Multilingual model preset | The same questions, against the English preset |
| Citation support: supported, unclear, not supported | Agreement with labelled sentences, latency per answer |

**Sets.** Tuning happens only on a new development set and the SciFact training questions. Results are reported on
SciFact test (300 questions, about 5,200 abstracts) and on the 56 existing questions. **Those 56 are not fully
independent:** the idea for adaptive fusion came from their results, so SciFact is the proof that counts. SciFact is
downloaded by a script and not committed. For Arabic and French I will look for small public sets (XQuAD and
Alloprof are candidates, still to be checked). A change becomes the default only if the paired bootstrap shows a
gain or no loss and the latency is acceptable. Rejected ideas are documented with their numbers.

**Formats.** DOCX, HTML, plain text, CSV, column order and tables in PDFs, then OCR through Tesseract if it is
installed, marked as OCR text.

### Step 4: finish

Speed before and after against commit `f6ef03f`, 1,000 documents, a small quantised reranker (23 MB, published by
the model's authors), start-up that does not wait for a rebuild (N9), `make start` for a production build (N13), MCP,
Docker Compose published on 127.0.0.1 only, backup and restore, docs, changelog, README and `make media`.

The MCP server will be a thin client of the running backend. A second process with its own copy of the indexes
would return outdated results.

## 5. New dependencies

| Package | Reason | Step |
|---|---|---|
| `pdfjs-dist` | Draws the original page, bundled locally | 3A |
| `@playwright/test` (development) | Smoke test and media. Downloads its own Chromium | 1 |
| One Arabic font, perhaps one reading font (OFL) | Atkinson has no Arabic | 3A |
| `snowballstemmer` (100 KB) | Light French and Arabic stemming, if it helps | 2B |
| `python-docx` | DOCX with heading levels | 2B |
| `mcp` | Protocol implementation | 4 |
| `onnxruntime` | Already installed through PyMuPDF; declared only if the faster reranker is kept | 4 |

Not needed: Alembic, a translation library, a component library, a state library, ffmpeg (GIFs are assembled
from Playwright frames with Pillow, which matplotlib already installs).

## 6. Risks

| Risk | Answer |
|---|---|
| Positions are wrong after cleaning (hyphens, ligatures, joined lines) | Property test: the text under the rectangles equals the chunk. If it does not match, only the page is shown, never a wrong mark |
| The upgrade damages a library | Backup first, one transaction, a 1.0 fixture. I test with generated 1.0 libraries, not with yours |
| Prompt changes break small models | English prompt unchanged; everything else needs a check with a real model |
| Small sets give accidental winners | Tuning and reporting are separate, intervals decide |
| Stored questions weaken privacy | Off until chosen, private mode, deletion that really removes the text |
| Showing foreign files opens a security hole | Fixed content types, sandbox policy, PDF scripts off, tests for each |
| My Arabic and French texts sound unnatural | A native reader should check them. I will say so in the docs until then |
| CI cannot be tried here | I run its steps locally and say that the workflow itself has not run |
| The scope is very large | Steps are complete on their own, and the cuts below come first |

Cases no test covers yet, each added to the step that owns the code: a PDF with rotated pages, one question in
two languages, a document deleted while its page is open, two tabs writing to one conversation, and a full disk
during the backup.

## 7. What I would cut

In this order, if it becomes too much:

1. OCR. It needs Tesseract as a system package and helps only with scans.
2. Docker Compose. `make install` covers the same need.
3. Choosing between neighbouring chunks and parent section: test both, build at most one.
4. Suggested questions written by a model. Headings from your documents are honest and instant.
5. Tags. Collections alone cover most of the scope feature.

Removed on purpose: the overview page with its statistics, and the chart of MRR over time, which mixes runs with
different settings. The comparison of two runs replaces it.

## 8. Decisions I need

1. **A real language model.** None is installed. Without one I can build everything, but I cannot judge follow-up
   rewriting, refusals or answers, and the main GIF would show the simulated server. A model of about 3B parameters
   is about 2 GB, and Ollama must be installed by you because it needs `sudo`.
2. **Multilingual models.** `multilingual-e5-small` (471 MB) and `mmarco-mMiniLMv2-L12-H384-v1` (471 MB) are each
   below your limit of 500 MB but about 940 MB together. The model for the citation check adds 428 MB.
3. **The order in section 3,** with the retrieval experiments after the Lab.

## 9. Progress

| Step | State |
|---|---|
| 0 Plan | Done |
| 1 Foundations | Done. All ten listed defects and N1 to N8 and N10 are fixed, each with a test that failed before |
| 2A What Ask needs | Done, backend only; the interface for it comes in 3A |
| 3.0 Design | A, "The lit page", with the stage panel of B in the Lab |
| 3A Shell and Ask | Done. N11 (phone) and N12 (system theme) are fixed |
| 3B Lab | Done: tuning, comparison, stage panel, comparing runs, own test questions |
| 3C The rest | Done: library with document view, chunk preview, bulk actions and undo; settings by goal with presets; first run; command palette and shortcuts; every page in English, French and Arabic. Checked at 390, 1280 and 1920 pixels in both themes: contrast, names of controls, no sideways scrolling. Not translated: error messages and run progress that come from the backend. Not checked by a native reader: the Arabic and French texts |
| 2B Retrieval | Done, results in [experiments.md](../experiments.md). Kept: French and Arabic keyword search, models for several languages, Word, HTML, text and CSV, columns and ruled tables in PDFs, repeated passages left out of the context. Measured and rejected: adaptive fusion, neighbouring chunks, citation support check. Cut, as proposed in section 7: OCR (Tesseract is not installed here, so it could not be tested). Changed: `python-docx` and `snowballstemmer` are not needed. No second labelled set of our own; the public sets SciFact, XQuAD and PIAF take its place |
| 4 Finish | N9 (start during a repair) and N13 (`make start`) fixed, MCP without the `mcp` package and tested with its client, Docker built and used, backup and restore, 1,000 documents and 200 questions in one conversation, docs, changelog, README with recorded media. Rejected: quantised reranker (6% faster) |

Moved: N9 (start-up during a rebuild) and N13 (production start) to step 4, N11 and N12 (phone, system theme) to 3A.

Known after step 2A: rewriting follow-ups was tested with prepared replies only. Whether a small model does it well
is not known until one is installed.

Known after step 1: the CI workflow has not run anywhere, only its commands have. The characters per token for Arabic,
Cyrillic and Chinese are cautious assumptions until they can be compared with a real model.
