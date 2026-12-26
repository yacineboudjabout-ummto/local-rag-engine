"""Turns Word, HTML, plain text and CSV files into Markdown.

Everything that is not a PDF is read as Markdown, so headings, lists, tables and exact positions
work the same way for all of these formats, and the interface has one way to show them. The result
depends only on the file, so it is not stored: it is written again whenever it is needed.
"""

from __future__ import annotations

import codecs
import csv
import re
import zipfile
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from html.parser import HTMLParser
from itertools import islice
from pathlib import Path
from xml.etree import ElementTree
from xml.etree.ElementTree import Element

from app.core.errors import ExtractionError
from app.ingestion.cleaning import collapse_spaces, normalize_characters

# ------------------------------------------------------------ writing Markdown

_SPECIAL = re.compile(r"([\\`*_\[\]<>&~|])")
_LINE_START = re.compile(r"^(?:([#+=-])|(\d{1,9})([.)]))")


def escape(text: str) -> str:
    """One line in which no character means anything to Markdown."""
    text = _SPECIAL.sub(r"\\\1", collapse_spaces(normalize_characters(text)))
    return _LINE_START.sub(lambda m: f"\\{m[1]}" if m[1] else f"{m[2]}\\{m[3]}", text)


@dataclass(slots=True)
class MarkdownWriter:
    title: str | None = None
    author: str | None = None
    parts: list[str] = field(default_factory=list)
    _items: list[str] = field(default_factory=list)

    def heading(self, level: int, text: str) -> None:
        if text := escape(text):
            self._add(f"{'#' * min(max(level, 1), 6)} {text}")

    def paragraph(self, text: str) -> None:
        if text := escape(text):
            self._add(text)

    def item(self, depth: int, text: str) -> None:
        """An item cannot be deeper than one level below the item before it."""
        if text := escape(text):
            last = self._items[-1] if self._items else None
            deepest = 0 if last is None else (len(last) - len(last.lstrip())) // 2 + 1
            self._items.append(f"{'  ' * min(depth, deepest)}- {text}")

    def code(self, text: str) -> None:
        text = normalize_characters(text).strip("\n")
        if text.strip():
            longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
            fence = "`" * max(3, longest + 1)
            self._add(f"{fence}\n{text}\n{fence}")

    def table(self, rows: Iterable[list[str]]) -> None:
        cells = [[escape(cell) for cell in row] for row in rows]
        cells = [row for row in cells if any(row)]
        if not cells:
            return
        width = max(map(len, cells))
        lines = [f"| {' | '.join(row + [''] * (width - len(row)))} |" for row in cells]
        self._add("\n".join([lines[0], "|" + " --- |" * width, *lines[1:]]))

    def text(self) -> str:
        self._end_list()
        facts = {"title": self.title, "author": self.author}
        front = [
            f"{key}: {collapse_spaces(normalize_characters(value))}"
            for key, value in facts.items()
            if value and value.strip()
        ]
        head = ["---", *front, "---", ""] if front else []
        return "\n".join(head) + ("\n" if head else "") + "\n\n".join(self.parts) + "\n"

    def _add(self, part: str) -> None:
        self._end_list()
        self.parts.append(part)

    def _end_list(self) -> None:
        if self._items:
            self.parts.append("\n".join(self._items))
            self._items = []


def decode(data: bytes, declared: str | None = None) -> str:
    """UTF-8 if it is UTF-8, otherwise what the file says, otherwise the old Windows encoding."""
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        encodings = ["utf-16"]
    else:
        encodings = ["utf-8-sig", *([declared] if declared else []), "windows-1252"]
    for encoding in encodings:
        try:
            return data.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            continue
    return data.decode("windows-1252", errors="replace")


# ------------------------------------------------------------------------ Word

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_DC = "{http://purl.org/dc/elements/1.1/}"
_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"
_MAX_UNPACKED = 200 * 1024 * 1024


def _word(path: Path) -> str:
    try:
        with zipfile.ZipFile(path) as archive:
            document = _part(archive, "word/document.xml")
            if document is None:
                raise ExtractionError("The Word file contains no document.")
            levels = _heading_levels(_part(archive, "word/styles.xml"))
            properties = _part(archive, "docProps/core.xml")
    except (zipfile.BadZipFile, ElementTree.ParseError, OSError, NotImplementedError) as error:
        raise ExtractionError("The Word file is damaged and could not be opened.") from error
    writer = MarkdownWriter()
    if properties is not None:
        writer.title = properties.findtext(f"{_DC}title")
        writer.author = properties.findtext(f"{_DC}creator")
    _word_blocks(document, levels, writer)
    return writer.text()


