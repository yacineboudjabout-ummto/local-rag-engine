"""Shared plumbing of the command-line runs. They use the same services, settings and history
as the server, so a run started here also appears in the web interface."""

from __future__ import annotations

import asyncio
import sys
from collections.abc import Callable
from typing import Literal

from app.core.config import AppConfig
from app.core.container import Container
from app.core.logging import configure_logging
from app.models.runs import RunDetail, RunSummary


async def execute(
    kind: Literal["evaluation", "benchmark"], start: Callable[[Container], RunSummary]
) -> RunDetail:
    config = AppConfig(log_level="WARNING")
    configure_logging(config.log_level)
    container = Container(config)
    try:
        run = start(container)
        waiting = asyncio.create_task(container.runs.wait())
        shown = ""
        while not waiting.done():
            await asyncio.wait([waiting], timeout=0.5)
            state = container.runs.get(run.id, kind)
            line = f"{state.progress:4.0%}  {state.message or state.status}"
            if line != shown:
                print(f"\r{line:<60}", end="", file=sys.stderr, flush=True)
                shown = line
        print(file=sys.stderr)
        result = container.runs.get(run.id, kind)
    finally:
        await container.runs.stop()
        await container.http.aclose()
        container.database.dispose()
    if result.status != "completed":
        sys.exit(f"The run failed: {result.error}")
    return result
