"""Expected values are worked out by hand from the definitions."""

import math

import pytest

from app.evaluation.metrics import (
    context_precision,
    context_recall,
    hit_rate_at_k,
    mean,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)
from app.evaluation.statistics import paired_bootstrap, summarize_latency

RANKING = ["x", "a", "y", "b", "z"]
RELEVANT = {"a", "b", "c"}


@pytest.mark.parametrize(("k", "expected"), [(1, 0), (2, 1 / 3), (4, 2 / 3), (10, 2 / 3)])
def test_recall(k: int, expected: float) -> None:
    assert recall_at_k(RANKING, RELEVANT, k) == pytest.approx(expected)


@pytest.mark.parametrize(("k", "expected"), [(1, 0), (2, 1 / 2), (4, 2 / 4), (10, 2 / 10)])
def test_precision_always_divides_by_k(k: int, expected: float) -> None:
    assert precision_at_k(RANKING, RELEVANT, k) == pytest.approx(expected)


def test_hit_rate() -> None:
    assert hit_rate_at_k(RANKING, RELEVANT, 1) == 0
    assert hit_rate_at_k(RANKING, RELEVANT, 2) == 1


def test_reciprocal_rank() -> None:
    assert reciprocal_rank(RANKING, RELEVANT) == 1 / 2
    assert reciprocal_rank(RANKING, {"b"}) == 1 / 4
    assert reciprocal_rank(RANKING, {"b"}, k=3) == 0
    assert reciprocal_rank([], {"b"}) == 0


def test_ndcg() -> None:
    gain = 1 / math.log2(3) + 1 / math.log2(5)
    ideal = 1 + 1 / math.log2(3) + 1 / math.log2(4)
    assert ndcg_at_k(RANKING, RELEVANT, 5) == pytest.approx(gain / ideal)
    assert ndcg_at_k(["a", "b", "c"], RELEVANT, 3) == pytest.approx(1)
    # With more relevant chunks than positions, a full page of relevant results is still perfect.
    assert ndcg_at_k(["a"], RELEVANT, 1) == 1


def test_context_precision() -> None:
    assert context_precision(RANKING, RELEVANT, 5) == pytest.approx((1 / 2 + 2 / 4) / 2)
    assert context_precision(["a", "b", "x"], RELEVANT, 3) == 1
    assert context_precision(["x"], RELEVANT, 3) == 0


def test_context_recall_counts_evidence_not_chunks() -> None:
    evidence = [{"a", "b"}, {"c"}]  # a and b both contain the first quote
    assert context_recall(["a", "b"], evidence, 2) == 1 / 2
    assert context_recall(["b", "c"], evidence, 2) == 1


def test_duplicates_count_once() -> None:
    assert recall_at_k(["a", "a", "b"], {"a", "b"}, 2) == 1
    assert precision_at_k(["a", "a"], {"a"}, 2) == 1 / 2


def test_undefined_cases_raise_instead_of_returning_a_number() -> None:
    for metric in (recall_at_k, precision_at_k, hit_rate_at_k, ndcg_at_k, context_precision):
        with pytest.raises(ValueError):
            metric(["a"], set(), 1)
        with pytest.raises(ValueError):
            metric(["a"], {"a"}, 0)
    with pytest.raises(ValueError):
        context_recall(["a"], [], 1)
    with pytest.raises(ValueError):
        mean([])


def test_latency_summary() -> None:
    summary = summarize_latency([10, 20, 30, 40])
    assert summary["mean"] == 25
    assert summary["p50"] == 25
    assert summary["std"] == pytest.approx(12.909944)
    assert summary["samples"] == 4
    assert summarize_latency([5])["std"] == 0


def test_bootstrap_is_reproducible_and_sensible() -> None:
    better = paired_bootstrap([1.0] * 20, [0.0] * 20)
    assert (better["difference"], better["low"], better["high"]) == (1, 1, 1)
    noisy = ([1, 0, 1, 0, 1, 0], [0, 1, 0, 1, 0, 1])
    assert paired_bootstrap(*noisy) == paired_bootstrap(*noisy)
    assert paired_bootstrap(*noisy)["low"] < 0 < paired_bootstrap(*noisy)["high"]
