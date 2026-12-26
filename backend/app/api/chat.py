"""Chat endpoints."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse

from app.api.dependencies import Services
from app.api.errors import ErrorResponse
from app.api.streaming import event_stream
from app.models.chat import ChatRequest, ChatResponse
from app.models.retrieval import MAX_QUERY_LENGTH, Strategy

router = APIRouter(prefix="/api/chat", tags=["chat"])

_ERRORS: dict[int | str, dict[str, Any]] = {
    409: {"model": ErrorResponse, "description": "No LLM is configured"},
    502: {"model": ErrorResponse, "description": "The LLM server failed"},
}


@router.post("", response_model=ChatResponse, responses=_ERRORS)
async def chat(request: ChatRequest, services: Services) -> Any:
    """Answer a question from the library with citations.

    With `"stream": true` the answer arrives as Server-Sent Events: `query` if a follow-up question
    was rewritten, a `stage` event whenever a stage of the search finishes, one `sources` event,
    then `token` events, then `done` (or `error`).
    """
    if request.stream:
        return event_stream(await services.chat.open(request))
    return await services.chat.answer(request)


@router.get("/stream", responses={**_ERRORS, 200: {"content": {"text/event-stream": {}}}})
async def chat_stream(
    services: Services,
    question: Annotated[str, Query(min_length=1, max_length=MAX_QUERY_LENGTH)],
    strategy: Strategy | None = None,
) -> StreamingResponse:
    """The same event stream for `EventSource` clients, which can only send GET requests.
    Prefer `POST /api/chat`: it supports history and keeps questions out of URLs."""
    request = ChatRequest(question=question, strategy=strategy)
    return event_stream(await services.chat.open(request))
