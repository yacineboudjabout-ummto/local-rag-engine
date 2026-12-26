"""Below which score a reranker says that a passage has nothing to do with the question.

Every reranker has its own scale, so a limit is only valid for the model it was measured with.
The measurement is described in docs/evaluation.md.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True, frozen=True)
class _Measured:
    limit: float
    languages: frozenset[str]


_MEASURED = {
    "cross-encoder/ms-marco-MiniLM-L6-v2": _Measured(-10.5, frozenset({"en"})),
}


def relevance_limit(model: str, saved: float | None, language: str | None) -> float | None:
    """``saved`` is the user's own number and always wins. Otherwise the measured one is used, if
    there is one and the reranker understands the question; an English model gives every French
    question a low score, and declining those would be wrong."""
    if saved is not None:
        return saved
    measured = _MEASURED.get(model)
    if measured is None or (language is not None and language not in measured.languages):
        return None
    return measured.limit
