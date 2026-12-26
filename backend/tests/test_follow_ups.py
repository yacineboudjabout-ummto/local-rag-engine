"""Follow-up questions are made to stand alone before the search."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

import pytest

from app.core.errors import LLMError
from app.generation.providers.base import GenerationOptions, Message, ProviderStatus
from app.generation.rewrite import needs_context, rewrite_question
from app.models.chat import ChatTurn

HISTORY = [
    ChatTurn(role="user", content="How is a master encryption key rotated?"),
    ChatTurn(role="assistant", content="An engineer starts the rotation job [Source 1, Page 2]."),
]
OPTIONS = GenerationOptions(temperature=0.7, max_tokens=768, context_window=4096)


class Provider:
    name = model = "test"

    def __init__(self, reply: str | Exception, delay: float = 0) -> None:
        self.reply, self.delay = reply, delay
        self.calls: list[tuple[list[Message], GenerationOptions]] = []

    async def complete(self, messages: list[Message], options: GenerationOptions) -> str:
        self.calls.append((messages, options))
        await asyncio.sleep(self.delay)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply

    def stream(self, messages: list[Message], options: GenerationOptions) -> AsyncIterator[str]:
        raise NotImplementedError

    async def check(self) -> ProviderStatus:
        raise NotImplementedError


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("and how long does that take?", True),
        ("Why?", True),
        ("Who is allowed to do it?", True),
        ("What about the backup keys?", True),
        ("Et combien de temps cela prend-il ?", True),
        ("Pourquoi ?", True),
        ("وكم يستغرق ذلك؟", True),
        ("لماذا؟", True),
        ("How often are database backups tested for restorability?", False),
        ("What does GW-504 mean?", False),  # an identifier stands for itself
        ("Combien de jours de congé un employé reçoit-il par an ?", False),
    ],
)
def test_recognises_questions_that_need_the_conversation(question: str, expected: bool) -> None:
    assert needs_context(question) is expected


async def test_a_follow_up_is_rewritten_with_the_conversation() -> None:
    provider = Provider('Standalone question: "How long does rotating a master key take?"\n')
    result = await rewrite_question(provider, "and how long does that take?", HISTORY, OPTIONS)
    assert result == "How long does rotating a master key take?"
    messages, options = provider.calls[0]
    prompt = messages[-1]["content"]
    assert "master encryption key" in prompt and "and how long does that take?" in prompt
    assert "[Source" not in prompt
    assert options.temperature == 0 and options.max_tokens <= 100


async def test_no_call_without_history_or_need() -> None:
    provider = Provider("should not be used")
    assert await rewrite_question(provider, "and how long does that take?", [], OPTIONS) is None
    standalone = "How often are database backups tested for restorability?"
    assert await rewrite_question(provider, standalone, HISTORY, OPTIONS) is None
    assert provider.calls == []


@pytest.mark.parametrize(
    "reply",
    [
        LLMError("down"),
        "",
        "   \n",
        "x" * 500,
        "It takes about ten minutes. The job runs in the background. Nothing else is needed.",
        "and how long does that take?",
        "The indexed documents do not contain enough information to answer this question.",
    ],
)
async def test_an_unusable_reply_keeps_the_original(reply: str | Exception) -> None:
    question = "and how long does that take?"
    assert await rewrite_question(Provider(reply), question, HISTORY, OPTIONS) is None


async def test_a_slow_model_does_not_hold_up_the_search() -> None:
    provider = Provider("How long does it take?", delay=5)
    async with asyncio.timeout(1):
        result = await rewrite_question(provider, "Why?", HISTORY, OPTIONS, timeout_seconds=0.05)
    assert result is None
