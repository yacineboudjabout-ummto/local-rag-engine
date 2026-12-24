"""Checks citations while the answer is still streaming.

A language model can write "[Source 9]" when it was given five sources, or attach the wrong page
to a real one. Every bracket is therefore held back until it is complete, then either rewritten
from the retrieved passage's own metadata or removed. What reaches the user can only point to a
passage that was really retrieved.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from app.generation.context import Source

_MAX_BRACKET = 120
_PAGES = re.compile(r"\b(?:pages?|pp?\.?)\s*\d+(?:\s*[-–]\s*\d+)?", re.IGNORECASE)
_NAMED = re.compile(r"^\s*(?:sources?|src)\b", re.IGNORECASE)
_BARE = re.compile(r"^\s*\d+(?:\s*[,;]\s*\d+)*\s*$")
_NUMBER = re.compile(r"\d+")


class CitationFilter:
    def __init__(self, sources: Sequence[Source]) -> None:
        self._sources = {source.number: source for source in sources}
        self._held = ""  # whitespace, or whitespace followed by an unfinished bracket
        self._last = ""  # last character sent, to tell "text [1]" from "array[1]"
        self.cited: list[int] = []
        self.removed = 0

    def feed(self, text: str) -> str:
        output: list[str] = []
        for char in text:
            if "[" in self._held:
                self._held += char
                if char == "]":
                    output.append(self._resolve())
                elif char in "\n[" or len(self._held) > _MAX_BRACKET:
                    # Not a citation after all. A new "[" starts the search again.
                    keep = "[" if char == "[" else ""
                    output.append(self._emit(self._held[: len(self._held) - len(keep)]))
                    self._held = keep
            elif char == "[" or char.isspace():
                self._held += char
            else:
                output.append(self._emit(self._held + char))
                self._held = ""
        return "".join(output)

    def finish(self) -> str:
        """Flush what is left. An unfinished "[Source 1" is dropped, not shown."""
        held, self._held = self._held, ""
        start = held.find("[")
        if start >= 0 and _NAMED.match(held[start + 1 :]):
            self.removed += 1
            return ""
        return self._emit(held)

    def _resolve(self) -> str:
        held, self._held = self._held, ""
        space, _, rest = held.partition("[")
        inner = rest[:-1]
        named = bool(_NAMED.match(inner))
        # "values[3]" is code; "as stated [3]" is a citation.
        bare = bool(_BARE.match(inner)) and not (not space and self._last.isalnum())
        if not named and not bare:
            return self._emit(held)

        numbers = [int(n) for n in _NUMBER.findall(_PAGES.sub("", inner))]
        valid = [n for n in dict.fromkeys(numbers) if n in self._sources]
        self.removed += len(set(numbers) - set(valid)) if numbers else 1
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
