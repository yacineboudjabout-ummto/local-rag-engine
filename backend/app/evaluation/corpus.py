"""Builds an isolated index for a dataset.

Evaluation never touches the user's library: the dataset documents go through the same
ingestion pipeline into an in-memory database and index.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass

from app.core.model_registry import ModelProvider
from app.database.engine import Database
from app.database.repositories import ChunkRepository, DocumentRepository, StoredChunk
from app.evaluation.dataset import LoadedDataset, Question, resolve_evidence
from app.ingestion.pipeline import process_file
from app.ingestion.validation import file_type_for
from app.models.documents import DocumentStatus
from app.models.settings import RuntimeSettings
from app.retrieval.engine import RetrievalEngine
from app.retrieval.index import CorpusIndex

logger = logging.getLogger(__name__)


@dataclass(slots=True, frozen=True)
class LabeledQuestion:
    question: Question
    evidence: list[set[str]]  # chunk ids per evidence quote

    @property
    def relevant(self) -> set[str]:
        return set().union(*self.evidence)


@dataclass(slots=True, frozen=True)
class EvaluationCorpus:
    engine: RetrievalEngine
    questions: list[LabeledQuestion]
    document_count: int
    chunk_count: int
    embedding_model: str


class CorpusBuilder:
    """Keeps the last corpus, so an evaluation and a benchmark with equal settings share it."""

    def __init__(self, models: ModelProvider) -> None:
        self._models = models
        self._lock = threading.Lock()
        self._cached: tuple[tuple[object, ...], EvaluationCorpus] | None = None

    def build(
        self,
        loaded: LoadedDataset,
        settings: RuntimeSettings,
        on_progress: Callable[[float], None] = lambda fraction: None,
    ) -> EvaluationCorpus:
        key = (
            loaded.fingerprint,
            settings.embedding.model,
            settings.chunking.chunk_size,
            settings.chunking.chunk_overlap,
        )
        with self._lock:
            if self._cached is None or self._cached[0] != key:
                self._cached = (key, self._build(loaded, settings, on_progress))
            return self._cached[1]

    def _build(
        self,
        loaded: LoadedDataset,
        settings: RuntimeSettings,
        on_progress: Callable[[float], None],
    ) -> EvaluationCorpus:
        database = Database(None)
        database.create_tables()
        documents, chunks = DocumentRepository(database), ChunkRepository(database)
        index = CorpusIndex(chunks, self._models, directory=None)
        model = settings.embedding.model
        embedder = self._models.embedder(model)
        for position, path in enumerate(loaded.document_paths):
            document_id = f"eval_{position:03d}"
            file_type, _ = file_type_for(path.name)
            processed = process_file(
                path,
                document_id,
                file_type,
                embedder=embedder,
                chunking=settings.chunking,
                batch_size=settings.embedding.batch_size,
            )
            documents.create(
                id=document_id,
                filename=path.name,
                content_hash=document_id,
                file_type=file_type,
                stored_path=path.name,
                size_bytes=path.stat().st_size,
                status=DocumentStatus.READY,
                meta={},
            )
            index.replace_document(processed.embedded, model)
            on_progress((position + 1) / len(loaded.document_paths))

        stored: list[StoredChunk] = list(chunks.by_row_ids(chunks.row_ids()).values())
        questions = [
            LabeledQuestion(question, resolve_evidence(question, stored))
            for question in loaded.dataset.questions
        ]
        logger.info("Built evaluation corpus '%s' with %d chunks", loaded.key, len(stored))
        return EvaluationCorpus(
            RetrievalEngine(index, self._models),
            questions,
            len(loaded.document_paths),
            len(stored),
            model,
        )
