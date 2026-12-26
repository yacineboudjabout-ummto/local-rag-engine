"""Retrieval endpoints. They never call an LLM."""

from __future__ import annotations

from collections.abc import AsyncIterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.api.dependencies import Services
from app.api.errors import ErrorResponse
from app.api.streaming import event_stream
from app.models.retrieval import (
    CompareRequest,
    CompareResponse,
    LocateRequest,
    LocateResponse,
    Passage,
    PassagesRequest,
    RankingsRequest,
    RankingsResponse,
    RerankRequest,
    RerankResponse,
    ResultEvent,
    SearchRequest,
    SearchResponse,
    StageEvent,
    Strategy,
)

router = APIRouter(prefix="/api/retrieval", tags=["retrieval"])


@router.post("/search", responses={503: {"model": ErrorResponse}})
async def search(request: SearchRequest, services: Services) -> SearchResponse:
    """Ranked passages with the score every stage gave them. An empty library returns no hits."""
    return await services.retrieval.search(
        request.query, request.strategy, request.params, scope=request.scope
    )


@router.post(
    "/stream",
    response_class=StreamingResponse,
    responses={503: {"model": ErrorResponse}, 200: {"content": {"text/event-stream": {}}}},
)
async def follow_search(request: SearchRequest, services: Services) -> StreamingResponse:
    """The same search as Server-Sent Events: a `stage` event whenever a stage has really finished,
    then `result`."""
    found = services.retrieval.follow(
        request.query, request.strategy, request.params, scope=request.scope
    )
    # The first event is awaited here, so a model that cannot be loaded is still a proper error.
    first = await anext(found)

    async def events() -> AsyncIterator[StageEvent | ResultEvent]:
        yield first if isinstance(first, StageEvent) else ResultEvent(response=first)
        async for item in found:
            yield item if isinstance(item, StageEvent) else ResultEvent(response=item)

    return event_stream(events())


@router.post("/compare", responses={503: {"model": ErrorResponse}})
async def compare(request: CompareRequest, services: Services) -> CompareResponse:
    """Run all four strategies on one query with the same parameters. The query embedding is
    computed every time, because a cached one would make all but the first look faster."""
    results = {
        strategy: await services.retrieval.search(
            request.query, strategy, request.params, scope=request.scope, use_cache=False
        )
        for strategy in Strategy
    }
    return CompareResponse(query=request.query, results=results)


@router.post("/rankings", responses={503: {"model": ErrorResponse}})
async def rankings(request: RankingsRequest, services: Services) -> RankingsResponse:
    """The dense and the BM25 ranking, up to 500 passages each, without fusion or reranking. With
    them a client can apply weights and limits itself and see the effect at once."""
    return await services.retrieval.rankings(request)


@router.post("/rerank", responses={503: {"model": ErrorResponse}})
async def rerank(request: RerankRequest, services: Services) -> RerankResponse:
    """Scores of the reranker for some passages."""
    return await services.retrieval.rerank(request)


@router.post("/passages")
def passages(request: PassagesRequest, services: Services) -> list[Passage]:
    """Passages by key, in the given order. Keys that do not exist any more are left out."""
    return services.retrieval.passages(request.keys)


@router.post("/locate", responses={code: {"model": ErrorResponse} for code in (404, 503)})
async def locate(request: LocateRequest, services: Services) -> LocateResponse:
    """Where any passage of the library stands for a question, however far down that is."""
    return await services.retrieval.locate(request)
