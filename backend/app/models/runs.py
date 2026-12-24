"""Evaluation and benchmark run schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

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
