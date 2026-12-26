"""Structure-aware chunking.

Rules, in order of importance:

1. A chunk never crosses a page, so its page citation is exact.
2. A chunk stays inside one heading section. Very small neighbouring sections under the same
   parent are combined so the index is not filled with one-line fragments.
3. Chunks are packed with whole sentences (or whole lines, for code, tables and lists) up to the
   target size. Consecutive chunks of a section share up to ``overlap`` tokens.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from itertools import groupby

from app.ingestion.positions import combine
from app.ingestion.types import Block, BlockKind
from app.models.documents import Positions

TokenCounter = Callable[[list[str]], list[int]]

# A full stop in any of the supported scripts with the quotes or brackets that close after it,
# then a space. Chinese and Japanese put no space after a sentence.
_SENTENCE_END = re.compile(
    r"[.!?…؟۔]+(?:\s?»|[\"'”’)\]]*)\s+(?=(?P<next>(?:«\s?|[\"'“‘(\[¿¡])?\w))|[。！？]+[」』”）]*\s*"
)
_ABBREVIATION = re.compile(
    r"\b(?:e\.g|i\.e|etc|vs|cf|al|fig|eq|sec|no|vol|pp?|dr|mr|mrs|ms|prof|inc|ltd|approx"
    r"|mme|mlle|art|chap|env|réf|p\.\s?ex|[^\W\d_])\.$",
    re.IGNORECASE,
)


@dataclass(slots=True)
class Chunk:
    index: int
    text: str
    token_count: int
    page_number: int | None
    section: str | None
    kinds: list[str]
    positions: Positions | None = None  # where the text is in the original


@dataclass(slots=True)
class _Unit:
    """The smallest piece the packer moves around: a sentence or a line."""

    text: str
    separator: str  # what precedes this unit when it follows another one
    block: Block
    start: int  # offset of the text in the block
    tokens: int = 0

    @property
    def end(self) -> int:
        return self.start + len(self.text)


@dataclass(slots=True)
class _Section:
    page_number: int | None
    path: tuple[str, ...]
    units: list[_Unit] = field(default_factory=list)

    @property
    def tokens(self) -> int:
        return sum(unit.tokens for unit in self.units)


def split_sentences(text: str) -> list[str]:
    return [text[start:end] for start, end in sentence_spans(text)]


def sentence_spans(text: str) -> list[tuple[int, int]]:
    """Start and end of every sentence, without the spaces between them.

    Languages without capital letters, such as Arabic, are split at every sentence mark. In the
    others a lowercase letter afterwards means that the sentence goes on."""
    spans: list[tuple[int, int]] = []

    def add(start: int, end: int) -> None:
        part = text[start:end]
        if part.strip():
            spans.append((start + len(part) - len(part.lstrip()), start + len(part.rstrip())))

    start = 0
    for match in _SENTENCE_END.finditer(text):
        following = match.group("next")
        if following and following[-1].islower():
            continue
        candidate = text[start : match.end()].strip()
        if _ABBREVIATION.search(candidate):
            continue
        add(start, match.end())
        start = match.end()
    add(start, len(text))
    return spans


def _line_spans(text: str) -> list[tuple[int, int]]:
    spans, start = [], 0
    for line in text.split("\n"):
        if line.strip():
            spans.append((start, start + len(line)))
        start += len(line) + 1
    return spans


class Chunker:
    def __init__(self, chunk_size: int, overlap: int, count_tokens: TokenCounter) -> None:
        if chunk_size < 1:
            raise ValueError("chunk_size must be positive")
        if not 0 <= overlap <= chunk_size // 2:
            raise ValueError("overlap must be between 0 and half of chunk_size")
        self._size = chunk_size
        self._overlap = overlap
        self._small = max(1, chunk_size // 5)
        self._count = count_tokens

    def split(self, blocks: Iterable[Block]) -> list[Chunk]:
        sections = [
            _Section(page, path, [u for block in group for u in self._units(block)])
            for (page, path), group in groupby(blocks, lambda b: (b.page_number, b.heading_path))
        ]
        self._measure(sections)
        chunks: list[Chunk] = []
        for section in self._merge_small(sections):
            for units in self._pack(section.units):
                text = _join(units)
                chunks.append(
                    Chunk(
                        index=len(chunks),
                        text=text,
                        token_count=sum(unit.tokens for unit in units),
                        page_number=section.page_number,
                        section=" > ".join(section.path) or None,
                        kinds=sorted({unit.block.kind.value for unit in units}),
                        positions=combine((u.block.source, u.start, u.end) for u in units),
                    )
                )
        return chunks

    @staticmethod
    def _units(block: Block) -> list[_Unit]:
        if block.kind is BlockKind.PARAGRAPH:
            spans, inner = sentence_spans(block.text), " "
        else:
            spans, inner = _line_spans(block.text), "\n"
        return [
            _Unit(block.text[start:end], "\n\n" if position == 0 else inner, block, start)
            for position, (start, end) in enumerate(spans)
        ]

    def _measure(self, sections: list[_Section]) -> None:
        """Count tokens in one batch, then break up any unit larger than a whole chunk."""
        units = [unit for section in sections for unit in section.units]
        for unit, tokens in zip(units, self._count([u.text for u in units]), strict=True):
            unit.tokens = tokens
        for section in sections:
            if any(unit.tokens > self._size for unit in section.units):
                section.units = [part for unit in section.units for part in self._break(unit)]

    def _break(self, unit: _Unit) -> list[_Unit]:
        if unit.tokens <= self._size:
            return [unit]
        words = unit.text.split(" ")
        if len(words) == 1:  # one enormous token, e.g. a base64 string
            middle = len(unit.text) // 2
            if middle == 0:
                return [unit]
            halves, glue = [unit.text[:middle], unit.text[middle:]], ""
        else:
            middle = len(words) // 2
            halves, glue = [" ".join(words[:middle]), " ".join(words[middle:])], " "
        counts = self._count(halves)
        left = _Unit(halves[0], unit.separator, unit.block, unit.start, counts[0])
        right = _Unit(halves[1], glue, unit.block, left.end + len(glue), counts[1])
        return [*self._break(left), *self._break(right)]

    def _merge_small(self, sections: list[_Section]) -> list[_Section]:
        merged: list[_Section] = []
        for section in sections:
            if not section.units:
                continue
            previous = merged[-1] if merged else None
            if (
                previous is not None
                and previous.page_number == section.page_number
                and self._related(previous.path, section.path)
                and min(previous.tokens, section.tokens) < self._small
                and previous.tokens + section.tokens <= self._size
            ):
                # Keep the absorbed section's own heading visible inside the text.
                if section.path and section.path != previous.path:
                    heading = section.path[-1]
                    block = section.units[0].block.heading or Block(heading)
                    previous.units.append(
                        _Unit(heading, "\n\n", block, 0, self._count([heading])[0])
                    )
                previous.units.extend(section.units)
            else:
                merged.append(section)
        return merged

    @staticmethod
    def _related(first: tuple[str, ...], second: tuple[str, ...]) -> bool:
        """Same section, siblings, or a parent directly followed by its child."""
        return first == second or second[:-1] in (first, first[:-1])

    def _pack(self, units: list[_Unit]) -> list[list[_Unit]]:
        chunks: list[list[_Unit]] = []
        current: list[_Unit] = []
        tokens = 0
        fresh = 0  # tokens in `current` that are not overlap from the previous chunk
        for unit in units:
            if current and tokens + unit.tokens > self._size and fresh:
                chunks.append(current)
                current = self._tail(current, self._size - unit.tokens)
                tokens = sum(u.tokens for u in current)
                fresh = 0
            current.append(unit)
            tokens += unit.tokens
            fresh += unit.tokens
        if fresh:
            if chunks and fresh < self._small:
                chunks[-1].extend(_last_tokens(current, fresh))
            else:
                chunks.append(current)
        return chunks

    def _tail(self, units: list[_Unit], room: int) -> list[_Unit]:
        budget = min(self._overlap, room)
        tail: list[_Unit] = []
        for unit in reversed(units[1:]):  # never repeat a whole chunk
            if unit.tokens > budget:
                break
            tail.insert(0, unit)
            budget -= unit.tokens
        return tail


def _last_tokens(units: list[_Unit], tokens: int) -> list[_Unit]:
    """The trailing units that together hold ``tokens`` tokens."""
    result: list[_Unit] = []
    for unit in reversed(units):
        if tokens <= 0:
            break
        result.insert(0, unit)
        tokens -= unit.tokens
    return result


def _join(units: list[_Unit]) -> str:
    first, *rest = units
    return first.text + "".join(unit.separator + unit.text for unit in rest)
