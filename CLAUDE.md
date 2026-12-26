# Local RAG Engine

Hybrid search, cited answers and honest retrieval benchmarks over local documents. FastAPI backend, Next.js
frontend, one user, one machine. The upgrade to 2.0 follows [docs/upgrade/PLAN.md](docs/upgrade/PLAN.md): read it
first and keep its progress table current. The reasons behind the design are in `docs/architecture.md`.

## Rules

1. **Local first.** Everything works offline on a CPU laptop once models are cached. No accounts, telemetry, CDN
   fonts or paid APIs. Search works without any LLM.
2. **Honest numbers.** Never show an invented, estimated or placeholder number as measured. "Not measured" stays
   "not measured".
3. **Citations are checked in code.** `CitationFilter` guarantees that every citation points to a passage that was
   really retrieved.
4. **SQLite is the source of truth.** FAISS and BM25 can always be rebuilt from it.
5. **Security posture.** Localhost only, host checks, no remote images in answers, API key never returned or logged,
   no `trust_remote_code`.
6. **Never touch `data/`.** It is the owner's real library. Never run `make reset-data`. Never print or commit `.env`.
7. **A 1.0 `data/rag.db` must open** without losing documents, settings or run history.
8. **API types are generated.** After a schema change run `make types`. Never edit `frontend/types/api.d.ts`.
9. **Prefer the existing stack.** A new dependency needs a one-line reason in the plan. Ask before downloading a model
   or dataset larger than 500 MB.
10. **Work locally only.** Commit on the local branch. Never push, open a pull request, create a release or change
    the remote, and do not suggest or mention doing so.

## Running it safely

`make start`, `make dev`, `make backend`, `make setup`, `make backup`, `make restore`, `make benchmark`, `make evaluate` and the `backend` entry in
`.claude/launch.json` use the real `data/` unless `RAG_DATA_DIR` is set. An environment variable wins over `.env`:

```bash
RAG_DATA_DIR=$(mktemp -d) RAG_LLM_PROVIDER=none make dev
```

If port 8000 or 3000 is taken by another project, leave that alone and use other ports:

```bash
cd backend && RAG_DATA_DIR=$(mktemp -d) RAG_PORT=8200 RAG_CORS_ORIGINS='["http://localhost:3200"]' .venv/bin/python -m app.main
```

```bash
cd frontend && NEXT_PUBLIC_API_URL=http://127.0.0.1:8200 npm run dev -- --port 3200
```

`make examples` uploads to whatever backend runs on port 8000, so check which one that is. The interface must run on
port 3000, because CORS allows no other origin.

## Commands

| Command | Effect |
|---|---|
| `make test` | All tests, about 45 s. Uses temporary folders and the real search models |
| `make test-backend`, `make test-frontend` | One side |
| `cd backend && .venv/bin/python -m pytest tests/test_chunking.py -k name` | A single test |
| `make e2e` | Main flow in a browser, about 1 min. Builds the interface, uses its own ports and an empty library |
| `make media` | Record the README pictures again, about 1 min. Same servers as `make e2e` |
| `make lint`, `make format` | Ruff, mypy, ESLint and tsc; format Python |
| `make types` | Regenerate the frontend's API types |
| `make benchmark ARGS="--repeats 1"` | Compare the four strategies |

## Conventions

**Backend**
- `core/container.py` is the only place that creates services. Routers contain no logic.
- Errors are `AppError` subclasses with a message that tells the user what to do next. They leave the API as
  `{"error": {"code", "message", "details"}}`.
- Inference runs in worker threads, never on the event loop. Each model has a lock.
- Index writes follow one order: database transaction, memory, files. Files are written under a temporary name and
  renamed.
- Raise `TOKENIZER_VERSION` when tokenization changes.
- Request models forbid unknown fields. Data access goes through the repositories.
- Every change to `database/tables.py` needs a migration in `database/migrations.py`. Released migrations are never
  edited. `tests/fixtures/library-1.0.sql` was written by the 1.0 code and must not be regenerated.
- `tests/fixtures/example-chunks-1.0.json` freezes chunks and tokens of the English examples, so the published
  benchmark stays comparable. Raise `PIPELINE_VERSION` when a rebuild would improve existing libraries.
- Word, HTML, text and CSV become Markdown in `ingestion/convert.py`. Positions refer to that text, so raise
  `PIPELINE_VERSION` when the conversion changes.
- Do not import PyTorch at module level; a test checks that the server starts without it.
- A new test file must be added to a group in `scripts/test_backend.sh`, which fails otherwise.
- Only the LLM server is simulated in tests (`FakeLLM` in `conftest.py`, `simulated_llm.py` for browsers); embedding and reranking are real.

**Frontend**
- This Next.js version differs from what you remember. Read `frontend/AGENTS.md` and the guides in
  `frontend/node_modules/next/dist/docs/` first.
- Every text of the interface comes from `useT()` and has an entry in `lib/i18n/en.ts`, `fr.ts` and `ar.ts`; a missing one
  is a type error. Use logical classes (`ps-`, `me-`, `start-`), never left and right, except inside figures and pages.
- Language and theme are cookies, because the server needs them for the first paint.
- `components/reader/` shows originals. Marks are exactly right or missing. `lib/source-lines.ts` counts characters the
  way `ingestion/extractors.py` does; change both together.
- PDF.js files are copied to `public/pdfjs/` before every start and build, so start the interface through npm scripts.
- A field that should have the focus in a `Dialog` gets `data-autofocus`; React's `autoFocus` runs before the dialog is open.
- Deleting documents waits for the undo time in the browser and only then calls the API.
- `useResource` loads and polls, `useAction` runs what the user triggers, `lib/api.ts` is the only place that fetches.
- Colour means which retrieval strategy produced something, always with its name. The rest of the interface is
  neutral. Colours come from the tokens in `app/globals.css`.
- Tests replace `fetch` with `stubApi`. An unexpected request fails the test.

**Both**
- Comments explain why, not what. Interface text and docs are plain, specific English without hype.
- Fix defects test first. Tune retrieval on one dataset and report on another. Scripts are in `scripts/experiments/`,
  results, also negative ones, in `docs/experiments.md`.
