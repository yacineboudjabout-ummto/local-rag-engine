"""Server-Sent Events."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Protocol

from fastapi.responses import StreamingResponse


class Event(Protocol):
    @property
    def type(self) -> str: ...

    def model_dump_json(self) -> str: ...


async def _encode(events: AsyncIterator[Event]) -> AsyncIterator[str]:
    async for event in events:
        yield f"event: {event.type}\ndata: {event.model_dump_json()}\n\n"


def event_stream(events: AsyncIterator[Event]) -> StreamingResponse:
    return StreamingResponse(
        _encode(events),
        media_type="text/event-stream",
        # no-transform and X-Accel-Buffering keep proxies from collecting the tokens.
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )
