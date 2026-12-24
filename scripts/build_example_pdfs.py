"""Render ``examples/pdf_sources/*.md`` to the PDFs in ``examples/documents``.

The PDFs are committed, so this only needs to run after editing a source. They get a running
header and page numbers on purpose: the ingestion pipeline has to recognise and remove them.
"""

from __future__ import annotations

import io
import re
from pathlib import Path

import pymupdf
from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "examples" / "pdf_sources"
TARGET = ROOT / "examples" / "documents"
PAGE = pymupdf.paper_rect("a5")
BODY = PAGE + (45, 55, -45, -55)  # noqa: RUF005 (rectangle arithmetic, not a tuple)
CSS = """
body { font-family: serif; font-size: 10pt; line-height: 1.35; }
h1 { font-family: sans-serif; font-size: 18pt; margin-bottom: 8pt; }
h2 { font-family: sans-serif; font-size: 13pt; margin-top: 12pt; margin-bottom: 4pt; }
p { margin: 0 0 6pt 0; }
td, th { padding: 3pt; border: 0.5pt solid #888; text-align: left; }
code { font-family: monospace; font-size: 9pt; }
"""


def build(source: Path) -> Path:
    raw = source.read_text(encoding="utf-8")
    match = re.match(r"---\n(.*?)\n---\n", raw, re.DOTALL)
    assert match, f"{source} needs front matter"
    meta = dict(line.split(": ", 1) for line in match.group(1).splitlines())
    html = MarkdownIt("commonmark").enable("table").render(raw[match.end() :])

    buffer = io.BytesIO()
    writer = pymupdf.DocumentWriter(buffer)
    story = pymupdf.Story(html, user_css=CSS)
    more = True
    while more:
        device = writer.begin_page(PAGE)
        more, _ = story.place(BODY)
        story.draw(device)
        writer.end_page()
    writer.close()

    document = pymupdf.open("pdf", buffer.getvalue())
    for number, page in enumerate(document, start=1):
        page.insert_text((45, 28), f"Nimbus | {meta['title']}", fontsize=7.5, fontname="helv")
        footer = f"Page {number} of {document.page_count}"
        page.insert_text((PAGE.width - 95, PAGE.height - 22), footer, fontsize=7.5, fontname="helv")
    document.set_metadata({**meta, "creationDate": "D:20250110090000Z", "producer": "PyMuPDF"})
    target = TARGET / f"{source.stem}.pdf"
    document.save(target, garbage=4, deflate=True, no_new_id=True)
    return target


if __name__ == "__main__":
    for path in sorted(SOURCES.glob("*.md")):
        print(f"wrote {build(path).relative_to(ROOT)}")
