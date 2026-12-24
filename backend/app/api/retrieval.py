"""Retrieval endpoints. They never call an LLM."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.dependencies import Services
from app.api.errors import ErrorResponse
from app.models.retrieval import (
    CompareRequest,
    CompareResponse,
    SearchRequest,
    SearchResponse,
    Strategy,
)

router = APIRouter(prefix="/api/retrieval", tags=["retrieval"])


@router.post("/search", responses={503: {"model": ErrorResponse}})
async def search(request: SearchRequest, services: Services) -> SearchResponse:
    """Ranked passages with the score every stage gave them. An empty library returns no hits."""
    return await services.retrieval.search(request.query, request.strategy, request.params)


@router.post("/compare", responses={503: {"model": ErrorResponse}})
async def compare(request: CompareRequest, services: Services) -> CompareResponse:
    """Run all four strategies on one query with the same parameters. The query embedding is
    computed every time, because a cached one would make all but the first look faster."""
    results = {
        strategy: await services.retrieval.search(
            request.query, strategy, request.params, use_cache=False
        )
        for strategy in Strategy
    }
    return CompareResponse(query=request.query, results=results)
