"""The searchable corpus: chunk rows, vectors and keywords kept in step.

SQLite is the source of truth. FAISS and BM25 are derived from it and repaired on startup if a
crash left them behind.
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

    # ------------------------------------------------------------------ state

    @property
    def embedding_model(self) -> str | None:
        """The model that produced the stored vectors. Queries must use the same one."""
        return self._vectors.metadata.get(_MODEL_KEY) if len(self._vectors) else None

    def __len__(self) -> int:
        return len(self._vectors)

    def open(self) -> None:
        """Load persisted indexes and reconcile them with the database."""
        with self._lock:
            expected = set(self.chunks.row_ids())
            self._vectors.load()
            self._bm25.load()
            self._reconcile_vectors(expected)
            self._reconcile_bm25(expected)
            self._bm25.build()

    def _reconcile_vectors(self, expected: set[int]) -> None:
        present = self._vectors.ids()
        if present == expected:
            return
        orphans, missing = present - expected, sorted(expected - present)
        logger.warning(
            "Repairing the vector index: %d orphaned, %d missing", len(orphans), len(missing)
        )
        self._vectors.remove(sorted(orphans))
        if missing:
            model = self._vectors.metadata.get(_MODEL_KEY) or self._model_from_documents(missing)
            embedder = self._models.embedder(model)
            if self._vectors.dimension != embedder.dimension:
                self._vectors.reset(embedder.dimension, {_MODEL_KEY: model})
                missing = sorted(expected)
            stored = self.chunks.by_row_ids(missing)
            self._vectors.add(
                missing, embedder.embed_documents([stored[i].index_text for i in missing])
            )
        self._vectors.save()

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
            if reset or active is None:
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
            self._save()

    def _save(self) -> None:
        self._vectors.save()
        self._bm25.save()

    # ----------------------------------------------------------------- lookups

    def search_vectors(self, vector: Vectors, k: int) -> list[tuple[int, float]]:
        with self._lock:
            if self._vectors.dimension != np.asarray(vector).shape[-1]:
                return []  # the corpus was swapped between embedding the query and searching
            return self._vectors.search(vector, k)

    def search_keywords(self, tokens: Sequence[str], k: int) -> list[tuple[int, float]]:
        with self._lock:
            return self._bm25.search(tokens, k)

    def load_chunks(self, row_ids: Sequence[int]) -> dict[int, StoredChunk]:
        return self.chunks.by_row_ids(row_ids)
