"""Evaluation and benchmark run schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.evaluation.dataset import Category, Question
from app.models.retrieval import Strategy

DEFAULT_DATASET = "nimbus_handbook"


class RunSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    kind: Literal["evaluation", "benchmark"]
    status: Literal["queued", "running", "completed", "failed"]
    progress: float
    message: str | None
    error: str | None
    dataset: str
    config: dict[str, Any]
    created_at: datetime
    finished_at: datetime | None
    summary: dict[str, Any] | None = Field(None, description="Headline numbers, once completed")


class RunDetail(RunSummary):
    result: dict[str, Any] | None = Field(
        None, description="Null until the run has completed. Never estimated."
    )


class EvaluationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset: str = Field(DEFAULT_DATASET, max_length=100)
    strategy: Strategy | None = None


class BenchmarkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset: str = Field(DEFAULT_DATASET, max_length=100)
    repeats: int | None = Field(None, ge=1, le=50)


class DatasetInfo(BaseModel):
    key: str
    name: str
    version: str
    description: str
    documents: int
    questions: int
    categories: dict[str, int]
    editable: bool = Field(False, description="Made from the library; questions can be added")
    problem: str | None = Field(
        None, description="Why the file cannot be used; the counts are 0 in that case"
    )


class EvidenceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str = Field(max_length=100)
    quote: str = Field(min_length=15, max_length=2000)
    page: int | None = Field(None, ge=1)


class QuestionIn(BaseModel):
    """A question with the passage that answers it, marked in a document of the library."""

    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=3, max_length=2000)
    category: Category
    evidence: list[EvidenceIn] = Field(min_length=1, max_length=10)
    expected_answer: str | None = Field(None, max_length=2000)


class DatasetDetail(BaseModel):
    key: str
    name: str
    editable: bool
    documents: list[str]
    questions: list[Question]


class RunComparisonRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    before: str = Field(max_length=32)
    after: str = Field(max_length=32)
    strategy: Strategy | None = Field(None, description="Which strategy of two benchmark runs")


class MetricChange(BaseModel):
    before: float
    after: float
    difference: float
    low: float = Field(description="Lower end of the 95% interval of the difference")
    high: float


class QuestionChange(BaseModel):
    id: str
    question: str
    category: str
    before_rank: int | None = Field(description="Rank of the first right passage; null if missed")
    after_rank: int | None


class RunComparison(BaseModel):
    questions: int = Field(description="Questions that both runs answered")
    metrics: dict[str, MetricChange]
    changes: list[QuestionChange] = Field(description="Largest change first")
    settings_changed: dict[str, list[Any]] = Field(
        description="Settings that differ between the runs, as [before, after]"
    )
