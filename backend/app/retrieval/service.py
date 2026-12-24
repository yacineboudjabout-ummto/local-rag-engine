"""Search over the user's library with the saved settings."""

from __future__ import annotations

import asyncio

from app.core.settings_store import SettingsStore
from app.database.repositories import QueryLogRepository
from app.models.retrieval import RetrievalParams, SearchResponse, Strategy
from app.retrieval.engine import RetrievalEngine


class RetrievalService:
    def __init__(
        self, engine: RetrievalEngine, settings: SettingsStore, query_log: QueryLogRepository
    ) -> None:
        self._engine = engine
        self._settings = settings
        self._query_log = query_log

    async def search(
        self,
        query: str,
        strategy: Strategy | None = None,
        params: RetrievalParams | None = None,
        *,
        log: bool = True,
        use_cache: bool = True,
    ) -> SearchResponse:
        settings = self._settings.current
        chosen = strategy or settings.retrieval.strategy
        if params is None:
            params = RetrievalParams(**settings.retrieval.model_dump(exclude={"strategy"}))
        # Model inference would block the event loop, so it runs in a worker thread.
        response = await asyncio.to_thread(
            self._engine.search,
            query,
            chosen,
            params,
            reranker_model=settings.reranker.model,
            rerank_batch_size=settings.reranker.batch_size,
            use_cache=use_cache,
        )
        if log:
            await self.log("search", response, response.total_ms)
        return response

    async def log(self, kind: str, response: SearchResponse, total_ms: float) -> None:
        await asyncio.to_thread(
            self._query_log.record, kind, response.strategy.value, response.total_ms, total_ms
        )
