"""Word, HTML, text and CSV files are turned into Markdown and then read like any Markdown file."""

import zipfile
from pathlib import Path

import pytest

from app.core.errors import ExtractionError, UnsupportedFileError
from app.ingestion.convert import to_markdown
from app.ingestion.extractors import get_extractor
from app.ingestion.types import Block, BlockKind
from app.ingestion.validation import check_signature, file_type_for

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
STYLES = f"""<w:styles {W}>
<w:style w:type="paragraph" w:styleId="Titre1"><w:name w:val="heading 1"/></w:style>
<w:style w:type="paragraph" w:styleId="Titre2"><w:name w:val="heading 2"/></w:style>
<w:style w:type="paragraph" w:styleId="Mine"><w:name w:val="My heading"/>
<w:basedOn w:val="Titre2"/></w:style>
<w:style w:type="paragraph" w:styleId="T"><w:name w:val="Title"/></w:style>
</w:styles>"""


def paragraph(text: str, style: str = "", extra: str = "") -> str:
    style = f'<w:pStyle w:val="{style}"/>' if style else ""
    return f"<w:p><w:pPr>{style}{extra}</w:pPr><w:r><w:t>{text}</w:t></w:r></w:p>"


def make_docx(path: Path, body: str, title: str = "") -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr(
            "word/document.xml", f"<w:document {W}><w:body>{body}</w:body></w:document>"
        )
        archive.writestr("word/styles.xml", STYLES)
        if title:
            archive.writestr(
                "docProps/core.xml",
                '<cp:coreProperties xmlns:cp="c" xmlns:dc="http://purl.org/dc/elements/1.1/">'
                f"<dc:title>{title}</dc:title><dc:creator>Mina</dc:creator></cp:coreProperties>",
            )
    return path


def write(path: Path, text: str, encoding: str = "utf-8") -> Path:
    path.write_bytes(text.encode(encoding))
    return path


def blocks(path: Path, file_type: str) -> list[Block]:
    return get_extractor(file_type).extract(path).blocks


# ------------------------------------------------------------------- Word


def test_word_headings_come_from_the_style_and_not_from_its_translated_id(tmp_path: Path) -> None:
    body = (
        paragraph("Leave", "Titre1")
        + paragraph("Parents", "Mine")
        + paragraph("Sixteen weeks are paid.")
    )
    [found] = blocks(make_docx(tmp_path / "a.docx", body), "docx")
    assert found.heading_path == ("Leave", "Parents")
    assert found.text == "Sixteen weeks are paid."


def test_word_title_and_author_come_from_the_properties(tmp_path: Path) -> None:
    path = make_docx(tmp_path / "a.docx", paragraph("Text."), title="Travel: rules")
    document = get_extractor("docx").extract(path)
    assert document.title == "Travel: rules"
    assert document.metadata["author"] == "Mina"


def test_word_lists_tables_links_and_breaks(tmp_path: Path) -> None:
    item = '<w:numPr><w:ilvl w:val="{}"/><w:numId w:val="1"/></w:numPr>'
    body = (
        paragraph("First", extra=item.format(0))
        + paragraph("Nested", extra=item.format(1))
        + "<w:tbl><w:tr><w:tc>"
        + paragraph("Zone")
        + "</w:tc><w:tc>"
        + paragraph("Rate")
        + "</w:tc></w:tr><w:tr><w:tc>"
        + paragraph("A|B")
        + paragraph("second line")
        + "</w:tc><w:tc>"
        + paragraph("12")
        + "</w:tc></w:tr></w:tbl>"
        + "<w:p><w:r><w:t>See </w:t></w:r>"
        "<w:hyperlink><w:r><w:t>the guide</w:t></w:r></w:hyperlink>"
        "<w:r><w:br/><w:t>below</w:t></w:r></w:p>"
    )
    found = blocks(make_docx(tmp_path / "a.docx", body), "docx")
    assert [(b.kind, b.text) for b in found] == [
        (BlockKind.LIST, "- First\n  - Nested"),
        (BlockKind.TABLE, "Zone | Rate\nA|B second line | 12"),
        (BlockKind.PARAGRAPH, "See the guide below"),
    ]


def test_word_changes_are_read_as_accepted(tmp_path: Path) -> None:
    body = (
        "<w:p><w:r><w:t>Ten </w:t></w:r>"
        "<w:del><w:r><w:delText>nine </w:delText></w:r></w:del>"
        "<w:ins><w:r><w:t>days</w:t></w:r></w:ins></w:p>"
    )
    assert blocks(make_docx(tmp_path / "a.docx", body), "docx")[0].text == "Ten days"


