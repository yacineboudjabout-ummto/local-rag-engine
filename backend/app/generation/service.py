"""Question answering: retrieve, build the prompt, generate, verify citations."""

from __future__ import annotations

import logging
import time
from collections.abc import AsyncIterator, Sequence

from app.core.errors import AppError
from app.core.settings_store import SettingsStore
from app.generation.citations import CitationFilter
from app.generation.context import INSUFFICIENT_ANSWER, BuiltPrompt, build_prompt, is_refusal
from app.generation.providers.base import LLMProvider
from app.generation.providers.factory import ProviderFactory, options_from
from app.models.chat import (
    ChatEvent,
    ChatRequest,
    ChatResponse,
    ChatTurn,
    DoneEvent,
    ErrorEvent,
    SourceOut,
    SourcesEvent,
    TokenEvent,
)
from app.models.retrieval import SearchHit, SearchResponse
from app.models.settings import LLMSettings
from app.retrieval.service import RetrievalService

logger = logging.getLogger(__name__)


def prompt_for(
    settings: LLMSettings,
    question: str,
    hits: Sequence[SearchHit],
    history: Sequence[ChatTurn] = (),
) -> BuiltPrompt:
    return build_prompt(
        question,
        hits,
        context_window=settings.context_window,
        max_tokens=settings.max_tokens,
        history=history,
        min_relevance=settings.min_relevance,
    )


async def generate(
    provider: LLMProvider, settings: LLMSettings, prompt: BuiltPrompt
) -> AsyncIterator[TokenEvent | DoneEvent]:
    """Yield checked text as it arrives, then one ``DoneEvent``. Used by chat and by the
    evaluation, so what is measured is what users get."""
    started = time.perf_counter()
    citations = CitationFilter(prompt.sources)
    parts: list[str] = []
    first_token_ms: float | None = None
    options = options_from(settings)

    asked = bool(prompt.sources) and prompt.answerable
    if not asked:
        # Without a relevant passage there is nothing the model could answer from.
        parts.append(INSUFFICIENT_ANSWER)
        yield TokenEvent(text=INSUFFICIENT_ANSWER)
    elif settings.stream:
        async for piece in provider.stream(prompt.messages, options):
            if first_token_ms is None:
                first_token_ms = (time.perf_counter() - started) * 1000
            if text := citations.feed(piece):
                parts.append(text)
                yield TokenEvent(text=text)
    else:
        text = citations.feed(await provider.complete(prompt.messages, options))
        parts.append(text)
        if text:
            yield TokenEvent(text=text)
    if rest := citations.finish().rstrip():
        parts.append(rest)
        yield TokenEvent(text=rest)

    answer = "".join(parts).strip()
    declined = is_refusal(answer)
    elapsed = (time.perf_counter() - started) * 1000
    yield DoneEvent(
        answer=INSUFFICIENT_ANSWER if declined else answer,
        cited_sources=[] if declined else citations.cited,
        removed_citations=citations.removed,
        insufficient_context=declined,
        model=provider.model if asked else None,
        first_token_ms=first_token_ms,
        generation_ms=elapsed,
        total_ms=elapsed,
    )


class ChatService:
    def __init__(
        self,
        retrieval: RetrievalService,
        settings: SettingsStore,
        provider_factory: ProviderFactory,
    ) -> None:
        self._retrieval = retrieval
        self._settings = settings
        self._provider_factory = provider_factory

    async def open(self, request: ChatRequest) -> AsyncIterator[ChatEvent]:
        """Run everything that can fail with a proper HTTP status first, then return the event
        stream. Once streaming has begun, errors can only be reported as events."""
        started = time.perf_counter()
        provider = self._provider_factory()
        search = await self._retrieval.search(
            request.question, request.strategy, request.params, log=False
        )
        return self._events(request, provider, search, started)

    async def _events(
        self,
        request: ChatRequest,
        provider: LLMProvider,
        search: SearchResponse,
        started: float,
    ) -> AsyncIterator[ChatEvent]:
        settings = self._settings.current.llm
        prompt = prompt_for(settings, request.question, search.hits, request.history)
        yield SourcesEvent(
            strategy=search.strategy,
            sources=[SourceOut(number=s.number, label=s.label, hit=s.hit) for s in prompt.sources],
            timings_ms=search.timings_ms,
            retrieval_ms=search.total_ms,
        )
        try:
            async for event in generate(provider, settings, prompt):
                if isinstance(event, DoneEvent):
                    total = (time.perf_counter() - started) * 1000
                    await self._retrieval.log("chat", search, total)
                    event = event.model_copy(update={"total_ms": total})
                yield event
        except AppError as error:
            logger.warning("Generation failed: %s", error.message)
            yield ErrorEvent(code=error.code, message=error.message)
        except Exception:
            logger.exception("Generation failed unexpectedly")
            yield ErrorEvent(code="internal_error", message="Generating the answer failed.")

    async def answer(self, request: ChatRequest) -> ChatResponse:
        """The same pipeline collected into one response."""
        sources: SourcesEvent | None = None
        async for event in await self.open(request):
            if isinstance(event, SourcesEvent):
                sources = event
            elif isinstance(event, ErrorEvent):
                failure = AppError(event.message)
                failure.code = event.code
                failure.status_code = 502 if event.code == "llm_error" else 500
                raise failure
            elif isinstance(event, DoneEvent):
                assert sources is not None
                return ChatResponse(
                    question=request.question,
                    strategy=sources.strategy,
                    sources=sources.sources,
                    retrieval_ms=sources.retrieval_ms,
                    **event.model_dump(exclude={"type", "first_token_ms"}),
                )
        raise AssertionError("the event stream ended without a result")
