"""Makes a library of 1,000 documents and a long conversation, to see what gets slow.

    RAG_DATA_DIR=/tmp/large ../../backend/.venv/bin/python scale.py make
    ../../backend/.venv/bin/python scale.py measure http://127.0.0.1:8200

The documents are SciFact abstracts, about five in each. Their vectors come from the cache of the
fusion experiment, so making the library takes seconds instead of ten minutes.
"""

from __future__ import annotations

import asyncio
import os
import sys
import time
import uuid
from pathlib import Path

import numpy as np

DOCUMENTS = 1000
EXCHANGES = 200


def make() -> None:
    from fusion import MODEL
    from rankings import dense, models
    from sets import CACHE, load

    from app.core.config import AppConfig
    from app.core.container import Container
    from app.database.repositories import NewChunk
    from app.ingestion.pipeline import PIPELINE_VERSION
    from app.models.retrieval import Strategy
    from app.retrieval.index import EmbeddedDocument

    if "RAG_DATA_DIR" not in os.environ:
        sys.exit("Set RAG_DATA_DIR to an empty folder, so that your own library is not touched.")
    config = AppConfig()
    if config.database_path.exists():
        sys.exit(f"{config.data_dir} already holds a library.")
    data = load("scifact")
    dense(data, data.report, MODEL)  # makes the vectors if they are not in the cache
    vectors = next(
        found
        for path in CACHE.glob("passages-*.npy")
        if (found := np.load(path)).shape == (len(data.passages), 384)
        and abs(float(found[0] @ models.embedder(MODEL).embed_documents([data.passages[0]])[0]))
        > 0.99
    )
    container = Container(config, models=models)
    documents = []
    for number, rows in enumerate(np.array_split(np.arange(len(data.passages)), DOCUMENTS)):
        identifier = f"doc_{number:012x}"
        text = "\n\n".join(f"# {data.passages[i]}" for i in rows)
        (config.documents_dir / f"{identifier}.md").write_text(text, encoding="utf-8")
        container.documents.create(
            id=identifier, filename=f"abstracts-{number:04}.md", content_hash=identifier,
            file_type="markdown", stored_path=f"{identifier}.md", size_bytes=len(text),
            title=data.passages[rows[0]].split("\n")[0], status="ready", progress=1.0,
            chunk_count=len(rows), token_count=300 * len(rows), embedding_model=MODEL, meta={},
            build={"chunk_size": 220, "chunk_overlap": 40, "pipeline": PIPELINE_VERSION},
        )  # fmt: skip
        chunks = [
            NewChunk(f"{identifier}_{n:05}", n, None, None, data.passages[i], 300)
            for n, i in enumerate(rows)
        ]
        documents.append(EmbeddedDocument(identifier, chunks, vectors[rows]))
    container.index.open()
    container.index.replace_all(documents, MODEL)

    talk = uuid.uuid4().hex
    container.conversations._repository.create(talk, None)
    found = asyncio.run(container.retrieval.search(data.report[0].text, Strategy.HYBRID))
    sources = [
        {"number": hit.rank, "label": f"[Source {hit.rank}]", "hit": hit.model_dump(mode="json")}
        for hit in found.hits
    ]
    for number in range(EXCHANGES):
        container.conversations._repository.add_exchange(
            talk, "A long conversation", id=uuid.uuid4().hex, status="done", strategy="hybrid",
            question=f"Question {number}: {data.report[number].text}",
            answer=f"{data.passages[number][:600]} [Source 1]", sources=sources,
            details={"cited_sources": [1], "removed_citations": 0, "insufficient_context": False},
        )  # fmt: skip
    print(f"{len(documents)} documents, {len(container.index)} chunks in {config.data_dir}")


def measure(url: str) -> None:
    import httpx
    from sets import load

    with httpx.Client(base_url=url, timeout=120) as http:

        def times(label: str, count: int, request) -> None:
            spent = []
            for number in range(count):
                started = time.perf_counter()
                request(number).raise_for_status()
                spent.append((time.perf_counter() - started) * 1000)
            print(f"{label:34} median {np.median(spent):7.1f} ms, slowest {max(spent):7.1f} ms")

        questions = [q.text for q in load("scifact").report]
        for strategy in ("bm25", "dense", "hybrid", "hybrid_rerank"):
            times(f"search, {strategy}", 20, lambda n, s=strategy: http.post("/api/retrieval/search", json={"query": questions[n], "strategy": s}))  # fmt: skip  # noqa: E501
        times("list of documents", 10, lambda _: http.get("/api/documents"))
        times("settings", 10, lambda _: http.get("/api/settings"))
        times("list of conversations", 10, lambda _: http.get("/api/conversations"))
        talks = http.get("/api/conversations").json()
        if talks:
            times("open the long conversation", 10, lambda _: http.get(f"/api/conversations/{talks[0]['id']}"))  # fmt: skip  # noqa: E501


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
    if sys.argv[1:2] == ["make"]:
        make()
    elif len(sys.argv) == 3 and sys.argv[1] == "measure":
        measure(sys.argv[2])
    else:
        sys.exit(__doc__)