def test_a_text_box_is_read_once(tmp_path: Path) -> None:
    """Word stores a text box twice, for new and for old programs."""
    mc = "http://schemas.openxmlformats.org/markup-compatibility/2006"
    box = f"<w:txbxContent>{paragraph('In a box.')}</w:txbxContent>"
    body = (
        f'<w:p xmlns:mc="{mc}"><w:r><w:t>Outside.</w:t></w:r><w:r><mc:AlternateContent>'
        f"<mc:Choice>{box}</mc:Choice><mc:Fallback>{box}</mc:Fallback>"
        "</mc:AlternateContent></w:r></w:p>"
    )
    found = [b.text for b in blocks(make_docx(tmp_path / "a.docx", body), "docx")]
    assert found == ["Outside.", "In a box."]


@pytest.mark.parametrize("damage", ["not a zip", "no document", "broken xml"])
def test_a_damaged_word_file_is_explained(tmp_path: Path, damage: str) -> None:
    path = tmp_path / "a.docx"
    if damage == "not a zip":
        path.write_bytes(b"PK\x03\x04 nothing")
    else:
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("word/document.xml" if damage == "broken xml" else "x", "<w:p>")
    with pytest.raises(ExtractionError, match="Word"):
        blocks(path, "docx")


def test_a_word_file_that_unpacks_to_too_much_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "a.docx"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml", b" " * (201 * 1024 * 1024))
    with pytest.raises(ExtractionError, match="too large"):
        blocks(path, "docx")


@pytest.mark.parametrize("encoding", ["utf-8", "utf-16"])
def test_xml_definitions_are_refused(tmp_path: Path, encoding: str) -> None:
    path = tmp_path / "a.docx"
    text = f'<?xml version="1.0" encoding="{encoding}"?><!DOCTYPE d [<!ENTITY a "b">]><d>&a;</d>'
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", text.encode(encoding))
    with pytest.raises(ExtractionError, match="not allowed"):
        blocks(path, "docx")


# ------------------------------------------------------------------- HTML

PAGE = """<!doctype html><html><head><title>Station  manual</title><style>p{}</style></head>
<body><nav><a href="/">Home</a></nav><h1>Pumps</h1>
<p>Open the <b>blue</b>
 valve<br>first &amp; wait.</p><script>alert(1)</script>
<ul><li>One<ul><li>Two</li></ul></li><li><p>Three</p></li></ul>
<table><tr><th>Part</th><th>Bar</th></tr><tr><td>Main</td><td>4</td></tr></table>
<pre>run  --fast
  now</pre><div>Loose text<p>Then a paragraph.</p></div>
<p hidden>Secret</p><img src="http://example.com/x.png" alt="A pump">
</body></html>"""


def test_html_structure(tmp_path: Path) -> None:
    document = get_extractor("html").extract(write(tmp_path / "a.html", PAGE))
    assert document.title == "Station manual"
    assert [(b.kind.value, b.text) for b in document.blocks] == [
        ("paragraph", "Open the blue valve first & wait."),
        ("list", "- One\n  - Two\n- Three"),
        ("table", "Part | Bar\nMain | 4"),
        ("code", "run  --fast\n  now"),
        ("paragraph", "Loose text"),
        ("paragraph", "Then a paragraph."),
        ("paragraph", "A pump"),
    ]
    assert {b.heading_path for b in document.blocks} == {("Pumps",)}


def test_html_reads_only_the_main_part_if_there_is_one(tmp_path: Path) -> None:
    page = "<header><p>Menu</p></header><main><p>The content.</p></main><footer>Imprint</footer>"
    assert [b.text for b in blocks(write(tmp_path / "a.html", page), "html")] == ["The content."]


def test_html_uses_the_declared_encoding(tmp_path: Path) -> None:
    page = '<meta charset="windows-1252"><p>Équipe – été</p>'
    [found] = blocks(write(tmp_path / "a.html", page, "windows-1252"), "html")
    assert found.text == "Équipe – été"


def test_unclosed_html_is_still_read(tmp_path: Path) -> None:
    page = "<h2>A</h2><p>one<p>two<ul><li>x<li>y</ul><table><tr><td>1<td>2</table>"
    assert [b.text for b in blocks(write(tmp_path / "a.html", page), "html")] == [
        "one", "two", "- x\n- y", "1 | 2",
    ]  # fmt: skip


# ------------------------------------------------------------- plain text


