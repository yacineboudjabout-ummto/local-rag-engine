"""Retrieval request, result and parameter schemas."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.documents import Positions

MAX_QUERY_LENGTH = 2000


class Strategy(StrEnum):
    DENSE = "dense"
    BM25 = "bm25"
    HYBRID = "hybrid"
    HYBRID_RERANK = "hybrid_rerank"


class RetrievalParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dense_top_k: int = Field(30, ge=1, le=500)
    bm25_top_k: int = Field(30, ge=1, le=500)
    rrf_k: int = Field(60, ge=1, le=1000, description="RRF smoothing constant")
    dense_weight: float = Field(1.0, ge=0, le=10)
    bm25_weight: float = Field(1.0, ge=0, le=10)
    rerank_candidates: int = Field(20, ge=1, le=200)
    final_top_k: int = Field(5, ge=1, le=100)

    @model_validator(mode="after")
    def _some_weight(self) -> RetrievalParams:
        if self.dense_weight == 0 and self.bm25_weight == 0:
            raise ValueError("dense_weight and bm25_weight cannot both be zero")
        return self


class Scope(BaseModel):
    """Documents to search in: those named here, in one of the collections or with one of the
    tags. An empty scope means the whole library."""

    model_config = ConfigDict(extra="forbid")

    documents: list[str] = Field(default_factory=list, max_length=1000)
    collections: list[str] = Field(default_factory=list, max_length=100)
    tags: list[str] = Field(default_factory=list, max_length=100)

    @property
    def everything(self) -> bool:
        return not (self.documents or self.collections or self.tags)


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=MAX_QUERY_LENGTH)
    strategy: Strategy | None = None
    params: RetrievalParams | None = Field(None, description="Defaults to the saved settings")
    scope: Scope | None = Field(None, description="Defaults to the whole library")

    @field_validator("query")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("query must contain text")
        return value


class CompareRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=MAX_QUERY_LENGTH)
    params: RetrievalParams | None = None
    scope: Scope | None = None

    @field_validator("query")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("query must contain text")
        return value


class HitScores(BaseModel):
    """What each stage thought of a chunk. ``None`` means the stage did not return it."""

    dense_score: float | None = None
    dense_rank: int | None = None
    bm25_score: float | None = None
    bm25_rank: int | None = None
    rrf_score: float | None = None
    rrf_rank: int | None = None
    rerank_score: float | None = None


class SearchHit(BaseModel):
    key: int = Field(description="Identifies the passage in the rankings of the stage events")
    rank: int
    score: float = Field(description="Score of the stage that decided the final order")
    chunk_id: str
    document_id: str
    filename: str
    page_number: int | None
    section: str | None
    chunk_index: int
    text: str
    scores: HitScores
    positions: Positions | None = Field(
        None, description="Place in the original. Null if it is not known"
    )


class SearchResponse(BaseModel):
    query: str
    strategy: Strategy
    params: RetrievalParams
    hits: list[SearchHit]
    timings_ms: dict[str, float]
    total_ms: float
    index_size: int


class RankedItem(BaseModel):
    key: int
    score: float


class StageEvent(BaseModel):
    """Sent at the moment a stage of the search has finished."""

    type: Literal["stage"] = "stage"
    stage: Literal["dense", "bm25", "fused", "reranked"]
    ranking: list[RankedItem]
    elapsed_ms: float = Field(description="Since the search started")


class ResultEvent(BaseModel):
    type: Literal["result"] = "result"
    response: SearchResponse


class RankingsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=MAX_QUERY_LENGTH)
    scope: Scope | None = None


class RankingsResponse(BaseModel):
    """Both rankings before any setting is applied, so a client can try settings by itself."""

    query: str
    index_size: int
    dense: list[RankedItem]
    bm25: list[RankedItem]
    timings_ms: dict[str, float]


class RerankRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=MAX_QUERY_LENGTH)
    keys: list[int] = Field(min_length=1, max_length=200)


class RerankResponse(BaseModel):
    scores: dict[int, float]
    duration_ms: float


class PassagesRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    keys: list[int] = Field(min_length=1, max_length=500)


class Passage(BaseModel):
    key: int
    chunk_id: str
    document_id: str
    filename: str
    page_number: int | None
    section: str | None
    chunk_index: int
    text: str
    positions: Positions | None


class LocateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=MAX_QUERY_LENGTH)
    chunk_id: str = Field(max_length=100)
    scope: Scope | None = None


class LocateResponse(BaseModel):
    """Where one passage stands among all others. Null means the retriever does not find it."""

    passage: Passage
    index_size: int
    dense_rank: int | None
    dense_score: float | None
    bm25_rank: int | None
    bm25_score: float | None
    shared_words: list[str] = Field(description="Words of the question that the passage contains")


class CompareResponse(BaseModel):
    query: str
    results: dict[Strategy, SearchResponse]