def _part(archive: zipfile.ZipFile, name: str) -> Element | None:
    try:
        info = archive.getinfo(name)
    except KeyError:
        return None
    if info.file_size > _MAX_UNPACKED:
        raise ExtractionError("The Word file is too large once it is unpacked.")
    with archive.open(info) as stream:
        data = stream.read(_MAX_UNPACKED)
    if b"<!DOCTYPE" in data.replace(b"\0", b""):  # the way to attack an XML reader; Word has none
        raise ExtractionError("The Word file contains definitions that are not allowed in it.")
    return ElementTree.fromstring(data)  # noqa: S314


def _heading_levels(styles: Element | None) -> dict[str, int]:
    """Level by style id. The id is translated ("Titre1"), the name of a built-in style is not."""
    found: dict[str, int] = {}
    parents: dict[str, str] = {}
    for style in styles.iter(f"{_W}style") if styles is not None else ():
        key = style.get(f"{_W}styleId", "")
        name = _value(style.find(f"{_W}name")).lower()
        outline = _value(style.find(f"{_W}pPr/{_W}outlineLvl"))
        if match := re.fullmatch(r"heading (\d)", name):
            found[key] = int(match[1])
        elif name == "title":
            found[key] = 1
        elif outline.isdigit() and int(outline) < 9:
            found[key] = int(outline) + 1
        parents[key] = _value(style.find(f"{_W}basedOn"))
    for key in parents:
        seen, current = {key}, key
        while (
            current not in found and (current := parents.get(current, "")) and current not in seen
        ):
            seen.add(current)
        if current in found:
            found[key] = found[current]
    return found


def _value(element: Element | None) -> str:
    return "" if element is None else element.get(f"{_W}val", "")


def _word_blocks(parent: Element, levels: dict[str, int], writer: MarkdownWriter) -> None:
    for child in parent:
        if child.tag == f"{_W}p":
            boxes: list[Element] = []
            text = "".join(_word_text(child, boxes))
            style = levels.get(_value(child.find(f"{_W}pPr/{_W}pStyle")))
            number = child.find(f"{_W}pPr/{_W}numPr")
            if style:
                writer.heading(style, text)
            elif number is not None:
                depth = _value(number.find(f"{_W}ilvl"))
                writer.item(int(depth) if depth.isdigit() else 0, text)
            else:
                writer.paragraph(text)
            for box in boxes:
                _word_blocks(box, levels, writer)
        elif child.tag == f"{_W}tbl":
            writer.table(
                [
                    " ".join(filter(None, ("".join(_word_text(p)) for p in cell.iter(f"{_W}p"))))
                    for cell in row.iter(f"{_W}tc")
                ]
                for row in child.iter(f"{_W}tr")
            )
        elif child.tag not in (f"{_W}del", _FALLBACK):
            _word_blocks(child, levels, writer)


def _word_text(parent: Element, boxes: list[Element] | None = None) -> Iterator[str]:
    """The text with tracked changes accepted. Text boxes are collected instead of read."""
    for child in parent:
        if child.tag == f"{_W}t":
            yield child.text or ""
        elif child.tag in (f"{_W}tab", f"{_W}br", f"{_W}cr"):
            yield " "
        elif child.tag == f"{_W}noBreakHyphen":
            yield "-"
        elif child.tag == f"{_W}txbxContent":
            if boxes is not None:
                boxes.append(child)
        elif child.tag not in (f"{_W}pPr", f"{_W}del", f"{_W}moveFrom", _FALLBACK):
            yield from _word_text(child, boxes)


# ------------------------------------------------------------------------ HTML

_IGNORED = {"script", "style", "template", "noscript", "svg", "nav", "head", "button", "select"}
_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source",
         "track", "wbr"}  # fmt: skip
_INLINE = {"a", "abbr", "b", "bdi", "bdo", "cite", "code", "data", "del", "dfn", "em", "font", "i",
           "ins", "kbd", "label", "mark", "q", "s", "samp", "small", "span", "strong", "sub",
           "sup", "time", "tt", "u", "var"}  # fmt: skip
_CHARSET = re.compile(rb"<meta[^>]+charset\s*=\s*[\"']?\s*([\w-]+)", re.IGNORECASE)


