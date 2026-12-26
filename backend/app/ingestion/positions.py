"""Finds the way back from cleaned text to the place it was read from.

Cleaning joins lines, drops hyphens and replaces ligatures, so an offset in the cleaned text means
nothing in the original. Extraction therefore attaches a source to every block that translates a
range of the cleaned text into rectangles on a page or into lines of the file.

If a text cannot be traced exactly there is no position. A missing mark is honest, a wrong one
would send the reader to the wrong sentence.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Protocol

from app.ingestion.cleaning import normalize_characters
from app.models.documents import PdfPositions, Positions, TextPositions, TextRange

Box = tuple[float, float, float, float]


class Source(Protocol):
    """Where the text of one block comes from."""


@dataclass(slots=True)
class PdfSource:
    page: int
    lines: list[list[tuple[int, Box]]]  # per printed line: offset in the block and box

    def rects(self, start: int, end: int) -> list[Box]:
        """One rectangle per line. Boxes are shares of the page as it is displayed."""
        found = []
        for line in self.lines:
            boxes = [box for offset, box in line if start <= offset < end]
            if boxes:
                found.append(
                    (
                        round(min(b[0] for b in boxes), 5),
                        round(min(b[1] for b in boxes), 5),
                        round(max(b[2] for b in boxes), 5),
                        round(max(b[3] for b in boxes), 5),
                    )
                )
        return found


@dataclass(slots=True, frozen=True)
class Anchor:
    """A stretch of the block's text that is one element of the file, such as a list item."""

    start: int
    end: int
    lines: tuple[int, int]  # 1-based, inclusive
    prefix: int = 0  # characters the extractor added in front, such as "- "
    whole: bool = False  # the element's text differs, so only all of it can be marked


@dataclass(slots=True)
class TextSource:
    anchors: list[Anchor]

    def ranges(self, start: int, end: int) -> list[TextRange]:
        found = []
        for anchor in self.anchors:
            if anchor.end <= start or anchor.start >= end:
                continue
            origin = anchor.start + anchor.prefix
            found.append(
                TextRange(
                    lines=anchor.lines,
                    start=0 if anchor.whole else max(0, start - origin),
                    end=None if anchor.whole else min(end, anchor.end) - origin,
                )
            )
        return found


def trace_lines(
    lines: Iterable[Sequence[tuple[str, Box]]], text: str, page: int
) -> PdfSource | None:
    """Match the printed characters with the cleaned ``text``. Cleaning changes spaces and removes
    hyphens at line ends and nothing else, so everything else has to agree."""
    position = 0
    traced: list[list[tuple[int, Box]]] = []
    for line in lines:
        places: list[tuple[int, Box]] = []
        for printed, box in line:
            for char in normalize_characters(printed):
                if char.isspace():
                    continue
                while position < len(text) and text[position].isspace():
                    position += 1
                if position < len(text) and text[position] == char:
                    places.append((position, box))
                    position += 1
                elif char != "-":
                    return None
        traced.append(places)
    return PdfSource(page, traced) if not text[position:].strip() else None


def combine(parts: Iterable[tuple[Source | None, int, int]]) -> Positions | None:
    """Positions of a chunk from its pieces, given as source, start and end."""
    merged: list[tuple[Source, int, int]] = []
    for source, start, end in parts:
        if source is None:
            return None
        if merged and merged[-1][0] is source and start >= merged[-1][1]:
            merged[-1] = (source, merged[-1][1], max(end, merged[-1][2]))
        else:
            merged.append((source, start, end))
    rects = [r for s, a, b in merged if isinstance(s, PdfSource) for r in s.rects(a, b)]
    ranges = [r for s, a, b in merged if isinstance(s, TextSource) for r in s.ranges(a, b)]
    pages = {source.page for source, _, _ in merged if isinstance(source, PdfSource)}
    if rects and not ranges and len(pages) == 1:
        return PdfPositions(page=pages.pop(), rects=rects)
    return TextPositions(ranges=ranges) if ranges and not rects else None
