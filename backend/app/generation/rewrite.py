"""Makes follow-up questions stand alone.

The search sees one question at a time, so "and how long does that take?" finds nothing useful.
The configured model rewrites it with the conversation in view. That costs a call to the model,
so questions that do not need it are searched as they are, and so is every question for which the
rewriting fails. The interface shows the rewritten question, because it decides what is found.
"""

from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Sequence
from dataclasses import replace

from app.core.errors import AppError
from app.generation.context import is_refusal, without_citations
from app.generation.providers.base import GenerationOptions, LLMProvider, Message
from app.ingestion.chunking import split_sentences
from app.models.chat import ChatTurn
from app.retrieval.text import STOPWORDS, fold

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 15.0
_MAX_LENGTH = 300
_MAX_TURNS = 4  # two questions with their answers
_MAX_TURN_LENGTH = 600

_PROMPT = """You rewrite the last question of a conversation so that it can be understood without \
the conversation.

Rules:
1. Replace words such as "it", "that" or "there" by what they refer to.
2. Keep the language and the meaning of the question. Do not answer it.
3. Reply with the rewritten question only.

Example:
User: Who approves a firewall change?
Assistant: The network team approves it.
Last question: and in an emergency?
Rewritten: Who approves a firewall change in an emergency?"""

# Words that point back into the conversation, folded like search terms.
_REFERENCES = frozenset(
    fold(
        """it its that this those these they them their there he she him her his hers then one ones
        else also same latter former instead otherwise
        cela ça ceci celui celle ceux celles il elle ils elles lui leur leurs y en là alors aussi
        ذلك هذا هذه تلك هو هي هم هناك عنه عنها فيه فيها به بها له لها منه منها ايضا"""
    ).split()
)
_CONTINUES = re.compile(
    r"^(?:and|but|so|or|what about|how about|et|mais|donc|ou|et pour|qu'en est-il|لكن|ماذا عن)\b"
    r"|^و\w"
)
_WORD = re.compile(r"[^\W_]+(?:['-][^\W_]+)*")
_IDENTIFIER = re.compile(r"\b(?=[\w.-]*\d)(?=[\w.-]*[^\W\d_])[\w.-]{3,}\b")
_LABEL = re.compile(
    r"^\s*(?:rewritten|standalone|rewritten question|standalone question)\s*:\s*", re.I
)
_FEW_WORDS = 3


def needs_context(question: str) -> bool:
    text = fold(question).strip()
    if _CONTINUES.search(text):
        return True
    words = _WORD.findall(text)
    # French joins the pronoun with a hyphen: "prend-il", "faut-il".
    pieces = {piece for word in words for piece in word.split("-")}
    if pieces & _REFERENCES and not _names_its_subject(words):
        return True
    return len(words) <= _FEW_WORDS and not _IDENTIFIER.search(text)


def _names_its_subject(words: Sequence[str]) -> bool:
    """A long question usually says what it is about, even if a pronoun occurs in it."""
    return sum(len(w) > 3 and w not in STOPWORDS and w not in _REFERENCES for w in words) >= 5


async def rewrite_question(
    provider: LLMProvider,
    question: str,
    history: Sequence[ChatTurn],
    options: GenerationOptions,
    *,
    timeout_seconds: float = TIMEOUT_SECONDS,
) -> str | None:
    """The question in a form that stands alone, or None to use it as it is."""
    if not history or not needs_context(question):
        return None
    conversation = "\n".join(
        f"{'User' if turn.role == 'user' else 'Assistant'}: "
        f"{' '.join(without_citations(turn.content).split())[:_MAX_TURN_LENGTH]}"
        for turn in history[-_MAX_TURNS:]
    )
    messages: list[Message] = [
        {"role": "system", "content": _PROMPT},
        {"role": "user", "content": f"{conversation}\nLast question: {question}\nRewritten:"},
    ]
    short = replace(options, temperature=0.0, max_tokens=min(options.max_tokens, 100))
    try:
        async with asyncio.timeout(timeout_seconds):
            reply = await provider.complete(messages, short)
    except (AppError, TimeoutError) as error:
        logger.info("A follow-up question was not rewritten: %s", type(error).__name__)
        return None
    return _usable(reply, question)


def _usable(reply: str, question: str) -> str | None:
    lines = [line for line in reply.strip().splitlines() if line.strip()]
    if not lines:
        return None
    text = _LABEL.sub("", lines[0]).strip().strip("\"'“”«»").strip()
    # Small models sometimes answer instead. An answer has several sentences and no question.
    answered = len(split_sentences(text)) > 1 and not text.rstrip().endswith(("?", "؟"))
    if not text or len(text) > _MAX_LENGTH or answered or is_refusal(text):
        return None
    return None if fold(text) == fold(question) else text
