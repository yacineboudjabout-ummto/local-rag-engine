"""Pages with columns are read column by column, and ruled tables row by row."""

from pathlib import Path

import pymupdf
import pytest

from app.ingestion.extractors import PdfExtractor
from app.ingestion.positions import PdfSource
from app.ingestion.types import Block, BlockKind

LEFT, RIGHT, WIDE = (50, 290), (310, 550), (50, 550)
SENTENCE = "{} is a paragraph that is long enough to fill several lines of a narrow column of text."


def make(path: Path, *pages: list[tuple[tuple[int, int], int, str]], size: float = 10) -> Path:
    """Each page is a list of ((left, right), top, text)."""
    document = pymupdf.open()
    for boxes in pages:
        page = document.new_page()
        for (x0, x1), y, text in boxes:
            page.insert_textbox((x0, y, x1, y + 90), text, fontsize=size)
    document.save(path)
    return path


def words(path: Path) -> list[str]:
    return [block.text.split()[0] for block in PdfExtractor().extract(path).blocks]


def test_columns_are_read_one_after_the_other(tmp_path: Path) -> None:
    boxes = [
        (side, 100 + 60 * row, SENTENCE.format(f"{name}{row}"))
        for row in range(3)
        for side, name in ((LEFT, "left"), (RIGHT, "right"))
    ]
    order = words(make(tmp_path / "a.pdf", boxes))
    assert order == ["left0", "left1", "left2", "right0", "right1", "right2"]


def test_a_title_and_a_closing_line_across_both_columns(tmp_path: Path) -> None:
    boxes = [
        (WIDE, 100, SENTENCE.format("opening") + " It goes across the whole page and not further."),
        (LEFT, 200, SENTENCE.format("left0")),
        (RIGHT, 200, SENTENCE.format("right0")),
        (LEFT, 260, SENTENCE.format("left1")),
        (RIGHT, 260, SENTENCE.format("right1")),
        (WIDE, 400, SENTENCE.format("closing") + " It goes across the whole page and not further."),
    ]
    order = words(make(tmp_path / "a.pdf", boxes))
    assert order == ["opening", "left0", "left1", "right0", "right1", "closing"]


def test_three_columns(tmp_path: Path) -> None:
    sides = {"a": (40, 200), "b": (220, 380), "c": (400, 560)}
    boxes = [
        (side, 100 + 80 * row, SENTENCE.format(f"{name}{row}"))
        for row in range(2)
        for name, side in sides.items()
    ]
    assert words(make(tmp_path / "a.pdf", boxes, size=8)) == ["a0", "a1", "b0", "b1", "c0", "c1"]


def test_short_labels_beside_values_stay_together(tmp_path: Path) -> None:
    boxes = [
        (side, 100 + 30 * row, f"{name}{row}")
        for row in range(5)
        for side, name in ((LEFT, "label"), (RIGHT, "value"))
    ]
    found = PdfExtractor().extract(make(tmp_path / "a.pdf", boxes)).blocks
    assert " ".join(block.text for block in found).startswith("label0 value0 label1 value1")


# ------------------------------------------------------------------ tables

ROWS = [["Zone", "Limit", "Note"], ["North", "12 bar", ""], ["South", "9 bar", "since 2024"]]


def ruled(path: Path, rows: list[list[str]], *, gap: float = 0, lines: bool = True) -> Path:
    """A table with lines around every cell. HTML converters leave a small gap between cells."""
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((50, 80), "Before the table.", fontsize=10)
    for r, row in enumerate(rows):
        for c, text in enumerate(row):
            box = pymupdf.Rect(50 + 120 * c, 100 + 24 * r, 170 + 120 * c - gap, 124 + 24 * r - gap)
            if lines:
                page.draw_rect(box, width=0.5)
            page.insert_text((box.x0 + 4, box.y0 + 15), text, fontsize=10)
    page.insert_text((50, 220), "After the table.", fontsize=10)
    document.save(path)
    return path


def table_of(path: Path) -> Block:
    before, table, after = PdfExtractor().extract(path).blocks
    assert (before.text, after.text) == ("Before the table.", "After the table.")
    return table


@pytest.mark.parametrize("gap", [0, 2])
def test_a_ruled_table_keeps_its_rows_and_columns(tmp_path: Path, gap: float) -> None:
    table = table_of(ruled(tmp_path / "a.pdf", ROWS, gap=gap))
    assert table.kind is BlockKind.TABLE
    assert table.text == "Zone | Limit | Note\nNorth | 12 bar | \nSouth | 9 bar | since 2024"


def test_a_cell_can_be_marked_on_the_page(tmp_path: Path) -> None:
    table = table_of(ruled(tmp_path / "a.pdf", ROWS))
    assert isinstance(table.source, PdfSource)
    start = table.text.index("9 bar")
    [(x0, y0, x1, y1)] = table.source.rects(start, start + len("9 bar"))
    assert 170 / 595 < x0 < x1 < 290 / 595
    assert 148 / 842 < y0 < y1 < 172 / 842


def test_a_frame_around_text_is_not_a_table(tmp_path: Path) -> None:
    document = pymupdf.open()
    page = document.new_page()
    page.draw_rect((40, 90, 560, 160))
    page.insert_textbox((50, 100, 550, 150), SENTENCE.format("framed"), fontsize=10)
    document.save(tmp_path / "a.pdf")
    [block] = PdfExtractor().extract(tmp_path / "a.pdf").blocks
    assert block.kind is BlockKind.PARAGRAPH


def test_a_drawing_with_labels_is_not_a_table(tmp_path: Path) -> None:
    """Boxes of a diagram that touch nothing and share no lines."""
    document = pymupdf.open()
    page = document.new_page()
    for x, y, text in ((50, 100, "Client"), (250, 160, "Gateway"), (420, 260, "Store")):
        page.draw_rect((x, y, x + 100, y + 30))
        page.insert_text((x + 10, y + 20), text, fontsize=10)
    page.draw_line((150, 115), (250, 175))
    document.save(tmp_path / "a.pdf")
    blocks = PdfExtractor().extract(tmp_path / "a.pdf").blocks
    assert {block.kind for block in blocks} == {BlockKind.PARAGRAPH}


def test_lines_that_run_through_words_are_not_a_table(tmp_path: Path) -> None:
    document = pymupdf.open()
    page = document.new_page()
    for y in (100, 130, 160):
        page.draw_line((50, y), (300, y))
    for x in (50, 78, 300):
        page.draw_line((x, 100), (x, 160))
    page.insert_text((60, 120), "Background pattern", fontsize=12)
    page.insert_text((60, 150), "behind a slide", fontsize=12)
    document.save(tmp_path / "a.pdf")
    blocks = PdfExtractor().extract(tmp_path / "a.pdf").blocks
    assert " ".join(b.text for b in blocks) == "Background pattern behind a slide"
