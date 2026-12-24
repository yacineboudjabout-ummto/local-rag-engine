"""Reciprocal Rank Fusion (Cormack, Clarke and Büttcher, SIGIR 2009)."""

from __future__ import annotations

from collections.abc import Hashable, Sequence
from typing import TypeVar

T = TypeVar("T", bound=Hashable)


def reciprocal_rank_fusion(
    rankings: Sequence[Sequence[T]], *, k: int = 60, weights: Sequence[float] | None = None
) -> list[tuple[T, float]]:
    """Merge ranked lists into one.

    ``score(d) = sum over lists i of  weight_i / (k + rank_i(d))``, with ranks starting at 1 and
    no contribution from lists that do not contain ``d``.

    Only positions are used. Cosine similarities and BM25 scores live on different, query
    dependent scales, so adding or averaging them would let one retriever dominate by accident.
    A larger ``k`` flattens the advantage of the very top ranks.
    """
    if k < 1:
        raise ValueError("k must be at least 1")
    if weights is None:
        weights = [1.0] * len(rankings)
    if len(weights) != len(rankings):
        raise ValueError("one weight is needed per ranking")
    if any(weight < 0 for weight in weights):
        raise ValueError("weights cannot be negative")

    scores: dict[T, float] = {}
    best_rank: dict[T, int] = {}
    for ranking, weight in zip(rankings, weights, strict=True):
        if weight == 0:
            continue
        seen: set[T] = set()
        for rank, item in enumerate(ranking, start=1):
            if item in seen:
                continue
            seen.add(item)
            scores[item] = scores.get(item, 0.0) + weight / (k + rank)
            best_rank[item] = min(best_rank.get(item, rank), rank)
    # sorted() is stable, so remaining ties keep the order of the first list that had the item.
    return sorted(scores.items(), key=lambda entry: (-entry[1], best_rank[entry[0]]))
