"""Checks citations while the answer is still streaming.

A language model can write "[Source 9]" when it was given five sources, or attach the wrong page
to a real one. Every bracket is therefore held back until it is complete, then either rewritten
from the retrieved passage's own metadata or removed. What reaches the user can only point to a
passage that was really retrieved.

Models do not keep to one form: they write ranges, other brackets, or the word for "source" in
the language of the answer. Whatever a reader would take for a citation is checked.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from app.generation.context import Source

_MAX_BRACKET = 120
_MAX_RANGE = 50
_WORDS = (
    "sources", "source", "src", "quellen", "quelle", "fuentes", "fuente", "fontes", "fonte",
    "fonti", "bronnen", "bron", "источники", "источник", "المصادر", "المصدر", "مصادر", "مصدر",
)  # fmt: skip
_WORD = rf"(?:{'|'.join(_WORDS)})"
_PAIRS = {"[": "]", "【": "】", "(": ")"}
_NAMED = re.compile(rf"\b{_WORD}\b\s*(?:n[o°]\.?|nr\.?|#)?\s*\d", re.IGNORECASE)
_NAMED_START = re.compile(rf"^\s*{_WORD}\b", re.IGNORECASE)
_SEPARATOR = re.compile(r"\s*(?:[,;،؛&+]|\b(?:and|et|und|y|e|en)\b|\bو)\s*", re.IGNORECASE)
_BARE = re.compile(r"^\s*\d+(?:\s*[,;،؛–—-]\s*\d+)*\s*$")
_NUMBER = re.compile(
    rf"^\s*(?:{_WORD}\s*)?(?:n[o°]\.?|nr\.?|#)?\s*(\d+)(?:\s*[–—-]\s*(\d+))?", re.IGNORECASE
)


class CitationFilter:
    def __init__(self, sources: Sequence[Source]) -> None:
        self._sources = {source.number: source for source in sources}
        self._held = ""  # whitespace, or whitespace followed by an unfinished bracket
        self._open = ""  # the bracket that is being held, if any
        self._last = ""  # last character sent, to tell "text [1]" from "array[1]"
        self.cited: list[int] = []
        self.removed = 0

    def feed(self, text: str) -> str:
        output: list[str] = []
        for char in text:
            if self._open:
                output.append(self._continue(char))
            elif char in _PAIRS:
                self._held += char
                self._open = char
            elif char.isspace():
                self._held += char
            else:
                output.append(self._emit(self._held + char))
                self._held = ""
        return "".join(output)

    def finish(self) -> str:
        """Flush what is left. An unfinished "[Source 1" is dropped, not shown."""
        held, opened = self._held, self._open
        self._held = self._open = ""
        if opened and _NAMED_START.match(held.partition(opened)[2]):
            self.removed += 1
            return ""
        return self._emit(held)

    def _continue(self, char: str) -> str:
        """One more character inside a bracket."""
        if char == _PAIRS[self._open]:
            self._held += char
            return self._resolve()
        # "[Source 1 (page 2)]" is one citation, so a round bracket does not interrupt it.
        if char == "\n" or char in "[【" or (char == "(" and self._open == "("):
            # Not a citation after all. A new bracket starts the search again.
            before = self._held + (char if char == "\n" else "")
            self._held = self._open = "" if char == "\n" else char
            return self._emit(before)
        self._held += char
        inner = self._held.partition(self._open)[2]
        # Round brackets are common in ordinary text, which must not wait for the closing one.
        ordinary = self._open == "(" and not _may_name_a_source(inner)
        if ordinary or len(self._held) > _MAX_BRACKET:
            text, self._held, self._open = self._held, "", ""
            return self._emit(text)
        return ""

    def _resolve(self) -> str:
        held, opened = self._held, self._open
        self._held = self._open = ""
        space, _, rest = held.partition(opened)
        inner = rest[:-1]
        named = bool(_NAMED.search(inner) or _NAMED_START.match(inner))
        # "values[3]" is code; "as stated [3]" is a citation. "(3)" is usually a list or a year.
        in_text = bool(space) or not self._last.isalnum()
        bare = opened == "[" and bool(_BARE.match(inner)) and in_text
        # Some models write 【1†L3-L5】; these brackets have no other use in the languages covered.
        bare = bare or (opened == "【" and inner.lstrip()[:1].isdigit())
        if not named and not bare:
            return self._emit(held)

        numbers = _numbers(inner)
        if bare and 0 in numbers:
            return self._emit(held)  # "[0-9]" is a pattern; sources start at 1
        valid = [n for n in numbers if n in self._sources]
        self.removed += len(numbers) - len(valid) if numbers else 1
        if not valid:
            return ""
        for number in valid:
            if number not in self.cited:
                self.cited.append(number)
        return self._emit(space + "".join(self._sources[n].label for n in valid))

    def _emit(self, text: str) -> str:
        if text:
            self._last = text[-1]
        return text


def _numbers(inner: str) -> list[int]:
    """Source numbers in order. Parts such as "Page 4" are skipped: the page shown to the reader
    comes from the passage, never from the model."""
    numbers: list[int] = []
    for part in _SEPARATOR.split(inner):
        if match := _NUMBER.match(part):
            first = int(match[1])
            last = int(match[2] or first)
            numbers.extend(range(first, last + 1) if 0 <= last - first <= _MAX_RANGE else [first])
    return list(dict.fromkeys(numbers))


def _may_name_a_source(inner: str) -> bool:
    text = inner.lstrip().lower()
    return any(word.startswith(text) or re.match(rf"{word}\b", text) for word in _WORDS)
