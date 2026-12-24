"""Text normalisation.

The rules are conservative: they repair extraction artefacts and leave wording, case, numbers
and identifiers untouched, because citations show this text as the source's own words.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Sequence

_TRANSLATION = str.maketrans(
    {
        "ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl", "ﬅ": "st", "ﬆ": "st",
        "\u00a0": " ", "\u2007": " ", "\u202f": " ", "\u2009": " ", "\u200a": " ",
        "\u00ad": None, "\u200b": None, "\u200c": None, "\u200d": None, "\u2060": None,
        "\ufeff": None, "\ufffd": None,
        "\r": "\n",
    }
)  # fmt: skip
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_LINE_HYPHEN = re.compile(r"(\w+)-\n(\w+)")
_HYPHENATED = re.compile(r"\b\w+-\w+\b")


def normalize_characters(text: str) -> str:
    return _CONTROL.sub("", text.replace("\r\n", "\n").translate(_TRANSLATION))


def collect_hyphenated_words(texts: Iterable[str]) -> set[str]:
    """Words the document itself writes with a hyphen, e.g. ``cross-encoder``."""
    words: set[str] = set()
    for text in texts:
        words.update(match.lower() for match in _HYPHENATED.findall(text))
    return words


def join_wrapped_lines(text: str, hyphenated: set[str] | frozenset[str] = frozenset()) -> str:
    """Undo hard line wrapping inside one paragraph.

    A word split at a line end loses its hyphen unless it is a compound: either the document
    uses the hyphenated form elsewhere, or the second half starts with a capital or a digit
    (``GPT-\\n4``, ``Jean-\\nPaul``).
    """

    def repair(match: re.Match[str]) -> str:
        left, right = match.groups()
        compound = f"{left}-{right}"
        if compound.lower() in hyphenated or not right[0].islower() or left[-1].isdigit():
            return compound
        return left + right

    return collapse_spaces(_LINE_HYPHEN.sub(repair, text).replace("\n", " "))


def collapse_spaces(text: str) -> str:
    return re.sub(r"[ \t\f\v\n]+", " ", text).strip()


def clean_preformatted(text: str) -> str:
    """Code and tables keep their line structure and indentation."""
    lines = [line.rstrip() for line in text.expandtabs(4).split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip("\n")


def find_running_lines(edges_per_page: Sequence[Sequence[str]], min_pages: int = 3) -> set[str]:
    """Detect running headers and footers.

    ``edges_per_page`` holds the text found in the top and bottom margins of each page. Digits
    are masked so "Page 3 of 9" and "Page 4 of 9" count as the same line. A line is boilerplate
    when it appears on more than half of the pages.
    """
    if len(edges_per_page) < min_pages:
        return set()
    counts: Counter[str] = Counter()
    for edges in edges_per_page:
        counts.update({mask_digits(edge) for edge in edges if edge.strip()})
    return {
        line
        for line, count in counts.items()
        if count >= min_pages and count * 2 > len(edges_per_page)
    }


def mask_digits(text: str) -> str:
    return re.sub(r"\d+", "#", collapse_spaces(text)).lower()