def test_text_is_split_at_empty_lines_and_its_characters_mean_nothing(tmp_path: Path) -> None:
    text = (
        "# not a heading\n*stars* and <b>tags</b>\n\n- a dash\n1. a number\n\n    indented\n---\n"
    )
    found = blocks(write(tmp_path / "a.txt", text), "text")
    assert [(b.kind, b.text, b.heading_path) for b in found] == [
        (BlockKind.PARAGRAPH, "# not a heading *stars* and <b>tags</b>", ()),
        (BlockKind.PARAGRAPH, "- a dash 1. a number", ()),
        (BlockKind.PARAGRAPH, "indented ---", ()),
    ]


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16", "windows-1252"])
def test_text_encodings(tmp_path: Path, encoding: str) -> None:
    [found] = blocks(write(tmp_path / "a.txt", "L’été à Orléans", encoding), "text")
    assert found.text == "L’été à Orléans"


def test_every_punctuation_mark_survives_the_way_through_markdown(tmp_path: Path) -> None:
    marks = (
        r"""a!b"c#d$e%f&g'h(i)j*k+l,m-n.o/p:q;r<s=t>u?v@w[x\y]z^a_b`c{d|e}f~g &amp; ~~x~~ [^1] """
    )
    lines = [f"{mark} {marks}{mark}" for mark in "#>-+=*~`|1.:"]
    text = "\n\n".join(lines) + "\n\n1) x\n\n===\n\n[a]: http://b.c"
    found = [b.text for b in blocks(write(tmp_path / "a.txt", text), "text")]
    assert found == [" ".join(line.split()) for line in text.split("\n\n")]


# -------------------------------------------------------------------- CSV


def test_every_row_of_a_table_names_its_columns(tmp_path: Path) -> None:
    text = 'City,Inhabitants,Note\nLyon,522250,"on the ""Rhône"", old"\nBrest,,\n\n'
    [found] = blocks(write(tmp_path / "a.csv", text), "csv")
    assert found.kind is BlockKind.LIST
    assert (
        found.text == '- City: Lyon; Inhabitants: 522250; Note: on the "Rhône", old\n- City: Brest'
    )


@pytest.mark.parametrize("separator", [";", "\t", "|"])
def test_other_separators(tmp_path: Path, separator: str) -> None:
    text = f"a{separator}b\n1,5{separator}2\n"
    [found] = blocks(write(tmp_path / "a.csv", text), "csv")
    assert found.text == "- a: 1,5; b: 2"


def test_rows_with_more_values_than_names(tmp_path: Path) -> None:
    [found] = blocks(write(tmp_path / "a.csv", "a,b\n1,2,3\n"), "csv")
    assert found.text == "- a: 1; b: 2; Column 3: 3"


def test_a_table_with_too_many_rows_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ExtractionError, match="20,000"):
        blocks(write(tmp_path / "a.csv", "a\n" + "1\n" * 20_001), "csv")


def test_only_names_are_not_a_table(tmp_path: Path) -> None:
    with pytest.raises(ExtractionError, match="no text"):
        blocks(write(tmp_path / "a.csv", "a,b\n"), "csv")


# -------------------------------------------------------------- positions


def test_positions_lead_into_the_reading_text(tmp_path: Path) -> None:
    path = write(tmp_path / "a.html", "<h1>T</h1><p>one</p><p>two *stars*</p>")
    lines = to_markdown("html", path).split("\n")
    found = blocks(path, "html")[1]
    assert found.source is not None
    [place] = found.source.ranges(4, 11)  # type: ignore[attr-defined]
    assert lines[place.lines[0] - 1] == r"two \*stars\*"
    assert (place.start, place.end) == (4, 11)  # in the text as it is displayed


# ----------------------------------------------------------------- uploads


@pytest.mark.parametrize(
    ("name", "file_type"),
    [("a.DOCX", "docx"), ("a.htm", "html"), ("a.txt", "text"), ("a.csv", "csv"), ("a.tsv", "csv")],
)
def test_file_types(name: str, file_type: str) -> None:
    assert file_type_for(name)[0] == file_type


def test_the_content_has_to_match_the_name() -> None:
    check_signature("docx", b"PK\x03\x04...")
    check_signature("text", "é".encode("utf-16"))
    with pytest.raises(UnsupportedFileError, match="Word"):
        check_signature("docx", b"\xd0\xcf\x11\xe0 an old .doc file")
    with pytest.raises(UnsupportedFileError, match="binary"):
        check_signature("csv", b"a,b\x00\x01")
