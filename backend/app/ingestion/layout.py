"""How the pieces of a PDF page belong together: the order of columns and the cells of tables.

A PDF stores where characters are and not what they form. Both rules here are geometric and
cautious: a page on which no clear column or no closed grid of lines is found is read as before,
from top to bottom.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field
from itertools import pairwise
from statistics import median
from typing import Any, Protocol, TypeVar

Box = tuple[float, float, float, float]


class Placed(Protocol):
    @property
    def box(self) -> Box: ...
    @property
    def text(self) -> str: ...


T = TypeVar("T", bound=Placed)

# ----------------------------------------------------------------- columns

_MIN_GUTTER = 6.0  # points between two columns
_MIN_LINES = 3  # of text on both sides
_MIN_LINE_CHARS = 18  # shorter lines are labels, values or cells rather than prose
_MAX_BLOCKS = 400  # a page with more pieces is a drawing or a form


def reading_order(blocks: Sequence[T]) -> list[T]:
    """Blocks sorted from top to bottom, with columns one after the other.

    The page is cut into strips that no block crosses. Neighbouring strips are joined as long as one
    gutter runs through all of them, so a paragraph that ends at the same height on both sides does
    not end the column."""
    long_lines = sum(length >= _MIN_LINE_CHARS for block in blocks for length in _lengths(block))
    if len(blocks) > _MAX_BLOCKS or long_lines < 2 * _MIN_LINES:
        return list(blocks)
    ordered: list[T] = []
    strips = _strips(blocks)
    while strips:
        best: tuple[list[T], list[T]] | None = None
        taken = 1
        group: list[T] = []
        for count, strip in enumerate(strips, 1):
            group = [*group, *strip]
            sides = _gutter(group)
            if sides is not None:
                best, taken = sides, count
            elif best is not None:
                break
        if best is None:
            ordered += strips.pop(0)
            continue
        first, second = best
        if _right_to_left([*first, *second]):
            first, second = second, first
        ordered += [*reading_order(first), *reading_order(second)]
        strips = strips[taken:]
    return ordered


def _strips(blocks: Sequence[T]) -> list[list[T]]:
    strips: list[list[T]] = []
    bottom = float("-inf")
    for block in sorted(blocks, key=lambda b: b.box[1]):
        if strips and block.box[1] < bottom - 1:
            strips[-1].append(block)
        else:
            strips.append([block])
        bottom = max(bottom, block.box[3])
    # Inside a strip the order of the PDF reader is kept, which goes from left to right.
    position = {id(block): i for i, block in enumerate(blocks)}
    return [sorted(strip, key=lambda b: position[id(b)]) for strip in strips]


def _gutter(blocks: Sequence[T]) -> tuple[list[T], list[T]] | None:
    """The blocks left and right of an empty vertical band, if both sides are prose."""
    if max(b.box[2] - b.box[0] for b in blocks) > 0.8 * (
        max(b.box[2] for b in blocks) - min(b.box[0] for b in blocks)
    ):
        return None  # one block crosses every possible gutter
    edge = float("-inf")
    for block in sorted(blocks, key=lambda b: b.box[0]):
        if edge > float("-inf") and block.box[0] - edge >= _MIN_GUTTER:
            left = [b for b in blocks if b.box[2] <= edge]
            right = [b for b in blocks if b.box[2] > edge]
            if _side_by_side(left, right) and _is_prose(left) and _is_prose(right):
                return left, right
        edge = max(edge, block.box[2])
    return None


def _is_prose(blocks: Sequence[Placed]) -> bool:
    lengths = [length for block in blocks for length in _lengths(block)]
    return len(lengths) >= _MIN_LINES and median(lengths) >= _MIN_LINE_CHARS


def _lengths(block: Placed) -> list[int]:
    return [len(line) for line in block.text.split("\n") if line.strip()]


def _side_by_side(left: Sequence[Placed], right: Sequence[Placed]) -> bool:
    top = max(min(b.box[1] for b in side) for side in (left, right))
    bottom = min(max(b.box[3] for b in side) for side in (left, right))
    heights = [max(b.box[3] for b in s) - min(b.box[1] for b in s) for s in (left, right)]
    return bottom - top >= 0.5 * min(heights)


def _right_to_left(blocks: Sequence[Placed]) -> bool:
    letters = [unicodedata.bidirectional(c) for b in blocks for c in b.text if c.isalpha()]
    return sum(kind in ("R", "AL") for kind in letters) * 2 > len(letters)


# ------------------------------------------------------------------ tables

_THIN = 2.5  # a filled box up to this width is a line
_NEAR = 3.5  # lines this close are the same edge, or touch
_MIN_LENGTH = 6.0


@dataclass(slots=True)
class Grid:
    """The edges of the rows and columns of one table."""

    rows: list[float]
    columns: list[float]

    @property
    def box(self) -> Box:
        return self.columns[0], self.rows[0], self.columns[-1], self.rows[-1]

    def cell(self, x: float, y: float) -> tuple[int, int] | None:
        row = next((i for i, (a, b) in enumerate(pairwise(self.rows)) if a <= y < b), None)
        column = next((i for i, (a, b) in enumerate(pairwise(self.columns)) if a <= x < b), None)
        return None if row is None or column is None else (row, column)


@dataclass(slots=True)
class _Lines:
    boxes: list[Box] = field(default_factory=list)

    def add(self, x0: float, y0: float, x1: float, y1: float) -> None:
        x0, x1 = sorted((x0, x1))
        y0, y1 = sorted((y0, y1))
        width, height = x1 - x0, y1 - y0
        if min(width, height) <= _THIN:
            if max(width, height) >= _MIN_LENGTH:
                self.boxes.append((x0, y0, x1, y1))
            return
        for line in ((x0, y0, x1, y0), (x0, y1, x1, y1), (x0, y0, x0, y1), (x1, y0, x1, y1)):
            self.add(*line)


_MAX_LINES = 4000  # beyond this a page is a drawing, and comparing all lines takes too long


def find_grids(drawings: Sequence[dict[str, Any]]) -> list[Grid]:
    """Closed grids of horizontal and vertical lines with at least two rows and two columns."""
    lines = _Lines()
    for drawing in drawings:
        for item in drawing["items"]:
            if item[0] == "l":
                (x0, y0), (x1, y1) = item[1], item[2]
                if min(abs(x1 - x0), abs(y1 - y0)) <= _THIN:
                    lines.add(x0, y0, x1, y1)
            elif item[0] == "re":
                lines.add(*item[1])
        if len(lines.boxes) > _MAX_LINES:
            return []
    grids = []
    for group in _touching(lines.boxes):
        across = [box for box in group if box[2] - box[0] >= box[3] - box[1]]
        down = [box for box in group if box[2] - box[0] < box[3] - box[1]]
        rows = _edges([(box[1] + box[3]) / 2 for box in across])
        columns = _edges([(box[0] + box[2]) / 2 for box in down])
        if len(rows) >= 3 and len(columns) >= 3:
            grids.append(Grid(rows, columns))
    return grids


def _touching(boxes: Sequence[Box]) -> list[list[Box]]:
    """Groups of lines that hang together."""
    parent = list(range(len(boxes)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    order = sorted(range(len(boxes)), key=lambda i: boxes[i][0])
    active: list[int] = []
    for i in order:
        x0, y0, _, y1 = boxes[i]
        active = [j for j in active if boxes[j][2] >= x0 - _NEAR]
        for j in active:
            if boxes[j][1] <= y1 + _NEAR and boxes[j][3] >= y0 - _NEAR:
                parent[root(j)] = root(i)
        active.append(i)
    groups: dict[int, list[Box]] = {}
    for i, box in enumerate(boxes):
        groups.setdefault(root(i), []).append(box)
    return list(groups.values())


def _edges(values: Sequence[float]) -> list[float]:
    """One value for all lines of the same edge."""
    groups: list[list[float]] = []
    for value in sorted(values):
        if groups and value - groups[-1][-1] <= _NEAR:
            groups[-1].append(value)
        else:
            groups.append([value])
    return [sum(group) / len(group) for group in groups]
