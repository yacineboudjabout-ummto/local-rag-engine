# Local RAG Engine

Ask questions about your own documents and see on the original page where each answer comes from. Everything runs on
your computer.

![A question is typed, passages are found and merged, and an answer appears. Each sentence is connected to the marked passage on the original PDF page. A click on the second citation opens another page.](docs/media/ask.gif)

*Recorded at real speed on a laptop without a graphics card. The search is real. The answer comes from a simulated
language model that copies sentences, because none was installed on the recording computer.*

## The problem

Tools that answer questions from documents usually ask you to trust them, and they fail in ways that are hard to
notice:

- **Search by meaning is vague about exact terms**, such as one error code among many similar ones.
- **Search by words is blind to meaning.** "How much time off do new mothers get?" shares no word with "Parents
  receive 20 weeks of paid leave".
- **Language models invent sources.** A citation looks convincing even when it points to nothing.
- **Nobody measures.** Without labelled questions, "hybrid search is better" is an opinion.

This project combines both kinds of search, shows how every passage got its rank, checks citations in code, and measures
what it claims.

## Features

### Every sentence leads to its page

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/media/ask-dark.png">
  <img src="docs/media/ask-light.png" alt="An answer with two citations. The cited sentence is underlined and a line leads to the marked passage on the PDF page beside it.">
</picture>

- The original page opens beside the answer with the passage marked. If a passage cannot be located exactly, there
  is no mark instead of a wrong one.
- A citation to a source that was not found is removed before it reaches the screen.
- Questions that the documents do not answer are declined.
- Follow-up questions are completed before the search, and you see the completed question.
- Conversations are kept only if you want that, and "delete everything" overwrites them.
- Without a language model you get the passages themselves.

### A lab that explains the ranking

![In the Lab, lines connect the rank of each passage in four strategies. The weight of the keyword search is raised, the lines move, and the correct passage drops out of the results.](docs/media/lab.gif)

- See why a passage is in the result, or at which stage it was lost.
- Change weights and limits and watch the ranking follow.
- Turn a sentence of your own documents into a test question, then evaluate a strategy or compare all four, with
  confidence intervals.

### A library you can look into

![A document is opened and its chunks are shaded on the PDF page. The slider for the chunk size is moved, and a preview shows the new boundaries.](docs/media/library.gif)

- PDF, Word, Markdown, HTML, text and CSV.
- Each document shows how it was split, on the page itself, and previews other sizes before anything changes.
- Collections and tags limit a question to some of the documents.

### English, French and Arabic

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/media/arabic-dark.png">
  <img src="docs/media/arabic-light.png" alt="The library in Arabic, laid out from right to left.">
</picture>

- The interface is available in all three languages, in a light and a dark theme.
- Two optional models search many languages by meaning. A question in Arabic then finds a passage in English.
- `Ctrl K` opens everything by keyboard.

## Quick start

You need Linux, Python 3.11 or newer, Node.js 20.19 or newer, about 3 GB of disk space and 4 GB of free memory.

```bash
make install
```

```bash
make start
```

Open <http://localhost:3000> and follow the three steps on the first page. You can add the example documents there.