class _HtmlReader(HTMLParser):
    """Follows the structure and forgives missing end tags, as browsers do."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.writer = MarkdownWriter()
        self._text: list[str] = []
        self._hidden: list[str] = []  # open tags inside something that is not shown
        self._heading = 0
        self._lists = 0
        self._pre = 0
        self._title = False
        self._rows: list[list[str]] | None = None
        self._tables = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        given = dict(attrs)
        if tag == "title" and not self.writer.title:
            self._title = True
            return
        if self._hidden or tag in _IGNORED or "hidden" in given:
            if tag == "body":  # an unclosed head ends here
                self._hidden.clear()
            elif tag not in _VOID:
                self._hidden.append(tag)
            return
        if tag == "br":
            self._text.append("\n" if self._pre else " ")
        elif tag == "img":
            self._text.append(f" {given.get('alt') or ''} ")
        elif tag not in _INLINE:
            self._block(tag)

    def _block(self, tag: str) -> None:
        if self._rows is not None:
            self._table_start(tag)
            return
        self._flush()
        if tag in ("ul", "ol"):
            self._lists += 1
        elif tag == "pre":
            self._pre += 1
        elif tag == "table":
            self._rows, self._tables = [], 1
        elif re.fullmatch(r"h[1-6]", tag):
            self._heading = int(tag[1])

    def _table_start(self, tag: str) -> None:
        """A table inside a table belongs to the text of its cell."""
        assert self._rows is not None
        self._text.append(" ")
        if tag == "table":
            self._tables += 1
        elif self._tables == 1 and tag == "tr":
            self._cell()
            self._rows.append([])
        elif self._tables == 1 and tag in ("td", "th"):
            self._cell()
            if not self._rows:
                self._rows.append([])
            self._rows[-1].append("")

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._title = False
        if self._hidden:
            if tag in self._hidden:
                while self._hidden.pop() != tag:
                    pass
            return
        if tag in _INLINE or tag in _VOID:
            return
        if self._rows is not None:
            self._text.append(" ")
            if tag == "table":
                self._tables -= 1
                if not self._tables:
                    self._cell()
                    self.writer.table(self._rows)
                    self._rows = None
            return
        self._flush()
        if tag in ("ul", "ol"):
            self._lists = max(0, self._lists - 1)
        elif tag == "pre":
            self._pre = max(0, self._pre - 1)
        elif re.fullmatch(r"h[1-6]", tag):
            self._heading = 0

    def handle_data(self, data: str) -> None:
        if self._title:
            self.writer.title = (self.writer.title or "") + data
        elif not self._hidden:
            self._text.append(data)

    def _cell(self) -> None:
        text = "".join(self._text)
        self._text.clear()
        if self._rows and self._rows[-1]:
            self._rows[-1][-1] += text
        elif text.strip():  # a caption or text at a place where none belongs
            self.writer.paragraph(text)

    def _flush(self) -> None:
        text = "".join(self._text)
        self._text.clear()
        if self._heading:
            self.writer.heading(self._heading, text)
        elif self._pre:
            self.writer.code(text)
        elif self._lists:
            self.writer.item(self._lists - 1, text)
        else:
            self.writer.paragraph(text)

    def close(self) -> None:
        super().close()
        if self._rows is not None:
            self._cell()
            self.writer.table(self._rows)
            self._rows = None
        self._flush()


_MAIN = re.compile(r"<main\b.*?</main\s*>", re.IGNORECASE | re.DOTALL)
_TITLE = re.compile(r"<title\b.*?</title\s*>", re.IGNORECASE | re.DOTALL)


def _html(path: Path) -> str:
    data = path.read_bytes()
    declared = _CHARSET.search(data[:4096])
    source = decode(data, declared[1].decode("ascii") if declared else None)
    if main := _MAIN.search(source):
        title = _TITLE.search(source)
        source = (title[0] if title else "") + main[0]
    reader = _HtmlReader()
    reader.feed(source)
    reader.close()
    return reader.writer.text()


# -------------------------------------------------------------- text and tables


def _text(path: Path) -> str:
    writer = MarkdownWriter()
    for part in re.split(r"\n[^\S\n]*\n", re.sub(r"\r\n?", "\n", decode(path.read_bytes()))):
        writer.paragraph(part)
    return writer.text()


_MAX_ROWS = 20_000


def _csv(path: Path) -> str:
    """One list item per row, with the name of the column in front of every value. A row of a
    table means nothing without the names, and a passage usually starts far below them."""
    lines = decode(path.read_bytes()).splitlines(keepends=True)
    first = next((line for line in lines if line.strip()), "")
    separator = max(",;\t|", key=first.count)
    writer = MarkdownWriter()
    try:
        rows = (row for row in csv.reader(lines, delimiter=separator) if any(map(str.strip, row)))
        names = [collapse_spaces(name) for name in next(rows, [])]
        for row in islice(rows, _MAX_ROWS):
            writer.item(
                0,
                "; ".join(
                    f"{(names[i] if i < len(names) else '') or f'Column {i + 1}'}: {value.strip()}"
                    for i, value in enumerate(row)
                    if value.strip()
                ),
            )
        if next(rows, None) is not None:
            raise ExtractionError(
                f"The table has more than {_MAX_ROWS:,} rows. Split it into smaller files."
            )
    except csv.Error as error:
        raise ExtractionError(f"The table could not be read: {error}.") from error
    return writer.text()


CONVERTERS: dict[str, Callable[[Path], str]] = {
    "docx": _word,
    "html": _html,
    "text": _text,
    "csv": _csv,
}


def to_markdown(file_type: str, path: Path) -> str:
    return CONVERTERS[file_type](path)
