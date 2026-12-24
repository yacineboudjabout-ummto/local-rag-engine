"""Ranking metrics with binary relevance.

Notation: ``R`` is the set of relevant chunk ids of a question, ``top_k`` the first k results.
A chunk listed twice counts once, at its first position. A question without relevant chunks
cannot be scored, so every function rejects an empty ``R`` instead of returning a number.
"""

from __future__ import annotations

import math
from collections.abc import Collection, Sequence


def _top(ranking: Sequence[str], k: int) -> list[str]:
    if k < 1:
        raise ValueError("k must be at least 1")
    return list(dict.fromkeys(ranking))[:k]


def _check(relevant: Collection[str]) -> set[str]:
    if not relevant:
        raise ValueError("a question needs at least one relevant chunk")
    return set(relevant)


def recall_at_k(ranking: Sequence[str], relevant: Collection[str], k: int) -> float:
    """|R ∩ top_k| / |R|. Cannot exceed k / |R|."""
    wanted = _check(relevant)
    return len(wanted.intersection(_top(ranking, k))) / len(wanted)


def precision_at_k(ranking: Sequence[str], relevant: Collection[str], k: int) -> float:
    """|R ∩ top_k| / k. The divisor stays k when fewer than k results were returned."""
    return len(_check(relevant).intersection(_top(ranking, k))) / k


def hit_rate_at_k(ranking: Sequence[str], relevant: Collection[str], k: int) -> float:
    """1 if any relevant chunk is in top_k, otherwise 0."""
    return float(not _check(relevant).isdisjoint(_top(ranking, k)))


def reciprocal_rank(
    ranking: Sequence[str], relevant: Collection[str], k: int | None = None
) -> float:
    """1 / rank of the first relevant result, 0 if there is none in top_k.
    The mean over all questions is MRR."""
    wanted = _check(relevant)
    for rank, item in enumerate(_top(ranking, k or max(1, len(ranking))), start=1):
        if item in wanted:
            return 1 / rank
    return 0.0


def ndcg_at_k(ranking: Sequence[str], relevant: Collection[str], k: int) -> float:
    """DCG@k / IDCG@k with DCG@k = sum of rel_i / log2(i + 1) over ranks i = 1..k.
    IDCG places min(|R|, k) relevant chunks first."""
    wanted = _check(relevant)
    gain = sum(
        1 / math.log2(rank + 1)
        for rank, item in enumerate(_top(ranking, k), start=1)
        if item in wanted
    )
    ideal = sum(1 / math.log2(rank + 1) for rank in range(1, min(len(wanted), k) + 1))
    return gain / ideal


def context_precision(ranking: Sequence[str], relevant: Collection[str], k: int) -> float:
    """Mean of Precision@i over the ranks i <= k that hold a relevant chunk, 0 if none do.
    Rewards putting relevant passages before irrelevant ones in the prompt."""
    wanted = _check(relevant)
    precisions = []
    found = 0
    for rank, item in enumerate(_top(ranking, k), start=1):
        if item in wanted:
            found += 1
            precisions.append(found / rank)
    return sum(precisions) / len(precisions) if precisions else 0.0


def context_recall(ranking: Sequence[str], evidence: Sequence[Collection[str]], k: int) -> float:
    """Share of the evidence passages covered by top_k.

    ``evidence`` lists, for each required passage, the chunks that contain it. Unlike Recall@k,
    overlapping chunks that repeat one passage count once, so 1.0 means the prompt holds
    everything the reference answer needs.
    """
    if not evidence:
        raise ValueError("a question needs at least one evidence passage")
    top = set(_top(ranking, k))
    return sum(not top.isdisjoint(_check(chunks)) for chunks in evidence) / len(evidence)


def mean(values: Sequence[float]) -> float:
    if not values:
        raise ValueError("mean of no values")
    return math.fsum(values) / len(values)
