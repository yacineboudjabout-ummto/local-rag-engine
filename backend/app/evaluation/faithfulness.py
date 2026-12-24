"""LLM-judged faithfulness, with a check of the judge itself.

Faithfulness = statements of the answer that the passages support / all statements.

Two precautions, both added after a small model produced a high but meaningless score:

* The answer is split into statements by code. A judge that may choose the statements tends to
  pick sentences from the passages, which are then of course supported.
* Every request also contains control statements whose truth is known: a sentence taken from the
  passages, and a sentence from a document that is not among them. A judge that gets too many of
  these wrong is guessing, and its verdicts are not reported as a score.

Even then the result is an estimate and not ground truth.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Any

from app.generation.context import INSUFFICIENT_ANSWER
from app.generation.providers.base import GenerationOptions, LLMProvider, Message
from app.ingestion.chunking import split_sentences

MIN_JUDGE_ACCURACY = 0.8
MAX_STATEMENTS = 12
_MIN_WORDS = 3

JUDGE_PROMPT = """You check whether statements are supported by sources.

A statement is supported only if the sources say the same thing. If the sources contradict it or \
do not mention it, it is not supported, even if it is true.

Reply with JSON only: one entry per statement number, true if supported and false if not. \
Example: {"1": true, "2": false}"""

_ATTRIBUTION = re.compile(
    r",?\s*\b(?:according to|as (?:stated|mentioned|described|noted) in)\s*"
    r"(?:\[Source \d+(?:, Page \d+)?\][,\s]*(?:and\s*)?)+",
    re.IGNORECASE,
)
_CITATION = re.compile(r"\s*\[Source \d+(?:, Page \d+)?\]")
_LIST_MARKER = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+")
_THINKING = re.compile(r"<think>.*?</think>", re.DOTALL)


@dataclass(slots=True, frozen=True)
class Control:
    statement: str
    supported: bool


@dataclass(slots=True, frozen=True)
class Judgement:
    score: float | None
    statements: tuple[dict[str, Any], ...] = ()
    controls_correct: int = 0
    controls_total: int = 0
    problem: str | None = None


def split_statements(answer: str) -> list[str]:
    """Sentences of the answer without citations, attributions and the refusal sentence."""
    text = answer.replace(INSUFFICIENT_ANSWER, "")
    text = _CITATION.sub("", _ATTRIBUTION.sub(" ", text))
    text = re.sub(r" +([.,;!?])", r"\1", text)
    statements = []
    for line in text.splitlines():
        for sentence in split_sentences(_LIST_MARKER.sub("", line).strip()):
            sentence = sentence.strip(" ,;")
            if len(re.findall(r"\w+", sentence)) >= _MIN_WORDS:
                statements.append(sentence)
    return list(dict.fromkeys(statements))[:MAX_STATEMENTS]


async def judge_faithfulness(
    provider: LLMProvider,
    answer: str,
    context: str,
    controls: Sequence[Control],
    options: GenerationOptions,
) -> Judgement:
    statements = split_statements(answer)
    if not statements:
        return Judgement(None, problem="The answer contains no statement to check.")
    # Mixed in a fixed but arbitrary order, so position does not give the controls away.
    items: list[str] = sorted(
        {*statements, *(control.statement for control in controls)},
        key=lambda text: hashlib.sha256(text.encode()).digest(),
    )
    numbered = "\n".join(f"{number}. {text}" for number, text in enumerate(items, start=1))
    messages: list[Message] = [
        {"role": "system", "content": JUDGE_PROMPT},
        {"role": "user", "content": f"{context}\n\nStatements:\n{numbered}"},
    ]
    keys = [str(number) for number in range(1, len(items) + 1)]
    schema = {
        "type": "object",
        "properties": {key: {"type": "boolean"} for key in keys},
        "required": keys,
    }
    reply = await provider.complete(messages, replace(options, temperature=0.0, json_schema=schema))
    verdicts = parse_verdicts(reply, len(items))
    if verdicts is None:
        return Judgement(None, problem="The judge's reply could not be read.")

    by_text = dict(zip(items, verdicts, strict=True))
    checked = tuple({"statement": text, "supported": by_text[text]} for text in statements)
    return Judgement(
        score=sum(by_text[text] for text in statements) / len(statements),
        statements=checked,
        controls_correct=sum(by_text[c.statement] == c.supported for c in controls),
        controls_total=len(controls),
    )


def parse_verdicts(reply: str, count: int) -> list[bool] | None:
    """All verdicts, or None if any is missing. Gaps are never filled with a default."""
    text = _THINKING.sub("", reply)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(text[start : end + 1])
    except ValueError:
        return None
    verdicts = [data.get(str(number)) for number in range(1, count + 1)]
    return verdicts if all(isinstance(verdict, bool) for verdict in verdicts) else None
