"""Extraction of text with its structure from PDF files, Markdown and what converts to it."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import pymupdf
from markdown_it import MarkdownIt
from markdown_it.tree import SyntaxTreeNode

from app.core.errors import ExtractionError, UnsupportedFileError
from app.ingestion.cleaning import (
    clean_preformatted,
    collapse_spaces,
    collect_hyphenated_words,
    find_running_lines,
    join_wrapped_lines,
    mask_digits,
    normalize_characters,
)
from app.ingestion.convert import CONVERTERS, to_markdown
from app.ingestion.layout import Grid, find_grids, reading_order
from app.ingestion.positions import Anchor, Box, PdfSource, TextSource, trace_lines
from app.ingestion.types import Block, BlockKind, ExtractedDocument


class Extractor(Protocol):
    def extract(self, path: Path) -> ExtractedDocument: ...


# --------------------------------------------------------------------------- PDF


@dataclass(slots=True)
class _PdfBlock:
    text: str
    page_number: int
    font_size: float
    bold: bool
    in_margin: bool
    lines: list[list[tuple[str, Box]]]  # printed characters with their boxes
    box: Box = (0, 0, 0, 0)  # on the page, in points
    table: PdfSource | None = None  # set if the text is a finished table


class PdfExtractor:
    """Reads text page by page. Every block carries its 1-based page number."""

    _MARGIN = 0.08  # top and bottom share of the page searched for running headers
    _HEADING_RATIO = 1.12  # headings are at least this much larger than body text
    _MAX_HEADING_CHARS = 140

    def __init__(self, max_pages: int = 2000) -> None:
        self._max_pages = max_pages

    def extract(self, path: Path) -> ExtractedDocument:
        try:
            document = pymupdf.open(path, filetype="pdf")
        except Exception as error:  # PyMuPDF raises several unrelated types
            raise ExtractionError("The PDF is damaged and could not be opened.") from error
        with document:
            if document.needs_pass:
                raise ExtractionError("The PDF is password-protected. Remove the password first.")
            if document.page_count > self._max_pages:
                raise ExtractionError(
                    f"The PDF has {document.page_count} pages; the limit is {self._max_pages}."
                )
            info: dict[str, Any] = document.metadata or {}
            page_count = document.page_count
            raw = [
                block for index in range(page_count) for block in self._read_page(document, index)
            ]

        blocks = self._structure(self._drop_running_lines(raw, page_count))
        if not blocks:
            raise ExtractionError(
                "No selectable text was found. The PDF is probably scanned images; run OCR on it "
                "first (for example with ocrmypdf)."
            )
        metadata = {
            key: collapse_spaces(normalize_characters(str(info[key])))
            for key in ("author", "subject", "keywords", "creator", "producer", "creationDate")
            if info.get(key)
        }
        title = collapse_spaces(normalize_characters(info.get("title") or "")) or None
        if title is None:
            title = next((b.heading_path[0] for b in blocks if b.heading_path), None)
        return ExtractedDocument(blocks, title, page_count, metadata)

    def _read_page(self, document: Any, index: int) -> Iterator[_PdfBlock]:
        page = document.load_page(index)
        height = page.rect.height or 1.0
        width = page.rect.width or 1.0
        # Text coordinates belong to the page before it is rotated, the reader sees it after.
        rotation = page.rotation_matrix if page.rotation else None

        def place(bbox: Box) -> Box:
            x0, y0, x1, y1 = pymupdf.Rect(bbox) * rotation if rotation else bbox
            return x0 / width, y0 / height, x1 / width, y1 / height

        content = page.get_text("rawdict", sort=True, flags=pymupdf.TEXTFLAGS_TEXT)
        found = [
            table
            for grid in find_grids(page.get_cdrawings())
            if (table := _take_table(content["blocks"], grid, index + 1, place))
        ]
        for block in content["blocks"]:
            for span in (span for line in block.get("lines", []) for span in line["spans"]):
                span["text"] = "".join(char["c"] for char in span["chars"])
        for block in content["blocks"]:
            lines = block.get("lines")
            if not lines:
                continue
            text = normalize_characters(
                "\n".join("".join(span["text"] for span in line["spans"]) for line in lines)
            ).strip()
            if not text:
                continue
            spans = [s for line in lines for s in line["spans"] if s["text"].strip()]
            sizes = Counter[float]()
            bold_chars = 0
            for span in spans:
                sizes[round(span["size"], 1)] += len(span["text"])
                bold_chars += len(span["text"]) if span["flags"] & pymupdf.TEXT_FONT_BOLD else 0
            x0, top, x1, bottom = block["bbox"]
            found.append(
                _PdfBlock(
                    text=text,
                    page_number=index + 1,
                    font_size=sizes.most_common(1)[0][0] if sizes else 0.0,
                    bold=bold_chars * 2 > sizes.total(),
                    lines=[
                        [
                            (char["c"], place(char["bbox"]))
                            for s in line["spans"]
                            for char in s["chars"]
                        ]
                        for line in lines
                    ],
                    in_margin=bottom < height * self._MARGIN or top > height * (1 - self._MARGIN),
                    box=(x0, top, x1, bottom),
                )
            )
        if any(block.table for block in found):
            found.sort(key=lambda block: (block.box[3], block.box[0]))
        yield from reading_order(found)

    @staticmethod
    def _drop_running_lines(blocks: list[_PdfBlock], page_count: int) -> list[_PdfBlock]:
        edges: list[list[str]] = [[] for _ in range(page_count)]
        for block in blocks:
            if block.in_margin:
                edges[block.page_number - 1].append(block.text)
        running = find_running_lines(edges)
        return [b for b in blocks if not (b.in_margin and mask_digits(b.text) in running)]

    def _structure(self, raw: list[_PdfBlock]) -> list[Block]:
        """Turn large type into heading paths and everything else into clean paragraphs."""
        sizes = Counter[float]()
        for block in raw:
            sizes[block.font_size] += len(block.text) if block.table is None else 0
        if not sizes:
            return []
        body = sizes.most_common(1)[0][0]
        hyphenated = collect_hyphenated_words(block.text for block in raw)

        blocks: list[Block] = []
        stack: list[tuple[float, Block]] = []
        for item in raw:
            if item.table:
                above = stack[-1][1] if stack else None
                path = tuple(heading.text for _, heading in stack)
                blocks.append(
                    Block(item.text, BlockKind.TABLE, item.page_number, path, item.table, above)
                )
                continue
            text = join_wrapped_lines(item.text, hyphenated)
            if not text:
                continue
            is_heading = (
                item.font_size >= body * self._HEADING_RATIO
                and len(text) <= self._MAX_HEADING_CHARS
                and any(char.isalpha() for char in text)
            )
            if is_heading:
                while stack and stack[-1][0] <= item.font_size:
                    stack.pop()
            found = Block(
                text,
                BlockKind.PARAGRAPH,
                item.page_number,
                tuple(heading.text for _, heading in stack),
                trace_lines(item.lines, text, item.page_number),
                stack[-1][1] if stack else None,
            )
            if is_heading:
                stack.append((item.font_size, found))
            else:
                blocks.append(found)
        return blocks


def _take_table(
    blocks: list[dict[str, Any]], grid: Grid, page: int, place: Callable[[Box], Box]
) -> _PdfBlock | None:
    """The text inside a grid, one line per row. It is removed from ``blocks``."""
    cells: dict[tuple[int, int], list[list[tuple[str, Box]]]] = {}
    kept = []
    for block in blocks:
        rest = []
        for line in block.get("lines", []):
            inside: dict[tuple[int, int], list[tuple[str, Box]]] = {}
            outside = False
            before: tuple[tuple[int, int] | None, float] = (None, float("-inf"))
            for char in (char for span in line["spans"] for char in span["chars"]):
                x0, y0, x1, y1 = char["bbox"]
                cell = grid.cell((x0 + x1) / 2, (y0 + y1) / 2)
                if not char["c"].isspace():
                    if cell != before[0] and abs(x0 - before[1]) < 1:
                        return None  # a line through a word separates nothing
                    before = (cell, x1)
                if cell is not None:
                    inside.setdefault(cell, []).append((char["c"], char["bbox"]))
                elif not char["c"].isspace():
                    outside = True
            if inside and not outside:
                for cell, chars in inside.items():
                    cells.setdefault(cell, []).append(chars)
            else:
                rest.append(line)
        if rest:
            boxes = [line["bbox"] for line in rest]
            corners = [min(b[0] for b in boxes), min(b[1] for b in boxes)]
            corners += [max(b[2] for b in boxes), max(b[3] for b in boxes)]
            kept.append({**block, "lines": rest, "bbox": tuple(corners)})
    filled = {
        cell for cell, lines in cells.items() if any(c.strip() for part in lines for c, _ in part)
    }
    rows = sorted({row for row, _ in filled})
    columns = sorted({column for _, column in filled})
    if len(rows) < 2 or len(columns) < 2 or len(filled) * 2 < len(rows) * len(columns):
        return None

    text = ""
    traced: list[list[tuple[int, Box]]] = []
    for row in rows:
        text += "\n" if text else ""
        for column in columns:
            text += " | " if column != columns[0] else ""
            start = len(text)
            for line in cells.get((row, column), []):
                text += " " if len(text) > start and not text.endswith(" ") else ""
                places: list[tuple[int, Box]] = []
                for printed, box in line:
                    for char in normalize_characters(printed):
                        if not char.isspace():
                            places.append((len(text), place(box)))
                            text += char
                        elif len(text) > start and not text.endswith(" "):
                            text += " "
                traced.append(places)
            text = text[:start] + text[start:].rstrip()
    blocks[:] = kept
    return _PdfBlock(
        text=text,
        page_number=page,
        font_size=0.0,
        bold=False,
        in_margin=False,
        lines=[],
        box=grid.box,
        table=PdfSource(page, traced),
    )


# ---------------------------------------------------------------------- Markdown

_FRONT_MATTER = re.compile(r"\A---\n(.*?)\n---\s*(?:\n|\Z)", re.DOTALL)


class MarkdownExtractor:
    """Parses CommonMark plus tables. Markup is removed; code and tables keep their layout."""

    def __init__(self) -> None:
        self._parser = MarkdownIt("commonmark").enable(["table", "strikethrough"])

    def extract(self, path: Path) -> ExtractedDocument:
        try:
            source = path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError as error:
            raise ExtractionError("The Markdown file is not valid UTF-8 text.") from error
        return self.parse(source)

    def parse(self, source: str) -> ExtractedDocument:
        source = normalize_characters(source)
        metadata, body = self._split_front_matter(source)
        skipped = source[: len(source) - len(body)].count("\n")
        blocks = list(self._walk(SyntaxTreeNode(self._parser.parse(body)), skipped))
        if not blocks:
            raise ExtractionError("The file contains no text.")
        title = metadata.get("title") or next(
            (block.heading_path[0] for block in blocks if block.heading_path), None
        )
        return ExtractedDocument(blocks, title, None, metadata)

    @staticmethod
    def _split_front_matter(source: str) -> tuple[dict[str, Any], str]:
        """Reads simple ``key: value`` front matter without needing a YAML dependency."""
        match = _FRONT_MATTER.match(source)
        if not match:
            return {}, source
        metadata: dict[str, Any] = {}
        for line in match.group(1).splitlines():
            key, separator, value = line.partition(":")
            if separator and key.strip() and not key.startswith((" ", "-", "#")) and value.strip():
                metadata[key.strip().lower()] = value.strip().strip("\"'")
        return metadata, source[match.end() :]

    def _walk(self, root: SyntaxTreeNode, skipped: int) -> Iterator[Block]:
        """``skipped`` is the number of lines before the parsed text, i.e. the front matter."""
        stack: list[tuple[int, Block]] = []
        for node in root.children:
            if node.type == "heading":
                level = int(node.tag[1])
                while stack and stack[-1][0] >= level:
                    stack.pop()
                if text := _inline_text(node):
                    source = _source([_Part(text, _lines(node))], skipped)
                    stack.append((level, Block(text, source=source)))
                continue
            path = tuple(heading.text for _, heading in stack)
            for parts, kind in self._render(node):
                if text := "\n".join(part.text for part in parts):
                    above = stack[-1][1] if stack else None
                    yield Block(text, kind, None, path, _source(parts, skipped), above)

    def _render(self, node: SyntaxTreeNode) -> Iterator[tuple[list[_Part], BlockKind]]:
        match node.type:
            case "paragraph":
                yield [_Part(_inline_text(node), _lines(node))], BlockKind.PARAGRAPH
            case "fence" | "code_block":
                yield _code_parts(node), BlockKind.CODE
            case "bullet_list" | "ordered_list":
                yield list(_list_parts(node)), BlockKind.LIST
            case "table":
                rows = [row for section in node.children for row in section.children]
                yield (
                    [
                        _Part(" | ".join(map(_inline_text, row.children)), _lines(row), whole=True)
                        for row in rows
                    ],
                    BlockKind.TABLE,
                )
            case "blockquote":
                for child in node.children:
                    yield from self._render(child)
            case _:
                return


@dataclass(slots=True, frozen=True)
class _Part:
    """One element of the file, which becomes one or more lines of a block."""

    text: str
    lines: tuple[int, int]  # in the parsed text, from 1
    prefix: int = 0
    whole: bool = False


def _lines(node: SyntaxTreeNode) -> tuple[int, int]:
    first, after = node.map or (0, 1)
    return first + 1, after


def _source(parts: list[_Part], skipped: int) -> TextSource:
    anchors, start = [], 0
    for part in parts:
        end = start + len(part.text)
        first, last = part.lines
        anchors.append(
            Anchor(start, end, (first + skipped, last + skipped), part.prefix, part.whole)
        )
        start = end + 1
    return TextSource(anchors)


def _code_parts(node: SyntaxTreeNode) -> list[_Part]:
    """Every line of code separately. Cleaning can drop blank lines, so they are matched again."""
    first = _lines(node)[0] + (1 if node.type == "fence" else 0)
    original = [line.expandtabs(4).rstrip() for line in node.content.split("\n")]
    parts, position = [], 0
    for line in clean_preformatted(node.content).split("\n"):
        while position < len(original) and original[position] != line:
            position += 1
        parts.append(_Part(line, (first + position, first + position)))
        position += 1
    return parts


def _inline_text(node: SyntaxTreeNode) -> str:
    parts: list[str] = []
    for item in node.walk():
        if item.type in {"text", "code_inline"}:
            parts.append(item.content)
        elif item.type in {"softbreak", "hardbreak"}:
            parts.append(" ")
        elif item.type == "image":
            parts.append(item.content)
    return collapse_spaces("".join(parts))


def _list_parts(node: SyntaxTreeNode, depth: int = 0) -> Iterator[_Part]:
    ordered = node.type == "ordered_list"
    start = int(node.attrs.get("start", 1) or 1)
    for offset, item in enumerate(node.children):
        marker = f"{start + offset}." if ordered else "-"
        first = True
        for child in item.children:
            if child.type in {"bullet_list", "ordered_list"}:
                yield from _list_parts(child, depth + 1)
                continue
            text = (
                clean_preformatted(child.content)
                if child.type in {"fence", "code_block"}
                else _inline_text(child)
            )
            if text:
                prefix = f"{'  ' * depth}{marker if first else ' '} "
                yield _Part(prefix + text, _lines(child), len(prefix))
                first = False


# ---------------------------------------------------------------------- Registry

EXTENSIONS = {
    ".pdf": "pdf",
    ".md": "markdown",
    ".markdown": "markdown",
    ".docx": "docx",
    ".html": "html",
    ".htm": "html",
    ".txt": "text",
    ".csv": "csv",
    ".tsv": "csv",
}


@dataclass(slots=True, frozen=True)
class ConvertedExtractor:
    """Every format that is written as Markdown first."""

    file_type: str

    def extract(self, path: Path) -> ExtractedDocument:
        return MarkdownExtractor().parse(to_markdown(self.file_type, path))


def get_extractor(file_type: str, max_pdf_pages: int = 2000) -> Extractor:
    if file_type == "pdf":
        return PdfExtractor(max_pdf_pages)
    if file_type == "markdown":
        return MarkdownExtractor()
    if file_type in CONVERTERS:
        return ConvertedExtractor(file_type)
    raise UnsupportedFileError(f"Files of type '{file_type}' are not supported.")
