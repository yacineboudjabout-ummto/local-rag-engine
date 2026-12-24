"""Scores one ranking and averages scores over questions."""

from __future__ import annotations

from collections.abc import Sequence

from app.evaluation import metrics
from app.evaluation.corpus import LabeledQuestion

RANKING_DEPTH = 10  # MRR and NDCG are cut off here


def score_ranking(
    ranking: Sequence[str], labeled: LabeledQuestion, k_values: Sequence[int], context_k: int
) -> dict[str, float]:
    relevant = labeled.relevant
    scores: dict[str, float] = {}
    for k in k_values:
        scores[f"recall@{k}"] = metrics.recall_at_k(ranking, relevant, k)
        scores[f"precision@{k}"] = metrics.precision_at_k(ranking, relevant, k)
        scores[f"hit_rate@{k}"] = metrics.hit_rate_at_k(ranking, relevant, k)
    scores["mrr"] = metrics.reciprocal_rank(ranking, relevant, RANKING_DEPTH)
    scores[f"ndcg@{RANKING_DEPTH}"] = metrics.ndcg_at_k(ranking, relevant, RANKING_DEPTH)
    scores["context_precision"] = metrics.context_precision(ranking, relevant, context_k)
    scores["context_recall"] = metrics.context_recall(ranking, labeled.evidence, context_k)
    return scores


def average(rows: Sequence[dict[str, float]]) -> dict[str, float]:
    return {name: metrics.mean([row[name] for row in rows]) for name in rows[0]}


def average_by_category(
    questions: Sequence[LabeledQuestion], rows: Sequence[dict[str, float]]
) -> dict[str, dict[str, float]]:
    groups: dict[str, list[dict[str, float]]] = {}
    for labeled, row in zip(questions, rows, strict=True):
        groups.setdefault(labeled.question.category, []).append(row)
    return {
        category: {**average(group), "questions": len(group)}
        for category, group in sorted(groups.items())
    }


def ranking_depth(k_values: Sequence[int], context_k: int) -> int:
    return max(*k_values, context_k, RANKING_DEPTH)
