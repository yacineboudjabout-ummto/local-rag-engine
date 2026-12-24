from pathlib import Path

import pymupdf
import pytest

from app.core.errors import ExtractionError
from app.ingestion.cleaning import (
    find_running_lines,
    join_wrapped_lines,
    normalize_characters,
)
from app.ingestion.extractors import MarkdownExtractor, PdfExtractor
from app.ingestion.types import BlockKind
from tests.conftest import EXAMPLES, make_pdf

# ---------------------------------------------------------------- cleaning


def test_normalizes_ligatures_and_invisible_characters() -> None:
    assert normalize_characters("e\ufb03cient\u00a0co\u00adde\u200b\x07") == "efficient code"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("an exam-\nple of wrapping", "an example of wrapping"),
        ("the GPT-\n4 model", "the GPT-4 model"),
        ("by Jean-\nPaul", "by Jean-Paul"),
        ("a plain\nline break", "a plain line break"),
    ],
)
def test_joins_wrapped_lines(text: str, expected: str) -> None:
    assert join_wrapped_lines(text) == expected


def test_keeps_compounds_the_document_uses_elsewhere() -> None:
    assert join_wrapped_lines("a cross-\nencoder", {"cross-encoder"}) == "a cross-encoder"


def test_running_lines_ignore_changing_page_numbers() -> None:
    pages = [["Handbook", f"Page {n} of 4"] for n in range(1, 5)]
    pages[1].append("A line that appears once")
    assert find_running_lines(pages) == {"handbook", "page # of #"}


def test_running_lines_need_several_pages() -> None:
    assert find_running_lines([["Title"], ["Title"]]) == set()


# --------------------------------------------------------------------- PDF


def test_pdf_blocks_carry_page_numbers_and_headings(tmp_path: Path) -> None:
    path = make_pdf(
        tmp_path / "a.pdf",
        [
            [(100, "Main Title", 22), (150, "Body text on the first page, long enough.", 10)],
            [(100, "Second Part", 16), (150, "Body text on the second page, also long.", 10)],
        ],
    )
    document = PdfExtractor().extract(path)
    assert document.page_count == 2
    assert document.title == "Main Title"
    assert [(b.page_number, b.heading_path) for b in document.blocks] == [
        (1, ("Main Title",)),
        (2, ("Main Title", "Second Part")),
    ]


def test_pdf_drops_headers_and_footers_but_not_similar_body_text(tmp_path: Path) -> None:
    pages = [
        [
            (30, "ACME Manual", 8),
            (300, f"Body of page {n} with ordinary words in it.", 10),
            (820, f"Page {n}", 8),
        ]
        for n in range(1, 5)
    ]
    text = " ".join(
        b.text for b in PdfExtractor().extract(make_pdf(tmp_path / "a.pdf", pages)).blocks
    )
    assert "ACME Manual" not in text
    assert all(f"Body of page {n}" in text for n in range(1, 5))


def test_pdf_metadata(tmp_path: Path) -> None:
    document = pymupdf.open()
    document.new_page().insert_text((60, 100), "Some text")
    document.set_metadata({"title": "Real Title", "author": "A. Author"})
    document.save(tmp_path / "a.pdf")
    extracted = PdfExtractor().extract(tmp_path / "a.pdf")
    assert extracted.title == "Real Title"
    assert extracted.metadata["author"] == "A. Author"


def test_pdf_without_text_explains_the_problem(tmp_path: Path) -> None:
    with pytest.raises(ExtractionError, match="OCR"):
        PdfExtractor().extract(make_pdf(tmp_path / "a.pdf", [[]]))


def test_encrypted_pdf(tmp_path: Path) -> None:
    path = make_pdf(
        tmp_path / "a.pdf",
        [[(100, "secret", 10)]],
        encryption=pymupdf.PDF_ENCRYPT_AES_256,
        user_pw="x",
        owner_pw="y",
    )
    with pytest.raises(ExtractionError, match="password"):
        PdfExtractor().extract(path)


def test_damaged_pdf(tmp_path: Path) -> None:
    path = tmp_path / "a.pdf"
    path.write_bytes(b"%PDF-1.7\nnot really a pdf")
    with pytest.raises(ExtractionError):
        PdfExtractor().extract(path)


def test_pdf_page_limit(tmp_path: Path) -> None:
    path = make_pdf(tmp_path / "a.pdf", [[(100, "x", 10)]] * 3)
    with pytest.raises(ExtractionError, match="limit is 2"):
        PdfExtractor(max_pages=2).extract(path)


def test_example_pdf_is_clean() -> None:
    document = PdfExtractor().extract(EXAMPLES / "documents" / "disaster-recovery.pdf")
    text = "\n".join(b.text for b in document.blocks)
    assert document.page_count == 3
    assert {b.page_number for b in document.blocks} == {1, 2, 3}
    assert "Page 1 of" not in text and "Nimbus | " not in text


# ---------------------------------------------------------------- Markdown

MARKDOWN = """---
title: "My Document"
author: Someone
---
# Top

Intro with **bold**, `code` and a [link](https://example.com).

## Child

- first
- second
  1. nested

```python
def f():
    return 1
```

| a | b |
|---|---|
| 1 | 2 |

> quoted text

# Next
Closing.
"""


def test_markdown_structure(tmp_path: Path) -> None:
    path = tmp_path / "a.md"
    path.write_text(MARKDOWN)
    document = MarkdownExtractor().extract(path)
    assert document.title == "My Document"
    assert document.metadata["author"] == "Someone"
    assert document.page_count is None
    assert [(b.kind, b.text) for b in document.blocks] == [
        (BlockKind.PARAGRAPH, "Intro with bold, code and a link."),
        (BlockKind.LIST, "- first\n- second\n  1. nested"),
        (BlockKind.CODE, "def f():\n    return 1"),
        (BlockKind.TABLE, "a | b\n1 | 2"),
        (BlockKind.PARAGRAPH, "quoted text"),
        (BlockKind.PARAGRAPH, "Closing."),
    ]
    assert document.blocks[0].heading_path == ("Top",)
    assert document.blocks[1].heading_path == ("Top", "Child")
    assert document.blocks[-1].heading_path == ("Next",)


def test_markdown_rejects_other_encodings(tmp_path: Path) -> None:
    path = tmp_path / "a.md"
    path.write_bytes("Größe".encode("latin-1"))
    with pytest.raises(ExtractionError, match="UTF-8"):
        MarkdownExtractor().extract(path)


def test_markdown_without_text(tmp_path: Path) -> None:
    path = tmp_path / "a.md"
    path.write_text("\n\n# \n")
    with pytest.raises(ExtractionError):
        MarkdownExtractor().extract(path)
