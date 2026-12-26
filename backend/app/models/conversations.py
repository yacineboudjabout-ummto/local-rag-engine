"""Stored conversations."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.models.chat import SourceOut
from app.models.retrieval import Scope, Strategy

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
ExchangeStatus = Literal["answering", "done", "stopped", "error"]


class ConversationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scope: Scope | None = None


class ConversationChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Title


class ConversationSummary(BaseModel):
    id: str
    title: str = Field(description="The first question until it is renamed; empty before that")
    questions: int
    scope: Scope | None
    created_at: datetime
    updated_at: datetime


class ExchangeFailure(BaseModel):
    code: str
    message: str


class ExchangeDetails(BaseModel):
    """What is known about an answer besides its text. Null means it did not get that far."""

    query: str | None = Field(None, description="The rewritten question, if it was rewritten")
    timings_ms: dict[str, float] = Field(default_factory=dict)
    retrieval_ms: float | None = None
    generation_ms: float | None = None
    total_ms: float | None = None
    cited_sources: list[int] = Field(default_factory=list)
    removed_citations: int = 0
    insufficient_context: bool = False
    model: str | None = None
    error: ExchangeFailure | None = None


class ExchangeOut(ExchangeDetails):
    id: str
    question: str
    status: ExchangeStatus
    answer: str
    strategy: Strategy
    sources: list[SourceOut] = Field(description="The passages as they were at that time")
    created_at: datetime


class ConversationOut(ConversationSummary):
    exchanges: list[ExchangeOut]


class DeletedConversations(BaseModel):
    conversations: int
    backups: int = Field(description="Backups of the library that contained conversations")
