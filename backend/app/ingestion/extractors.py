"""PDF and Markdown extraction."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterator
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
        content = page.get_text("dict", sort=True, flags=pymupdf.TEXTFLAGS_TEXT)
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
            _, top, _, bottom = block["bbox"]
            yield _PdfBlock(
                text=text,
                page_number=index + 1,
                font_size=sizes.most_common(1)[0][0] if sizes else 0.0,
                bold=bold_chars * 2 > sizes.total(),
                in_margin=bottom < height * self._MARGIN or top > height * (1 - self._MARGIN),
            )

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
            sizes[block.font_size] += len(block.text)
        if not sizes:
            return []
        body = sizes.most_common(1)[0][0]
        hyphenated = collect_hyphenated_words(block.text for block in raw)

        blocks: list[Block] = []
        stack: list[tuple[float, str]] = []
        for item in raw:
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
                stack.append((item.font_size, text))
                continue
            path = tuple(heading for _, heading in stack)
            blocks.append(Block(text, BlockKind.PARAGRAPH, item.page_number, path))
        return blocks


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
        source = normalize_characters(source)
        metadata, source = self._split_front_matter(source)
        blocks = list(self._walk(SyntaxTreeNode(self._parser.parse(source))))
        if not blocks:
            raise ExtractionError("The Markdown file contains no text.")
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

    def _walk(self, root: SyntaxTreeNode) -> Iterator[Block]:
        stack: list[tuple[int, str]] = []
        for node in root.children:
            if node.type == "heading":
                level = int(node.tag[1])
                while stack and stack[-1][0] >= level:
                    stack.pop()
                if text := _inline_text(node):
                    stack.append((level, text))
                continue
            path = tuple(text for _, text in stack)
            for text, kind in self._render(node):
                if text:
                    yield Block(text, kind, None, path)

    def _render(self, node: SyntaxTreeNode) -> Iterator[tuple[str, BlockKind]]:
        match node.type:
            case "paragraph":
                yield _inline_text(node), BlockKind.PARAGRAPH
            case "fence" | "code_block":
                yield clean_preformatted(node.content), BlockKind.CODE
            case "bullet_list" | "ordered_list":
                yield "\n".join(_list_lines(node)), BlockKind.LIST
            case "table":
                rows = [
                    " | ".join(_inline_text(cell) for cell in row.children)
                    for section in node.children
                    for row in section.children
                ]
                yield "\n".join(rows), BlockKind.TABLE
            case "blockquote":
                for child in node.children:
                    yield from self._render(child)
            case _:
                return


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


def _list_lines(node: SyntaxTreeNode, depth: int = 0) -> Iterator[str]:
    ordered = node.type == "ordered_list"
    start = int(node.attrs.get("start", 1) or 1)
    for offset, item in enumerate(node.children):
        marker = f"{start + offset}." if ordered else "-"
        first = True
        for child in item.children:
            if child.type in {"bullet_list", "ordered_list"}:
                yield from _list_lines(child, depth + 1)
                continue
            text = (
                clean_preformatted(child.content)
                if child.type in {"fence", "code_block"}
                else _inline_text(child)
            )
            if text:
                yield f"{'  ' * depth}{marker if first else ' '} {text}"
                first = False


# ---------------------------------------------------------------------- Registry

EXTENSIONS = {".pdf": "pdf", ".md": "markdown", ".markdown": "markdown"}


def get_extractor(file_type: str, max_pdf_pages: int = 2000) -> Extractor:
    if file_type == "pdf":
        return PdfExtractor(max_pdf_pages)
    if file_type == "markdown":
        return MarkdownExtractor()
    raise UnsupportedFileError(f"Files of type '{file_type}' are not supported.")
