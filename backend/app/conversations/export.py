"""A conversation as Markdown, with the sources in full so that it can be read on its own."""

from __future__ import annotations

import re

from app.models.chat import SourceOut
from app.models.conversations import ConversationOut, ExchangeOut

_LABEL = re.compile(r"\[Source (\d+)(?:, Page \d+)?\]")


def to_markdown(conversation: ConversationOut) -> str:
    parts = [f"# {conversation.title}", f"{conversation.created_at:%Y-%m-%d}"]
    for exchange in conversation.exchanges:
        parts.append(f"## {exchange.question}")
        parts.extend(_answer(exchange))
    return "\n\n".join(parts) + "\n"


def _answer(exchange: ExchangeOut) -> list[str]:
    parts = []
    if exchange.answer:
        parts.append(_LABEL.sub(r"[\1]", exchange.answer))
    if exchange.status == "stopped":
        parts.append("*This answer was stopped before it was complete.*")
    if exchange.error:
        parts.append(f"*No complete answer: {exchange.error.message}*")
    cited = [s for s in exchange.sources if s.number in exchange.cited_sources]
    if cited:
        parts.append("Sources")
        parts.extend(_source(source) for source in cited)
    return parts


def _source(source: SourceOut) -> str:
    hit = source.hit
    place = [hit.filename]
    if hit.page_number is not None:
        place.append(f"page {hit.page_number}")
    if hit.section:
        place.append(hit.section)
    quote = "\n".join(f"   > {line}".rstrip() for line in hit.text.split("\n"))
    return f"{source.number}. {', '.join(place)}\n\n{quote}"
