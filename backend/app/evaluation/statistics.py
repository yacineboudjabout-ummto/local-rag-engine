"""Latency summaries and significance of metric differences."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TypedDict

import numpy as np


class LatencySummary(TypedDict):
    mean: float
    std: float
    p50: float
    p95: float
    samples: int


class Interval(TypedDict):
    difference: float
    low: float
    high: float


def summarize_latency(samples: Sequence[float]) -> LatencySummary:
    values = np.asarray(samples, dtype=np.float64)
    return {
        "mean": float(values.mean()),
        "std": float(values.std(ddof=1)) if len(values) > 1 else 0.0,
        "p50": float(np.percentile(values, 50)),
        "p95": float(np.percentile(values, 95)),
        "samples": len(values),
    }


def paired_bootstrap(
    treatment: Sequence[float], baseline: Sequence[float], *, resamples: int = 10_000
) -> Interval:
    """Mean per-question difference with a 95% percentile bootstrap interval.

    Questions are resampled as pairs because both systems answered the same ones. The seed is
    fixed, so the same scores always give the same interval. If the interval contains 0, the
    dataset is too small to say which system is better.
    """
    differences = np.asarray(treatment, dtype=np.float64) - np.asarray(baseline, dtype=np.float64)
    if differences.size == 0:
        raise ValueError("no questions to compare")
    generator = np.random.default_rng(seed=20240607)
    picks = generator.integers(0, differences.size, size=(resamples, differences.size))
    means = differences[picks].mean(axis=1)
    low, high = np.percentile(means, [2.5, 97.5])
    return {"difference": float(differences.mean()), "low": float(low), "high": float(high)}
