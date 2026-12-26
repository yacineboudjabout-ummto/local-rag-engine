# Changelog

## 2.0.0

### Upgrading from 1.0

1. Stop the application and run `make install`.
2. Start it with `make start`. The library is upgraded at the first start. Before that, a copy is written to
   `data/backups/`. Documents, settings and the history of evaluations and benchmarks are kept.
3. Open Settings and press "Rebuild the library". Until then search works as before, but passages of older
   documents cannot be marked on the page. Vectors of unchanged chunks are reused, so this is quick.

`make dev` still works but is meant for development. Old addresses such as `/chat` lead to the new pages. A library that
was opened with 2.0 cannot be opened with 1.0 again; use the copy for that.

### New

- **Ask**: the original page beside the answer with the cited passage marked, follow-up questions, conversations that are
  kept only if you want that, questions limited to collections, tags or single documents
- **Lab**: the path of every passage through all four strategies, tuning with immediate effect, the reason why a passage
  is missing, comparison of two runs, test questions made from your own documents
- **Library**: Word, HTML, text and CSV files, dropping files anywhere, several documents at once, undo, chunks drawn on
  the page and a preview of other chunk sizes
- Interface in English, French and Arabic, light and dark, usable on a phone and by keyboard
- Models for several languages in Settings, and a notice when documents need them
- `make start` for daily use, `make backup` and `make restore`, Docker, access for other programs (MCP)

### Better

- French and Arabic: keyword search knows word forms, sentences are split correctly, questions are declined in the language
  they were asked in
- PDFs: columns are read in the right order, tables with lines keep their rows and columns
- The server answers about 0.8 s sooner after a start, and also while a lost index is being repaired
- Settings that cannot be read cost one section instead of all of them

### Fixed

- A citation repeated from an earlier answer could be accepted for a different passage
- Citations such as `[1-3]`, `(Source 2)` or `[Quelle 1]` were not checked
- Text on a page could be longer than the context window for Arabic and other scripts
- Documents that were indexed with other settings were not recognised after a restart

### Measured and not included

Adaptive fusion, neighbouring chunks, a check whether a source supports its sentence, and a quantised reranker. See
[Experiments](docs/experiments.md).

## 1.0.0

First version.