`make install` also downloads the two search models (about 220 MB). After that everything works offline. The first
`make start` builds the interface. On Ubuntu, the missing packages are installed with
`sudo apt install python3-venv make nodejs npm`; if `node --version` is too old, take a current one from
[nodejs.org](https://nodejs.org/en/download).

**For written answers**, install [Ollama](https://ollama.com/download) and a model, then choose it in Settings:

```bash
ollama pull llama3.2:3b
```

Any server with an OpenAI-compatible API works too. Questions and passages are then sent to the address you enter.

| Command | Effect |
|---|---|
| `make start` | Start the application |
| `make backup FILE=library.zip` | Save documents, conversations and settings to one file |
| `make restore FILE=library.zip` | Bring them back; the current library is moved aside, not deleted |
| `make benchmark` | Compare the four strategies |
| `make dev`, `make test`, `make e2e`, `make lint` | For development |
| `make help` | List all commands |

There is also a setup for [Docker](docs/docker.md) and a server that lets
[other programs search your library](docs/mcp.md) through the Model Context Protocol. Settings that are needed before the
start are in [.env.example](.env.example). The API is documented at <http://127.0.0.1:8000/docs> while the backend runs.

## How it works

```mermaid
flowchart LR
    Q["Question"] --> D["Search by meaning<br/>FAISS"]
    Q --> B["Search by words<br/>BM25"]
    D --> F["Merge both<br/>rankings"]
    B --> F
    F --> R["A second model<br/>reads the best 20"]
    R --> L["Language model<br/>writes the answer"]
    L --> V["Citation check"]
    V --> A["Answer with marks on<br/>the original page"]
```

Take the question "How much time off do new mothers get?"

1. **Two searches run.** The search by meaning puts the passage about parental leave first. The search by words does not
   find it, because no word matches.
2. **The rankings are merged** by position, since the scores of the two searches cannot be compared. The right passage
   falls to rank 11.
3. **A second model reads the question together with each of the best 20 passages.** It is slower but more precise, and it
   puts the right passage back in first place.
4. **The language model gets the best passages** with numbers and is told to cite them.
5. **Code checks every citation** while the text arrives. One that points to nothing is removed.
6. **The passage is found on the page.** Each chunk remembers which characters of the original it came from.

You can follow this question in the Lab; it is the one in the recording above. [Architecture](docs/architecture.md)
describes the parts in detail.

## Results

Measured with `make benchmark`: 56 questions about 14 documents, 3 passes, on a Ryzen 5 5625U laptop processor.

| | By meaning | By words | Merged | Merged and reread |
|---|---|---|---|---|
| Right passage first (Recall@1) | 0.670 | 0.562 | 0.607 | **0.759** |
| Right passage in the first 5 (Recall@5) | **0.929** | 0.714 | 0.848 | 0.902 |
| MRR@10 | 0.802 | 0.636 | 0.749 | **0.848** |
| Average search time | 21 ms | **0.1 ms** | 22 ms | 316 ms |

- **Rereading puts the right passage first most often**, so it is the default. It also takes over 90% of the time.
- **Merging alone was worse than the search by meaning here.** The second model repairs that.
- **The lead over the search by meaning is not certain.** The difference in MRR is +0.045 with a 95% interval from −0.036
  to +0.128. 56 questions, written for this project, cannot decide it.

For documents in other languages the choice of the models matters far more. MRR@10 of the merged search on
public question sets:

| Questions about documents | English models (default) | Models for several languages |
|---|---|---|
| Arabic about Arabic | 0.347 | **0.946** |
| Arabic about English | 0.065 | **0.786** |
| French about French | 0.670 | **0.790** |
| English about English | 0.679 | 0.673 |

The library tells you when it contains documents that the current models do not suit.

With 1,000 documents (5,183 chunks) the server answers 2 s after it was started, the library opens in 0.2 s and a search
takes about 1 s, because these passages are longer than those above.

[All results](docs/benchmark_results/), [how they are measured](docs/benchmarking.md) and
[how evaluation works](docs/evaluation.md).

## Decisions

| Decision | Reason |
|---|---|
| SQLite is the only source of truth | The search indexes can always be made again, so a crash cannot lose documents |
| Exact vector search | At this size an approximate index saves no noticeable time and misses results |
| Citations are checked in code | A prompt cannot guarantee anything |
| Every format becomes Markdown, except PDF | One reader, one way to mark a passage |
| Conversations are off until you choose | Questions can be more private than documents |

Ideas that were measured and **not** kept, with numbers in [Experiments](docs/experiments.md):

- **Merging that adapts to the question.** Five variants won on the tuning questions, none for certain on the others.
- **Giving the model the neighbours of a passage.** The next best passage was more useful in the same space.
- **Marking whether a source supports a sentence.** A small model left half of the cases open and erred in 2 of 19 of the
  rest. Beside a sentence, that would look like proof.
- **A smaller, quantised second model.** Only 6% faster on this processor.

## Technology

| Part | Used |
|---|---|
| Backend | Python, FastAPI, SQLAlchemy, SQLite |
| Search | FAISS, rank-bm25, Sentence-Transformers |
| Documents | PyMuPDF, markdown-it-py; Word, HTML and CSV with the standard library |
| Interface | Next.js, React, TypeScript, Tailwind CSS, PDF.js |
| Tests | pytest, Vitest, Playwright |

```
backend/app/     api, ingestion, retrieval, reranking, generation, evaluation, database
backend/tests/   tests with the real search models and a simulated language model
frontend/        app, components, lib, tests, e2e (browser tests), media (recordings)
examples/        example documents and labelled questions
docs/            architecture, evaluation, experiments, published results
data/            your library (not in Git)
```

## Limitations

- **A checked citation proves that the passage exists, not that it supports the sentence.** Read it.
- **Small language models make mistakes.** In a test with version 1.0, `llama3.2:1b` answered 12 of 14 factual questions
  correctly. Follow-up questions and answers of version 2.0 were only tested with a simulated model.
- **Scanned PDFs are refused**, because there is no text recognition. Run `ocrmypdf` on them first.
- **Tables in PDFs are recognised only if lines are drawn around their cells.** Others are read as text.
- **A sentence that crosses a PDF page is split**, because chunks never cross pages.
- **Declining off-topic questions works for English with the default models only.** It caught 18 of 20 unrelated
  questions and wrongly declined 2 of 56 others.
- **The French and Arabic texts of the interface were not checked by a native reader.** Error messages are in English.
- **One user, no login.** Do not make it reachable from a network.
- **Only tested on Linux.**

## License

[MIT](LICENSE). PyMuPDF, which reads the PDFs, is licensed under the AGPL or commercially. Take this into account
before you distribute the application or offer it as a service.

What changed since version 1.0 is in the [changelog](CHANGELOG.md).
