"""Small helper for measuring named pipeline stages."""

from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import contextmanager


class StageTimer:
    """Accumulates wall-clock milliseconds per stage using a monotonic clock."""

    def __init__(self) -> None:
        self._start = time.perf_counter()
        self.stages: dict[str, float] = {}

    @contextmanager
    def stage(self, name: str) -> Iterator[None]:
        begin = time.perf_counter()
        try:
            yield
        finally:
            elapsed = (time.perf_counter() - begin) * 1000
            self.stages[name] = self.stages.get(name, 0.0) + elapsed

    def total_ms(self) -> float:
        return (time.perf_counter() - self._start) * 1000
