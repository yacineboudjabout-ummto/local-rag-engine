# Local RAG Engine

**Hybrid search, cited answers and honest retrieval benchmarks for your own documents, running
entirely on your own machine.**

![Retrieval playground: how each passage moved from its dense and BM25 rank through fusion to the reranked result](docs/screenshots/playground.jpg)

## The problem

Most RAG projects embed documents, take the nearest vectors and hope for the best. That fails in ways
that are hard to notice:

- **Vector search is vague about exact terms.** Searching for `GW-409` finds passages about error
  codes in general, not necessarily the one about `GW-409`.
- **Keyword search is blind to meaning.** "How much time off do new mothers get?" shares no word with
  "Parents receive 20 weeks of paid leave".
- **Language models invent sources.** A citation looks convincing even when it points to nothing.
- **Nobody measures.** Without a labelled dataset, "hybrid search is better" is just an opinion.

This project combines both kinds of search, shows how every result got its rank, checks citations in
code, and includes a benchmark that tells you when a difference is too small to mean anything.

## Features

- **Four retrieval strategies** to choose from and compare: dense (FAISS), BM25, hybrid with
  Reciprocal Rank Fusion, and hybrid with cross-encoder reranking
- **Playground** that draws the path of each passage through the pipeline, with scores and time per stage
- **Chat** with streamed answers. Citations open the original passage, and invented ones are removed
  before they reach the screen. Questions the documents cannot answer are declined
- **Evaluation**: Recall, Precision, Hit rate, MRR, NDCG, context precision and recall, latency
  per stage, and faithfulness with a check of the judging model
- **Benchmark** with confidence intervals, results by question type, recorded hardware and CSV/JSON export
- **PDF and Markdown ingestion** in the background with progress, exact page numbers, duplicate
  detection and removal of running headers
- **Local first**: runs on a CPU, uses CUDA if present, needs no account and no paid API. Search and
  benchmarks work without any language model

## How retrieval works

```mermaid
flowchart TD
    Q["Question"] --> P["Prepare query"]
    P --> D["Dense retrieval<br/>embedding and FAISS"]
    P --> B["BM25 retrieval<br/>exact words and codes"]
    D --> F["Reciprocal Rank Fusion"]
    B --> F
    F --> C["Best candidates"]
    C --> R["Cross-encoder reranking"]
    R --> K["Final passages"]
    K --> X["Prompt with numbered sources"]
    X --> L["Language model"]
    L --> V["Citation check"]
    V --> A["Streamed answer"]
```

**Why combine them?** The two retrievers fail on different questions, so together they miss less.
Their scores cannot be added, because cosine similarities and BM25 scores have different scales. RRF
uses only the ranks: `score(d) = Σ weight / (k + rank(d))`.

**Why rerank?** An embedding compresses a passage into one vector before the question is known. A
cross-encoder reads question and passage together and can judge whether one answers the other. That is
too slow for a whole library but affordable for the 20 best candidates.

The [architecture document](docs/architecture.md) explains the components and the reasons behind
the design decisions.

## Benchmark results

Measured with `make benchmark` on 56 questions about 14 documents (83 chunks), in 3 passes, on an AMD
Ryzen 5 5625U laptop processor without a GPU. The [complete results](docs/benchmark_results/) are in the
repository.

| Metric | Dense | BM25 | Hybrid | Hybrid + reranking |
|---|---|---|---|---|
| Recall@1 | 0.670 | 0.562 | 0.607 | **0.759** |
| Recall@3 | **0.866** | 0.634 | 0.821 | **0.866** |
| Recall@5 | **0.929** | 0.714 | 0.848 | 0.902 |
| Recall@10 | **0.973** | 0.741 | 0.920 | 0.946 |
| MRR@10 | 0.802 | 0.636 | 0.749 | **0.848** |
| NDCG@10 | 0.840 | 0.660 | 0.789 | **0.869** |
| Average retrieval latency | 13.8 ms | **0.1 ms** | 13.8 ms | 262.1 ms |
| Average total latency | 15.0 ms | **0.8 ms** | 14.9 ms | 263.4 ms |

Total latency adds query preprocessing and loading the passages. No answers are generated.

![Ranking quality by strategy](docs/benchmark_results/quality.png)

The averages hide the interesting part. This is MRR@10 by type of question:

| Question type | Dense | BM25 | Hybrid | Hybrid + reranking |
|---|---|---|---|---|
| Exact term (16) | 0.927 | **1.000** | 0.969 | **1.000** |
| Mixed (12) | 0.854 | **1.000** | 0.875 | **1.000** |
| Two passages (6) | 0.857 | 0.658 | 0.806 | **0.917** |
| Reworded (22) | **0.669** | 0.166 | 0.504 | 0.635 |

What this does and does not show:

- **Hybrid with reranking puts the right passage first most often** and is best or tied in three of
  four question types. It is the default.
