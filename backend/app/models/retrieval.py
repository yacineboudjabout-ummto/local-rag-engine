"""Retrieval request, result and parameter schemas."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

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


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=MAX_QUERY_LENGTH)
    strategy: Strategy | None = None
    params: RetrievalParams | None = Field(None, description="Defaults to the saved settings")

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


class SearchResponse(BaseModel):
    query: str
    strategy: Strategy
    params: RetrievalParams
    hits: list[SearchHit]
    timings_ms: dict[str, float]
    total_ms: float
    index_size: int


class CompareResponse(BaseModel):
    query: str
    results: dict[Strategy, SearchResponse]
