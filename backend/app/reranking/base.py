"""Reranking interface."""

from __future__ import annotations

from typing import Protocol


class Reranker(Protocol):
    @property
    def model_name(self) -> str: ...

    def score(self, query: str, passages: list[str], batch_size: int = 8) -> list[float]:
        """Relevance of each passage to the query. Higher is better; the scale is the model's."""
        ...
