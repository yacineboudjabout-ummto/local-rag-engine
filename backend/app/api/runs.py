"""Evaluation and benchmark endpoints. Runs execute in the background: start one, then poll it."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query, Response

from app.api.dependencies import Services
from app.api.errors import ErrorResponse
from app.benchmarking.export import questions_csv, summary_csv
from app.core.errors import ConflictError
from app.models.runs import (
    BenchmarkRequest,
    DatasetDetail,
    DatasetInfo,
    EvaluationRequest,
    QuestionIn,
    RunComparison,
    RunComparisonRequest,
    RunDetail,
    RunSummary,
)

evaluation_router = APIRouter(prefix="/api/evaluation", tags=["evaluation"])
benchmark_router = APIRouter(prefix="/api/benchmark", tags=["benchmark"])

_START: dict[int | str, dict[str, Any]] = {
    404: {"model": ErrorResponse},
    409: {"model": ErrorResponse, "description": "Another run is in progress"},
}
Limit = Annotated[int, Query(ge=1, le=200)]


@evaluation_router.get("/datasets")
def list_datasets(services: Services) -> list[DatasetInfo]:
    return services.runs.datasets()


_AUTHOR: dict[int | str, dict[str, Any]] = {
    code: {"model": ErrorResponse} for code in (404, 409, 422)
}


@evaluation_router.get("/datasets/{key}", responses={404: {"model": ErrorResponse}})
def get_dataset(key: str, services: Services) -> DatasetDetail:
    return services.dataset_author.detail(key)


@evaluation_router.post("/datasets/{key}/questions", status_code=201, responses=_AUTHOR)
def add_question(key: str, question: QuestionIn, services: Services) -> DatasetDetail:
    """Save a question with the quote that answers it. The first one creates the dataset."""
    return services.dataset_author.add(key, question)


@evaluation_router.delete("/datasets/{key}/questions/{question_id}", responses=_AUTHOR)
def remove_question(key: str, question_id: str, services: Services) -> DatasetDetail:
    return services.dataset_author.remove(key, question_id)


@evaluation_router.post("/compare", responses=_AUTHOR)
def compare_evaluations(request: RunComparisonRequest, services: Services) -> RunComparison:
    """What got better or worse between two runs, with a 95% interval for every difference."""
    return services.runs.compare("evaluation", request)


@evaluation_router.post("/run", status_code=202, responses=_START)
async def run_evaluation(services: Services, request: EvaluationRequest) -> RunSummary:
    return services.runs.start_evaluation(request.dataset, request.strategy)


@evaluation_router.get("/results")
def list_evaluations(services: Services, limit: Limit = 50) -> list[RunSummary]:
    return services.runs.list_runs("evaluation", limit)


@evaluation_router.get("/results/{run_id}", responses={404: {"model": ErrorResponse}})
def get_evaluation(run_id: str, services: Services) -> RunDetail:
    return services.runs.get(run_id, "evaluation")


@benchmark_router.post("/run", status_code=202, responses=_START)
async def run_benchmark(services: Services, request: BenchmarkRequest) -> RunSummary:
    return services.runs.start_benchmark(request.dataset, request.repeats)


@benchmark_router.post("/compare", responses=_AUTHOR)
def compare_benchmarks(request: RunComparisonRequest, services: Services) -> RunComparison:
    """The same for one strategy of two benchmark runs."""
    return services.runs.compare("benchmark", request)


@benchmark_router.get("/results")
def list_benchmarks(services: Services, limit: Limit = 50) -> list[RunSummary]:
    return services.runs.list_runs("benchmark", limit)


@benchmark_router.get("/results/{run_id}", responses={404: {"model": ErrorResponse}})
def get_benchmark(run_id: str, services: Services) -> RunDetail:
    return services.runs.get(run_id, "benchmark")


@benchmark_router.get(
    "/results/{run_id}/export",
    responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
)
def export_benchmark(
    run_id: str,
    services: Services,
    format: Literal["json", "csv", "questions_csv"] = "json",
) -> Response:
    """Download a completed run."""
    run = services.runs.get(run_id, "benchmark")
    if run.result is None:
        raise ConflictError("This run has no results to export.")
    if format == "json":
        content, media_type, name = (
            run.model_dump_json(indent=2),
            "application/json",
            "results.json",
        )
    elif format == "csv":
        content, media_type, name = summary_csv(run.result), "text/csv", "summary.csv"
    else:
        content, media_type, name = questions_csv(run.result), "text/csv", "questions.csv"
    disposition = f'attachment; filename="benchmark-{run.id}-{name}"'
    return Response(content, media_type=media_type, headers={"Content-Disposition": disposition})
