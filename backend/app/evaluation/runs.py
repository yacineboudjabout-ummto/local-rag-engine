"""Starts evaluation and benchmark runs in the background and stores their history."""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from collections import Counter
from collections.abc import Awaitable, Callable
from typing import Any, Literal

from app.benchmarking.export import write_exports
from app.benchmarking.runner import BenchmarkRunner
from app.core.config import AppConfig
from app.core.errors import AppError, ConflictError, NotFoundError
from app.core.settings_store import SettingsStore
from app.database.repositories import RunRepository
from app.database.tables import RunRow, utcnow
from app.evaluation.comparison import compare_runs
from app.evaluation.dataset import DatasetCatalog, LoadedDataset
from app.evaluation.runner import EvaluationRunner
from app.models.retrieval import Strategy
from app.models.runs import (
    DatasetInfo,
    RunComparison,
    RunComparisonRequest,
    RunDetail,
    RunSummary,
)

logger = logging.getLogger(__name__)

RunKind = Literal["evaluation", "benchmark"]
Work = Callable[[Callable[[float, str], None]], Awaitable[dict[str, Any]]]


class _Stopped(Exception):
    pass


class RunService:
    def __init__(
        self,
        config: AppConfig,
        settings: SettingsStore,
        runs: RunRepository,
        catalog: DatasetCatalog,
        evaluation: EvaluationRunner,
        benchmark: BenchmarkRunner,
    ) -> None:
        self._config = config
        self._settings = settings
        self._runs = runs
        self._catalog = catalog
        self._evaluation = evaluation
        self._benchmark = benchmark
        self._task: asyncio.Task[None] | None = None
        self._stopping = False

    def recover(self) -> None:
        if count := self._runs.fail_unfinished():
            logger.warning("Marked %d interrupted run(s) as failed", count)

    async def stop(self) -> None:
        self._stopping = True  # checked by the progress callback inside worker threads
        if self._task is not None and not self._task.done():
            await asyncio.wait([self._task], timeout=20)
            self._task.cancel()

    async def wait(self) -> None:
        if self._task is not None:
            await asyncio.shield(self._task)

    # -------------------------------------------------------------------- start

    def start_evaluation(self, dataset: str, strategy: Strategy | None) -> RunSummary:
        settings = self._settings.current
        chosen = strategy or settings.retrieval.strategy
        loaded = self._catalog.load(dataset)

        async def work(progress: Callable[[float, str], None]) -> dict[str, Any]:
            return await self._evaluation.run(loaded, settings, chosen, progress)

        return self._start("evaluation", loaded, {"strategy": chosen.value}, work)

    def start_benchmark(self, dataset: str, repeats: int | None) -> RunSummary:
        settings = self._settings.current
        count = settings.evaluation.benchmark_repeats if repeats is None else repeats
        loaded = self._catalog.load(dataset)

        async def work(progress: Callable[[float, str], None]) -> dict[str, Any]:
            return await asyncio.to_thread(self._benchmark.run, loaded, settings, count, progress)

        return self._start("benchmark", loaded, {"repeats": count}, work)

    def _start(
        self, kind: RunKind, loaded: LoadedDataset, extra: dict[str, Any], work: Work
    ) -> RunSummary:
        if self._task is not None and not self._task.done():
            # Two runs at once would distort each other's latency.
            raise ConflictError("Another evaluation or benchmark is running. Wait for it to end.")
        settings = self._settings.current
        row = self._runs.create(
            id=uuid.uuid4().hex[:12],
            kind=kind,
            status="running",
            dataset=loaded.key,
            message="Starting",
            config={
                **extra,
                "dataset_version": loaded.dataset.version,
                "settings": settings.model_dump(mode="json"),
            },
        )
        self._task = asyncio.create_task(self._execute(row.id, kind, work), name=f"{kind}-run")
        return self._summary(row)

    async def _execute(self, run_id: str, kind: RunKind, work: Work) -> None:
        last_write = 0.0

        def progress(fraction: float, message: str) -> None:
            nonlocal last_write
            if self._stopping:
                raise _Stopped
            now = time.monotonic()
            if now - last_write >= 0.4:  # writing on every step would disturb the timings
                last_write = now
                self._runs.update(run_id, progress=round(fraction, 3), message=message)

        try:
            result = await work(progress)
            outcome: dict[str, Any] = {
                "status": "completed",
                "progress": 1.0,
                "message": None,
                "result": result,
                "finished_at": utcnow(),
            }
            if kind == "benchmark":
                await asyncio.to_thread(self._export, run_id, outcome)
            self._runs.update(run_id, **outcome)
        except (_Stopped, asyncio.CancelledError):
            self._fail(run_id, "The server stopped before this run finished.")
        except AppError as error:
            self._fail(run_id, error.message)
        except Exception:
            logger.exception("Run %s failed", run_id)
            self._fail(run_id, "An unexpected error occurred. The server log has details.")

    def _export(self, run_id: str, outcome: dict[str, Any]) -> None:
        """Files are a copy of what the database holds, so a full disk must not lose the run."""
        run = self.get(run_id, "benchmark").model_copy(update=outcome)
        try:
            write_exports(self._config.benchmarks_dir / run_id, run.model_dump(mode="json"))
        except OSError as error:
            logger.warning("The exports of run %s could not be written: %s", run_id, error)

    def _fail(self, run_id: str, reason: str) -> None:
        self._runs.update(run_id, status="failed", message=None, error=reason, finished_at=utcnow())

    # ------------------------------------------------------------------ history

    def list_runs(self, kind: RunKind, limit: int = 50) -> list[RunSummary]:
        return [self._summary(row) for row in self._runs.list_all(kind, limit)]

    def get(self, run_id: str, kind: RunKind) -> RunDetail:
        row = self._runs.get(run_id, kind)
        if row is None:
            raise NotFoundError(f"No {kind} run with this id exists.")
        return RunDetail(**self._summary(row).model_dump(), result=row.result)

    def latest(self, kind: RunKind) -> RunSummary | None:
        row = self._runs.latest_completed(kind)
        return self._summary(row) if row else None

    def datasets(self) -> list[DatasetInfo]:
        infos = []
        for key in self._catalog.available():
            try:
                dataset = self._catalog.load(key).dataset
            except AppError as error:  # one bad file must not hide the good ones
                infos.append(
                    DatasetInfo(
                        key=key,
                        name=key,
                        version="",
                        description="",
                        documents=0,
                        questions=0,
                        categories={},
                        problem=error.message,
                    )
                )
                continue
            infos.append(
                DatasetInfo(
                    key=key,
                    name=dataset.name,
                    version=dataset.version,
                    description=dataset.description,
                    documents=len(dataset.documents),
                    questions=len(dataset.questions),
                    categories=dict(Counter(q.category for q in dataset.questions)),
                    editable=self._catalog.is_own(key),
                )
            )
        return infos

    def compare(self, kind: RunKind, request: RunComparisonRequest) -> RunComparison:
        before, after = self.get(request.before, kind), self.get(request.after, kind)
        return compare_runs(before, after, request.strategy)

    @staticmethod
    def _summary(row: RunRow) -> RunSummary:
        summary = RunSummary.model_validate(row)
        if row.result is None:
            return summary
        if row.kind == "benchmark":
            summary.summary = {
                name: {
                    "metrics": data["metrics"],
                    "retrieval_ms": data["latency_ms"]["retrieval"]["mean"],
                    "total_ms": data["latency_ms"]["total"]["mean"],
                }
                for name, data in row.result["strategies"].items()
            }
        else:
            summary.summary = {
                "strategy": row.result["strategy"],
                "metrics": row.result["metrics"],
                "faithfulness": row.result["generation"]["faithfulness"],
                "retrieval_ms": row.result["latency_ms"]["retrieval_total"]["mean"],
            }
        return summary
