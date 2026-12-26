"""Search over the user's library with the saved settings."""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator, Sequence

from app.core.errors import NotFoundError
from app.core.settings_store import SettingsStore
from app.database.collection_repository import CollectionRepository
from app.database.repositories import QueryLogRepository, StoredChunk
from app.models.retrieval import (
    LocateRequest,
    LocateResponse,
    Passage,
    RankedItem,
    RankingsRequest,
    RankingsResponse,
    RerankRequest,
    RerankResponse,
    RetrievalParams,
    Scope,
    SearchResponse,
    StageEvent,
    Strategy,
)
from app.retrieval.engine import Observer, RetrievalEngine
from app.retrieval.text import tokenize


class RetrievalService:
    def __init__(
        self,
        engine: RetrievalEngine,
        settings: SettingsStore,
        query_log: QueryLogRepository,
        collections: CollectionRepository,
    ) -> None:
        self._engine = engine
        self._settings = settings
        self._query_log = query_log
        self._collections = collections

    async def search(
        self,
        query: str,
        strategy: Strategy | None = None,
        params: RetrievalParams | None = None,
        *,
        scope: Scope | None = None,
        log: bool = True,
        use_cache: bool = True,
        observer: Observer | None = None,
    ) -> SearchResponse:
        settings = self._settings.current
        chosen = strategy or settings.retrieval.strategy
        if params is None:
            params = RetrievalParams(**settings.retrieval.model_dump(exclude={"strategy"}))
        used = params

        def run() -> SearchResponse:
            return self._engine.search(
                query,
                chosen,
                used,
                reranker_model=settings.reranker.model,
                rerank_batch_size=settings.reranker.batch_size,
                use_cache=use_cache,
                allowed=self._allowed(scope),
                observer=observer,
            )

        # Model inference would block the event loop, so it runs in a worker thread.
        response = await asyncio.to_thread(run)
        if log:
            await self.log("search", response, response.total_ms)
        return response

    async def follow(
        self,
        query: str,
        strategy: Strategy | None = None,
        params: RetrievalParams | None = None,
        *,
        scope: Scope | None = None,
        log: bool = True,
    ) -> AsyncIterator[StageEvent | SearchResponse]:
        """The same search, reporting every stage when it really finishes, then the result."""
        loop = asyncio.get_running_loop()
        events: asyncio.Queue[StageEvent | None] = asyncio.Queue()

        def observe(event: StageEvent) -> None:  # called from the worker thread
            loop.call_soon_threadsafe(events.put_nowait, event)

        search = asyncio.create_task(
            self.search(
                query,
                strategy,
                params,
                scope=scope,
                log=log,
                observer=observe,
            )
        )
        search.add_done_callback(lambda _: events.put_nowait(None))
        try:
            while (event := await events.get()) is not None:
                yield event
            yield await search
        finally:
            search.cancel()

    # ------------------------------------------------------------------- the Lab

    async def rankings(self, request: RankingsRequest) -> RankingsResponse:
        def run() -> RankingsResponse:
            allowed = self._allowed(request.scope)
            processed, dense, sparse, timer = self._engine.rankings(request.query, allowed=allowed)
            return RankingsResponse(
                query=processed.text,
                index_size=len(self._engine.index) if allowed is None else len(allowed),
                dense=[RankedItem(key=key, score=score) for key, score in dense],
                bm25=[RankedItem(key=key, score=score) for key, score in sparse],
                timings_ms=timer.stages,
            )

        return await asyncio.to_thread(run)

    async def rerank(self, request: RerankRequest) -> RerankResponse:
        settings = self._settings.current.reranker
        started = time.perf_counter()
        scores = await asyncio.to_thread(
            self._engine.rerank,
            request.query,
            request.keys,
            reranker_model=settings.model,
            batch_size=settings.batch_size,
        )
        elapsed = (time.perf_counter() - started) * 1000
        return RerankResponse(scores=scores, duration_ms=elapsed)

    def passages(self, keys: Sequence[int]) -> list[Passage]:
        chunks = self._engine.index.load_chunks(keys)
        return [_passage(chunks[key]) for key in keys if key in chunks]

    async def locate(self, request: LocateRequest) -> LocateResponse:
        """Rank of one passage in complete rankings, not only within the depth of the settings."""
        chunk = self._engine.index.chunks.get(request.chunk_id)
        if chunk is None:
            raise NotFoundError("This passage does not exist any more.")

        def run() -> LocateResponse:
            allowed = self._allowed(request.scope)
            processed, dense, sparse, _ = self._engine.rankings(
                request.query, allowed=allowed, limit=None
            )
            dense_at = next((e for e in enumerate(dense, 1) if e[1][0] == chunk.row_id), None)
            sparse_at = next((e for e in enumerate(sparse, 1) if e[1][0] == chunk.row_id), None)
            own = set(tokenize(chunk.index_text))
            return LocateResponse(
                passage=_passage(chunk),
                index_size=len(self._engine.index) if allowed is None else len(allowed),
                dense_rank=dense_at[0] if dense_at else None,
                dense_score=dense_at[1][1] if dense_at else None,
                bm25_rank=sparse_at[0] if sparse_at else None,
                bm25_score=sparse_at[1][1] if sparse_at else None,
                shared_words=[token for token in processed.tokens if token in own],
            )

        return await asyncio.to_thread(run)

    def _allowed(self, scope: Scope | None) -> list[int] | None:
        """Passages the search may use, or None for all of them."""
        if scope is None or scope.everything:
            return None
        return self._collections.passages_in(scope)

    async def log(self, kind: str, response: SearchResponse, total_ms: float) -> None:
        await asyncio.to_thread(
            self._query_log.record, kind, response.strategy.value, response.total_ms, total_ms
        )


def _passage(chunk: StoredChunk) -> Passage:
    return Passage.model_validate(
        {
            "key": chunk.row_id,
            "chunk_id": chunk.id,
            "document_id": chunk.document_id,
            "filename": chunk.filename,
            "page_number": chunk.page_number,
            "section": chunk.section,
            "chunk_index": chunk.chunk_index,
            "text": chunk.text,
            "positions": chunk.positions,
        }
    )
