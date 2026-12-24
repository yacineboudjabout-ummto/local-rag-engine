"""Chat schemas."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.retrieval import MAX_QUERY_LENGTH, RetrievalParams, SearchHit, Strategy


class ChatTurn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=20_000)


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=MAX_QUERY_LENGTH)
    history: list[ChatTurn] = Field(default_factory=list, max_length=20)
    strategy: Strategy | None = None
    params: RetrievalParams | None = None
    stream: bool = Field(False, description="Answer with Server-Sent Events instead of JSON")

    @field_validator("question")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("question must contain text")
        return value


class SourceOut(BaseModel):
    number: int
    label: str
    hit: SearchHit


class SourcesEvent(BaseModel):
    """Sent first: the passages the model is given, before any text is generated."""

    type: Literal["sources"] = "sources"
    strategy: Strategy
    sources: list[SourceOut]
    timings_ms: dict[str, float]
    retrieval_ms: float


class TokenEvent(BaseModel):
    type: Literal["token"] = "token"
    text: str


class DoneEvent(BaseModel):
    type: Literal["done"] = "done"
    answer: str
    cited_sources: list[int] = Field(description="Source numbers the answer really cites")
    removed_citations: int = Field(description="Citations to sources that do not exist")
    insufficient_context: bool
    model: str | None
    first_token_ms: float | None
    generation_ms: float
    total_ms: float


class ErrorEvent(BaseModel):
    type: Literal["error"] = "error"
    code: str
    message: str


ChatEvent = SourcesEvent | TokenEvent | DoneEvent | ErrorEvent


class ChatResponse(BaseModel):
    question: str
    answer: str
    strategy: Strategy
    sources: list[SourceOut]
    cited_sources: list[int]
    removed_citations: int
    insufficient_context: bool
    model: str | None
    retrieval_ms: float
    generation_ms: float
    total_ms: float
