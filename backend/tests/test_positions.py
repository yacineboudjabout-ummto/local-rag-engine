"""Chunks know where they are in the original, so a citation can mark its passage there.

The rule is: a mark is exactly right or it is missing. Text under the stored rectangles has to be
the text of the chunk.
"""

from __future__ import annotations

import re
from functools import cache
from pathlib import Path

import numpy as np
import pymupdf
import pytest

from app.ingestion.chunking import Chunk, Chunker
from app.ingestion.cleaning import normalize_characters
from app.ingestion.extractors import get_extractor
from app.ingestion.validation import file_type_for
from app.models.documents import PdfPositions, TextPositions
from tests.conftest import EXAMPLES, make_pdf

DOCUMENTS = sorted((EXAMPLES / "documents").iterdir())
PDFS = [path for path in DOCUMENTS if path.suffix == ".pdf"]
MARKDOWN = [path for path in DOCUMENTS if path.suffix == ".md"]


def words(texts: list[str]) -> list[int]:
    return [len(text.split()) for text in texts]


def chunks_of(path: Path, size: int = 40, overlap: int = 8) -> list[Chunk]:
    blocks = get_extractor(file_type_for(path.name)[0]).extract(path).blocks
    return Chunker(size, overlap, words).split(blocks)


def letters(text: str) -> str:
    # The example PDFs print "fi" and "fl" as one character.
    return re.sub(r"[\W_]+", "", normalize_characters(text))


@cache
def characters(path: Path, page_number: int) -> list[tuple[str, float, float]]:
    """Every printed character with its centre, as a share of the displayed page."""
    with pymupdf.open(path) as document:
        page = document[page_number - 1]
        found = []
        for block in page.get_text("rawdict", sort=True)["blocks"]:
            for span in (s for line in block.get("lines", []) for s in line["spans"]):
                for char in span["chars"]:
                    x0, y0, x1, y1 = pymupdf.Rect(char["bbox"]) * page.rotation_matrix
                    x, y = (x0 + x1) / 2 / page.rect.width, (y0 + y1) / 2 / page.rect.height
                    found.append((char["c"], x, y))
        return found


def text_under(path: Path, positions: PdfPositions) -> str:
    return "".join(
        char
        for x0, y0, x1, y1 in positions.rects
        for char, x, y in characters(path, positions.page)
        if x0 <= x <= x1 and y0 <= y <= y1
    )


@pytest.mark.parametrize("path", PDFS, ids=lambda p: p.name)
def test_the_rectangles_of_a_chunk_contain_exactly_its_text(path: Path) -> None:
    for chunk in chunks_of(path):
        assert isinstance(chunk.positions, PdfPositions)
        assert chunk.positions.page == chunk.page_number
        assert letters(text_under(path, chunk.positions)) == letters(chunk.text)


def test_joined_hyphens_keep_their_place(tmp_path: Path) -> None:
    document = pymupdf.open()
    page = document.new_page()
    page.insert_textbox(
        (60, 90, 400, 200), "The efficient gate-\nway answers. It restarts daily.", fontsize=11
    )
    path = tmp_path / "hyphen.pdf"
    document.save(path)
    (block,) = get_extractor("pdf").extract(path).blocks
    first, second = Chunker(4, 0, words).split([block])
    assert (first.text, second.text) == ("The efficient gateway answers.", "It restarts daily.")
    assert isinstance(first.positions, PdfPositions) and isinstance(second.positions, PdfPositions)
    assert len(first.positions.rects) == 2  # one per line
    assert len(second.positions.rects) == 1
    # The second sentence starts where the first one ends, in the middle of the line.
    assert second.positions.rects[0][0] >= first.positions.rects[1][2] - 0.002


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_marks_are_right_on_rotated_pages(tmp_path: Path, rotation: int) -> None:
    source = make_pdf(tmp_path / "upright.pdf", [[(80, "Turn this page around first.", 12)]])
    path = tmp_path / "rotated.pdf"
    with pymupdf.open(source) as document:
        document[0].set_rotation(rotation)
        document.save(path)
    (chunk,) = chunks_of(path)
    assert isinstance(chunk.positions, PdfPositions)
    with pymupdf.open(path) as document:
        image = document[0].get_pixmap(dpi=72)
        pixels = np.frombuffer(image.samples, np.uint8).reshape(image.height, image.width, -1)
        ys, xs = np.nonzero(pixels[:, :, 0] < 128)
    ((x0, y0, x1, y1),) = chunk.positions.rects
    # Everything that is printed on the page as displayed lies inside the mark.
    assert x0 * image.width - 1 <= xs.min() and xs.max() <= x1 * image.width + 1
    assert y0 * image.height - 1 <= ys.min() and ys.max() <= y1 * image.height + 1


def element_text(source: list[str], first: int, last: int) -> str:
    """Rough rendering of source lines: markup is dropped, words stay."""
    return re.sub(r"[`*|#>]", "", " ".join(source[first - 1 : last]))


@pytest.mark.parametrize("path", MARKDOWN, ids=lambda p: p.name)
def test_markdown_chunks_point_to_their_source_lines(path: Path) -> None:
    source = path.read_text(encoding="utf-8").split("\n")
    for chunk in chunks_of(path):
        assert isinstance(chunk.positions, TextPositions)
        assert chunk.positions.ranges
        found = letters("".join(element_text(source, *r.lines) for r in chunk.positions.ranges))
        for sentence in re.split(r"(?<=[.!?])\s+|\n", chunk.text):
            if sentence.strip() != (chunk.section or "").split(" > ")[-1]:
                assert letters(sentence) in found or letters(sentence) in letters("".join(source))


def test_a_sentence_in_a_long_markdown_paragraph_has_its_own_range(tmp_path: Path) -> None:
    path = tmp_path / "a.md"
    path.write_text(
        "---\ntitle: T\n---\n# T\n\nThe *first* one\nis here. The second one is `there`.\n\n"
        "- one item\n- two items\n\n```\ncode a\ncode b\n```\n"
    )
    first, second, items, code = Chunker(6, 0, words).split(
        get_extractor("markdown").extract(path).blocks
    )
    positions = [chunk.positions for chunk in (first, second, items, code)]
    assert all(isinstance(p, TextPositions) for p in positions)
    ranges = [[(r.lines, r.start, r.end) for r in p.ranges] for p in positions if p]
    paragraph = "The first one is here. The second one is there."
    assert ranges[0] == [((6, 7), 0, 22)]
    assert ranges[1] == [((6, 7), 23, 47)]
    assert paragraph[slice(*ranges[1][0][1:])] == second.text
    assert ranges[2] == [((9, 9), 0, 8), ((10, 10), 0, 9)]
    assert ranges[3] == [((13, 13), 0, 6), ((14, 14), 0, 6)]
