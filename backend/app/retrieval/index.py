"""The searchable corpus: chunk rows, vectors and keywords kept in step.

SQLite is the source of truth. FAISS and BM25 are derived from it and repaired if a crash left them
behind. Making vectors again can take minutes, so it happens after the start, and what is ready can
be searched meanwhile.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from app.core.model_registry import ModelProvider
from app.database.repositories import ChunkRepository, NewChunk, StoredChunk
from app.embeddings.base import Vectors
from app.retrieval.bm25 import BM25Index
from app.retrieval.vector_store import VectorStore, create_vector_store

logger = logging.getLogger(__name__)

_MODEL_KEY = "embedding_model"


@dataclass(slots=True)
class EmbeddedDocument:
    document_id: str
    chunks: list[NewChunk]
    vectors: Vectors


class CorpusIndex:
    def __init__(
        self,
        chunks: ChunkRepository,
        models: ModelProvider,
        directory: Path | None,
        vector_store_factory: Callable[[Path | None], VectorStore] = create_vector_store,
    ) -> None:
        self.chunks = chunks
        self._models = models
        self._vectors = vector_store_factory(directory)
        self._bm25 = BM25Index(directory)
        # Guards the in-memory indexes. Searches hold it only for the lookup itself.
        self._lock = threading.RLock()
        self._missing: list[int] = []  # chunks without a vector
        self._missing_model: str | None = None
        self._repaired = 0

    # ------------------------------------------------------------------ state

    @property
    def embedding_model(self) -> str | None:
        """The model that produced the stored vectors. Queries must use the same one."""
        if len(self._vectors):
            return self._vectors.metadata.get(_MODEL_KEY)
        return self._missing_model if self._missing else None

    @property
    def pending(self) -> tuple[int, int] | None:
        """Finished and all chunks of a running repair."""
        return (self._repaired, self._repaired + len(self._missing)) if self._missing else None

    def __len__(self) -> int:
        """Chunks that can be found. During a repair some of them only by their words."""
        return len(self._bm25)

    def open(self) -> None:
        """Load persisted indexes and compare them with the database. Vectors that are missing are
        only noted; ``repair`` makes them."""
        with self._lock:
            expected = set(self.chunks.row_ids())
            self._vectors.load()
            self._bm25.load()
            self._check_vectors(expected)
            self._reconcile_bm25(expected)
            self._bm25.build()

    def _check_vectors(self, expected: set[int]) -> None:
        present = self._vectors.ids()
        if present == expected:
            return
        orphans, missing = present - expected, sorted(expected - present)
        logger.warning(
            "Repairing the vector index: %d orphaned, %d missing", len(orphans), len(missing)
        )
        self._vectors.remove(sorted(orphans))
        if missing:
            stored_with = self._vectors.metadata.get(_MODEL_KEY) if len(self._vectors) else None
            self._missing_model = stored_with or self._model_from_documents(missing)
        self._vectors.save()
        self._missing, self._repaired = missing, 0

    def repair(self, batch: int = 128, on_progress: Callable[[], None] = lambda: None) -> None:
        """Embed what ``open`` found missing. Blocking. Every batch is saved, so a restart goes on
        where this one stopped."""
        while self._missing:
            part = self._missing[:batch]
            model = self.embedding_model
            assert model is not None
            embedder = self._models.embedder(model)
            if self._vectors.dimension != embedder.dimension:
                with self._lock:
                    self._vectors.reset(embedder.dimension, {_MODEL_KEY: model})
                    self._missing, self._repaired = self.chunks.row_ids(), 0
                continue
            stored = self.chunks.by_row_ids(part)
            present = [i for i in part if i in stored]
            vectors = embedder.embed_documents([stored[i].index_text for i in present])
            with self._lock:
                if self._missing[: len(part)] != part:
                    continue  # documents were deleted meanwhile, so look again
                if present:
                    self._vectors.add(present, vectors)
                    self._vectors.save()
                self._missing = self._missing[len(part) :]
                self._repaired = self._repaired + len(part) if self._missing else 0
            on_progress()

    def _model_from_documents(self, row_ids: Sequence[int]) -> str:
        chunk = self.chunks.by_row_ids(row_ids[:1])[row_ids[0]]
        return str(chunk.metadata[_MODEL_KEY])

    def _reconcile_bm25(self, expected: set[int]) -> None:
        present = self._bm25.ids()
        if present == expected:
            return
        self._bm25.remove(sorted(present - expected))
        missing = sorted(expected - present)
        self._bm25.add({i: c.index_text for i, c in self.chunks.by_row_ids(missing).items()})
        self._bm25.save()

    # ----------------------------------------------------------------- writes

    def replace_document(self, document: EmbeddedDocument, model: str) -> None:
        """Add a document, or replace its previous version, in one step."""
        self._commit([document], model, reset=False)

    def replace_all(self, documents: Sequence[EmbeddedDocument], model: str) -> None:
        """Swap the whole corpus, e.g. after switching the embedding model."""
        self._commit(documents, model, reset=True)

    def _commit(self, documents: Sequence[EmbeddedDocument], model: str, *, reset: bool) -> None:
        dimension = self._models.embedder(model).dimension
        with self._lock:
            active = self.embedding_model
            if not reset and active is not None and active != model:
                raise RuntimeError(f"the index holds {active} vectors; cannot add {model} vectors")
            for document in documents:
                for chunk in document.chunks:
                    chunk.metadata[_MODEL_KEY] = model
            removed, added = self.chunks.replace_for_documents(
                {document.document_id: document.chunks for document in documents}
            )
            if reset:
                self._missing = []
            if reset or active is None or self._vectors.dimension is None:
                self._vectors.reset(dimension, {_MODEL_KEY: model})
            else:
                self._vectors.remove(removed)
            if reset:
                self._bm25.reset()
            else:
                self._bm25.remove(removed)
            for document in documents:
                row_ids = added[document.document_id]
                self._vectors.add(row_ids, document.vectors)
                self._bm25.add(
                    {i: c.index_text for i, c in zip(row_ids, document.chunks, strict=True)}
                )
            self._save()

    def forget(self, row_ids: Sequence[int]) -> None:
        """Drop chunks whose database rows are being deleted."""
        with self._lock:
            self._vectors.remove(row_ids)
            self._bm25.remove(row_ids)
            gone = set(row_ids)
            self._missing = [i for i in self._missing if i not in gone]
            self._save()

    def _save(self) -> None:
        self._vectors.save()
        self._bm25.save()

    # ----------------------------------------------------------------- lookups

    def known_vectors(self, document_id: str, model: str) -> dict[str, Vectors]:
        """Vectors of a document's current chunks by the text they were made from. Indexing the
        document again only has to embed what is not in here."""
        with self._lock:
            if self.embedding_model != model:
                return {}
            row_ids = self.chunks.row_ids(document_id)
            stored = self.chunks.by_row_ids(row_ids)
            indexed = self._vectors.ids()
            present = [i for i in row_ids if i in stored and i in indexed]
            vectors = self._vectors.get(present)
        return {stored[i].index_text: v for i, v in zip(present, vectors, strict=True)}

    def search_vectors(
        self, vector: Vectors, k: int, allowed: Sequence[int] | None = None
    ) -> list[tuple[int, float]]:
        with self._lock:
            if self._vectors.dimension != np.asarray(vector).shape[-1]:
                return []  # the corpus was swapped between embedding the query and searching
            return self._vectors.search(vector, k, allowed)

    def search_keywords(
        self, tokens: Sequence[str], k: int, allowed: Sequence[int] | None = None
    ) -> list[tuple[int, float]]:
        with self._lock:
            return self._bm25.search(tokens, k, allowed)

    def load_chunks(self, row_ids: Sequence[int]) -> dict[int, StoredChunk]:
        return self.chunks.by_row_ids(row_ids)
