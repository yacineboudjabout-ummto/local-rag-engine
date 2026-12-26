"""Question answering: retrieve, build the prompt, generate, verify citations."""

from __future__ import annotations

import logging
import time
from collections.abc import AsyncIterator, Sequence

from app.conversations.service import ConversationService
from app.core.errors import AppError
from app.core.language import detect_language
from app.core.settings_store import SettingsStore
from app.generation.citations import CitationFilter
from app.generation.context import BuiltPrompt, build_prompt, is_refusal
from app.generation.providers.base import LLMProvider
from app.generation.providers.factory import ProviderFactory, options_from
from app.generation.rewrite import rewrite_question
from app.models.chat import (
    ChatEvent,
    ChatRequest,
    ChatResponse,
    ChatTurn,
    DoneEvent,
    ErrorEvent,
    QueryEvent,
    SourceOut,
    SourcesEvent,
    TokenEvent,
)
from app.models.retrieval import SearchHit, SearchResponse
from app.models.settings import LLMSettings, RuntimeSettings
from app.reranking.relevance import relevance_limit
from app.retrieval.service import RetrievalService

logger = logging.getLogger(__name__)


def prompt_for(
    settings: RuntimeSettings,
    question: str,
    hits: Sequence[SearchHit],
    history: Sequence[ChatTurn] = (),
) -> BuiltPrompt:
    return build_prompt(
        question,
        hits,
        context_window=settings.llm.context_window,
        max_tokens=settings.llm.max_tokens,
        history=history,
        min_relevance=relevance_limit(
            settings.reranker.model, settings.llm.min_relevance, detect_language(question)
        ),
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
        parts.append(prompt.refusal)
        yield TokenEvent(text=prompt.refusal)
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
        answer=prompt.refusal if declined else answer,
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
        conversations: ConversationService,
    ) -> None:
        self._retrieval = retrieval
        self._settings = settings
        self._provider_factory = provider_factory
        self._conversations = conversations

    async def open(self, request: ChatRequest) -> AsyncIterator[ChatEvent]:
        """Wait for the first event, so that what fails before it gets a proper HTTP status. Once
        streaming has begun, errors can only be reported as events."""
        provider = self._provider_factory()
        provider.model = request.model or provider.model
        if request.conversation_id:
            history = self._conversations.prepare(request)
            strategy = request.strategy or self._settings.current.retrieval.strategy
            events = self._events(request, provider, history)
            events = self._conversations.record(request, strategy, events)
        else:
            events = self._events(request, provider, request.history)
        first = await anext(events)

        async def stream() -> AsyncIterator[ChatEvent]:
            try:
                yield first
                async for event in events:
                    yield event
            finally:
                # Reached when the reader stops or leaves; the exchange is recorded as stopped.
                await events.aclose()  # type: ignore[attr-defined]

        return stream()

    async def _events(
        self, request: ChatRequest, provider: LLMProvider, history: Sequence[ChatTurn]
    ) -> AsyncIterator[ChatEvent]:
        started = time.perf_counter()
        settings = self._settings.current
        begun = False
        try:
            question = request.question
            if settings.llm.rewrite_follow_ups and (
                rewritten := await rewrite_question(
                    provider, question, history, options_from(settings.llm)
                )
            ):
                begun = True
                yield QueryEvent(
                    original=question,
                    query=rewritten,
                    duration_ms=(time.perf_counter() - started) * 1000,
                )
                question = rewritten

            search: SearchResponse | None = None
            async for item in self._retrieval.follow(
                question, request.strategy, request.params, scope=request.scope, log=False
            ):
                if isinstance(item, SearchResponse):
                    search = item
                else:
                    begun = True
                    yield item
            assert search is not None

            prompt = prompt_for(settings, question, search.hits, history)
            begun = True
            yield SourcesEvent(
                strategy=search.strategy,
                sources=[
                    SourceOut(number=s.number, label=s.label, hit=s.hit) for s in prompt.sources
                ],
                timings_ms=search.timings_ms,
                retrieval_ms=search.total_ms,
            )
            async for event in generate(provider, settings.llm, prompt):
                if isinstance(event, DoneEvent):
                    total = (time.perf_counter() - started) * 1000
                    await self._retrieval.log("chat", search, total)
                    event = event.model_copy(update={"total_ms": total})
                yield event
        except AppError as error:
            if not begun:
                raise
            logger.warning("Generation failed: %s", error.message)
            yield ErrorEvent(code=error.code, message=error.message)
        except Exception:
            if not begun:
                raise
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
