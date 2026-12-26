"""Builds the object graph once at startup. Nothing else in the code base creates services."""

from __future__ import annotations

import asyncio
import logging

import httpx

from app import __version__
from app.benchmarking.runner import BenchmarkRunner
from app.conversations.service import ConversationService
from app.core.config import AppConfig
from app.core.model_registry import ModelRegistry
from app.core.settings_store import SettingsStore
from app.database.collection_repository import CollectionRepository
from app.database.conversation_repository import ConversationRepository
from app.database.engine import Database
from app.database.repositories import (
    ChunkRepository,
    DocumentRepository,
    QueryLogRepository,
    RunRepository,
    SettingsRepository,
)
from app.evaluation.authoring import DatasetAuthor
from app.evaluation.corpus import CorpusBuilder
from app.evaluation.dataset import DatasetCatalog
from app.evaluation.runner import EvaluationRunner
from app.evaluation.runs import RunService
from app.generation.providers.factory import make_provider_factory
from app.generation.service import ChatService
from app.ingestion.service import IngestionService
from app.retrieval.engine import RetrievalEngine
from app.retrieval.index import CorpusIndex
from app.retrieval.service import RetrievalService

logger = logging.getLogger(__name__)


class Container:
    def __init__(
        self,
        config: AppConfig,
        *,
        http: httpx.AsyncClient | None = None,
        models: ModelRegistry | None = None,
    ) -> None:
        """``http`` and ``models`` can be supplied by tests; both are created when omitted."""
        config.ensure_directories()
        self.config = config
        self.database = Database(config.database_path)
        self.database.prepare()
        self.documents = DocumentRepository(self.database)
        self.chunks = ChunkRepository(self.database)
        self.query_log = QueryLogRepository(self.database)
        self.collections = CollectionRepository(self.database)
        self.settings = SettingsStore(SettingsRepository(self.database), config)
        self._owns_models = models is None
        self.models = models or ModelRegistry(
            config.device, config.cpu_threads, config.models_offline
        )
        self.http = http or httpx.AsyncClient(
            headers={"User-Agent": f"local-rag-engine/{__version__}"}
        )

        self.index = CorpusIndex(self.chunks, self.models, config.indexes_dir)
        self.retrieval = RetrievalService(
            RetrievalEngine(self.index, self.models),
            self.settings,
            self.query_log,
            self.collections,
        )
        self.ingestion = IngestionService(
            config, self.settings, self.documents, self.index, self.models
        )
        self.provider_factory = make_provider_factory(self.http, self.settings)
        self.conversations = ConversationService(
            ConversationRepository(self.database), self.settings
        )
        self.chat = ChatService(
            self.retrieval, self.settings, self.provider_factory, self.conversations
        )

        corpora = CorpusBuilder(self.models)
        catalog = DatasetCatalog(
            [config.examples_dir / "evaluation_dataset", config.evaluation_dir],
            [config.examples_dir / "documents"],
        )
        self.dataset_author = DatasetAuthor(config, catalog, self.ingestion)
        self.runs = RunService(
            config,
            self.settings,
            RunRepository(self.database),
            catalog,
            EvaluationRunner(corpora, self.models, self.provider_factory),
            BenchmarkRunner(corpora, self.models),
        )
        self._warmup: asyncio.Task[None] | None = None

    async def start(self) -> None:
        await asyncio.to_thread(self.index.open)
        self.runs.recover()
        self.conversations.recover()
        await self.ingestion.start()
        if len(self.index):
            # Load models now so the first search is not the slow one.
            self._warmup = asyncio.create_task(asyncio.to_thread(self._load_models))
        logger.info("Ready with %d indexed chunks", len(self.index))

    async def stop(self) -> None:
        await self.runs.stop()
        await self.ingestion.stop()
        if self._warmup is not None:
            await asyncio.gather(self._warmup, return_exceptions=True)
        await self.http.aclose()
        if self._owns_models:
            self.models.close()
        self.database.dispose()
        logger.info("Shut down cleanly")

    def _load_models(self) -> None:
        try:
            if model := self.index.embedding_model:
                self.models.embedder(model)
            self.models.reranker(self.settings.current.reranker.model)
        except Exception as error:
            logger.warning("Models could not be preloaded: %s", error)