- **Fusion alone did not beat dense search here.** BM25 finds nothing useful for reworded questions, and
  RRF gives its ranking the same weight anyway. The reranker is what repairs this.
- **Dense search has the best Recall@5 and Recall@10.** If a model reads ten passages anyway, reranking
  may not be worth its cost.
- **Reranking takes about 95% of the time.**
- **The advantage over dense search is not statistically certain.** The difference in MRR is +0.045 with
  a 95% interval from −0.036 to +0.128. The dataset is small and was written for this project, so
  [read its limits](docs/benchmarking.md#limits-of-this-benchmark) and measure on your own documents.

### Answers from a real model

Chat was tested with `llama3.2:1b` in Ollama on the same laptop. It answered in about 3 seconds on average
and got 12 of 14 factual questions right. Both misses were "not enough information" instead of a wrong
answer. On rephrased or trickier questions it makes real mistakes, so treat it as a minimum and not as a
recommendation.

**No faithfulness score is reported, because this model cannot judge.** Every evaluation gives the judge
control statements whose truth is known. `llama3.2:1b` got 39% of them right, which is no better than
guessing. An earlier version without this check reported a faithfulness of 0.96 for the same model, a
number that meant nothing. Choose a larger judge model in Settings to get a score.

### Reproduce the results

```bash
make install
```

```bash
make benchmark
```

This prints the first table and writes JSON, CSV and charts to `data/benchmarks/`. Quality values should
match to about three decimals. Latencies depend on your hardware.

## Screenshots

| Benchmarks | Documents |
|---|---|
| ![Benchmark page](docs/screenshots/benchmarks.jpg) | ![Document reader with chunks and page numbers](docs/screenshots/documents.jpg) |

| Chat | Overview |
|---|---|
| ![Answer with a citation to a PDF page](docs/screenshots/chat.jpg) | ![Overview](docs/screenshots/overview.jpg) |

## Installation on Ubuntu

You need Python 3.11 or newer, Node.js 20.19 or newer, about 3 GB of disk space and 4 GB of free memory.

```bash
sudo apt update && sudo apt install -y python3 python3-venv python3-pip make curl nodejs npm
```

If `node --version` prints less than 20.19, which is the case on Ubuntu 24.04 and older, install a current
version from [nodejs.org](https://nodejs.org/en/download).

```bash
make install
```

This creates `backend/.venv`, installs all dependencies, copies `.env.example` to `.env`, creates the
database and downloads the two search models (about 220 MB). PyTorch is installed without CUDA unless an
NVIDIA driver is found.

```bash
make dev
```

Open <http://localhost:3000>. To try it with the example documents, run this in a second terminal:

```bash
make examples
```

### Optional: a language model for chat

With [Ollama](https://ollama.com/download/linux):

```bash
curl -fsSL https://ollama.com/install.sh | sh
```

```bash
ollama pull llama3.2:3b
```

Then choose Ollama under Settings, enter `llama3.2:3b` and press "Save and test connection". Larger models
give better answers if you have the memory; `llama3.2:1b` works but makes more mistakes. Any server
with an OpenAI-compatible API works too, for example llama.cpp, vLLM or LM Studio. In that case,
questions and passages are sent to the address you enter.

## Configuration

Most things can be changed on the Settings page and are stored in `data/rag.db`. `.env` provides the
starting values and what is needed before the application runs:

| Variable | Default | Meaning |
|---|---|---|
| `RAG_DEVICE` | `auto` | `auto`, `cpu` or `cuda` |
| `RAG_CPU_THREADS` | `0` | `0` uses one thread per physical core |
| `RAG_DATA_DIR` | `./data` | Documents, indexes, database, results |
| `RAG_MAX_UPLOAD_MB` | `50` | Limit per file |
| `RAG_MODELS_OFFLINE` | `false` | `true` forbids downloading models |
| `RAG_LLM_PROVIDER` | `none` | `none`, `ollama` or `openai` |
| `RAG_LLM_API_KEY` | | Only for servers that need one |

[.env.example](.env.example) lists all of them.

After changing the embedding model or the chunk size, press "Rebuild library" in Settings. Search keeps
using the old index until the new one is complete.

## Usage

| Command | Effect |
|---|---|
| `make dev` | Start backend and frontend |
| `make backend`, `make frontend` | Start only one of them |
| `make examples` | Add the example documents to the running application |
| `make benchmark` | Compare all strategies |
| `make evaluate ARGS="--strategy dense"` | Evaluate one strategy |
| `make test`, `make lint` | Run all tests, check style and types |
| `make clean` | Delete caches and build output, not your documents |
| `make reset-data` | Delete the library and all results, after asking |

### API

Interactive documentation is at <http://127.0.0.1:8000/docs> while the backend runs.

```bash
curl -s http://127.0.0.1:8000/api/retrieval/search -H 'Content-Type: application/json' -d '{"query": "What does GW-504 mean?", "strategy": "hybrid_rerank", "params": {"final_top_k": 3}}'
```

```bash
curl -N http://127.0.0.1:8000/api/chat -H 'Content-Type: application/json' -d '{"question": "How often are master keys rotated?", "stream": true}'
```

| Endpoint | Purpose |
|---|---|
| `POST /api/documents/upload` | Upload files, indexed in the background |
| `GET /api/documents`, `GET` or `DELETE /api/documents/{id}` | List with progress, inspect, delete |
| `POST /api/documents/{id}/reindex` | Process a stored file again |
| `GET /api/documents/{id}/chunks`, `/text` | Chunks and extracted text |
| `POST /api/retrieval/search`, `/compare` | Search with one strategy or all four |
| `POST /api/chat`, `GET /api/chat/stream` | Answer as JSON or as Server-Sent Events |
| `POST /api/evaluation/run`, `GET /api/evaluation/results[/{id}]` | Start and read evaluations |
| `POST /api/benchmark/run`, `GET /api/benchmark/results[/{id}]` | Start and read benchmarks |
| `GET /api/benchmark/results/{id}/export` | Download as CSV or JSON |
| `GET` or `PUT /api/settings`, `POST /api/index/rebuild` | Settings and rebuilding |
| `GET /api/health`, `GET /api/stats` | Status and figures |

Errors always have the form `{"error": {"code", "message", "details"}}`.

## Evaluation method

The dataset stores the relevant passages as **quotes**, not as chunk ids, so labels stay valid when the
chunk size changes. Questions are divided into exact terms, rewordings, mixed ones and those that need
two passages. All metrics are defined in [docs/evaluation.md](docs/evaluation.md) and tested against
values calculated by hand. Faithfulness is judged by a language model that is itself tested with control
statements in every run. It remains an estimate. What was not
measured is shown as "not measured", never as a number.

## Technology

| Part | Used |
|---|---|
| Backend | Python, FastAPI, Pydantic, SQLAlchemy, SQLite |
| Search | FAISS, rank-bm25, Sentence-Transformers (`bge-small-en-v1.5`, `ms-marco-MiniLM-L6-v2`) |
| Documents | PyMuPDF, markdown-it-py |
| Generation | Ollama or an OpenAI-compatible server, over httpx |
| Frontend | Next.js, React, TypeScript, Tailwind CSS, Recharts |
| Quality | pytest, Vitest, Testing Library, Ruff, mypy, ESLint |

```
backend/app/     api, core, ingestion, embeddings, retrieval, reranking,
                 generation, evaluation, benchmarking, database, models
backend/tests/   tests on the real search models, with a simulated LLM server
frontend/        app (pages), components, hooks, lib, types (generated), tests
examples/        example documents and the labelled dataset
scripts/         development, tests, example data
docs/            architecture, evaluation, benchmarking, published results
data/            your documents, indexes and results (not in Git)
```

## Performance

- **Models are loaded once** and shared. After a restart they are loaded in the background.
- **Reranking dominates.** Time grows with the number of candidates. Halving "Rerank candidates" roughly
  halves the time.
- **Small rerank batches are faster on a CPU** (8 instead of 16 saved about 14% here), because less
  padding is computed. Use 32 or more on a GPU.
- **One thread per physical core** was fastest. Using all logical cores was slower.
- **BM25 uses an inverted index** with the same scores as `rank-bm25`.
- **Repeated questions** reuse the query embedding. Benchmarks and comparisons switch this off.
- **Memory**: each process that loads both models needs about 700 MB. Vectors take 1.5 KB per chunk.

## Limitations

- No text recognition: scanned PDFs are rejected with an explanation. Tables in PDFs are read row by row
  as plain text, and pages with several columns may be read in the wrong order.
- A sentence that crosses a PDF page is split, because chunks never cross pages.
- The default models are for English. Choose multilingual ones in Settings for other languages. The BM25
  stopwords and plural rules are English as well.
- Follow-up questions are sent to the model with the conversation, but the search uses only the latest
  question. "And how long does that take?" finds little.
- A checked citation proves that the passage exists, not that it supports the sentence.
- Declining off-topic questions relies on the reranker. In a test it caught 18 of 20 and wrongly declined 2
  of 56 answerable ones. It does not catch questions that are close to the topic but not covered.
- One user, no login. Do not expose it to a network.
- The published benchmark is small and written for this project.

## Possible next steps

- Rewrite follow-up questions into standalone ones before searching
- Benchmark on a public dataset such as BEIR
- Qdrant as a second vector store ([the interface exists](docs/architecture.md#adding-qdrant))
- Text recognition for scanned documents

## License

[MIT](LICENSE). PyMuPDF, which reads the PDFs, is licensed under the AGPL or commercially. Take this into
account before you distribute the application or offer it as a service.
