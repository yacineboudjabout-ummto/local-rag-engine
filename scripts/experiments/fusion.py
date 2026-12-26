"""Can the fusion of dense and keyword search be better than plain RRF?

Every variant is tuned on SciFact "train". The best one is then reported on SciFact "test".
"""

# ruff: noqa: E501, B023
from __future__ import annotations

import json
import re

import numpy as np
from rankings import Keywords, Ranking, dense, evaluate, mean, versus
from sets import Question, load

from app.retrieval.fusion import reciprocal_rank_fusion

MODEL = "BAAI/bge-small-en-v1.5"
_CODE = re.compile(r"\d|\w[_/@]\w|[A-Z]{2,}")


def rrf(a: Ranking, b: Ranking, weight: float) -> Ranking:
    lists = [[i for i, _ in a[:30]], [i for i, _ in b[:30]]]
    return reciprocal_rank_fusion(lists, k=60, weights=[1.0, weight])


def convex(a: Ranking, b: Ranking, share: float) -> Ranking:
    """Scores scaled to 0..1 within the question and averaged."""
    scores: dict[int, float] = {}
    for ranking, weight in ((a[:30], 1 - share), (b[:30], share)):
        if not ranking:
            continue
        low, high = ranking[-1][1], ranking[0][1]
        for item, score in ranking:
            scaled = (score - low) / (high - low) if high > low else 1.0
            scores[item] = scores.get(item, 0.0) + weight * scaled
    return sorted(scores.items(), key=lambda entry: -entry[1])


def coverage(keywords: Keywords, text: str, best: Ranking) -> float:
    """Share of the question's weight in rare words that the best keyword hit contains."""
    tokens = keywords.tokens(text)
    rarest = max(keywords.index.idf.values())
    weights = {t: keywords.index.idf.get(t, rarest) for t in tokens}
    if not best or not weights:
        return 0.0
    has = {t for t in tokens if t in keywords.index._postings
           and best[0][0] in keywords.index._postings[t][0]}  # fmt: skip
    return float(sum(weights[t] for t in has) / sum(weights.values()))


def main() -> None:
    data = load("scifact")
    keywords = Keywords.build(data.passages)

    def inputs(questions: list[Question]):
        a = dense(data, questions, MODEL)
        b = [keywords.search(q.text) for q in questions]
        share = [coverage(keywords, q.text, r) for q, r in zip(questions, b, strict=True)]
        return a, b, share

    variants = {
        "dense": lambda a, b, c, q: a,
        "bm25": lambda a, b, c, q: b,
        "rrf 1:1": lambda a, b, c, q: rrf(a, b, 1.0),
        **{f"rrf 1:{w}": (lambda w: lambda a, b, c, q: rrf(a, b, w))(w) for w in (0.3, 0.5, 0.7, 1.5)},
        **{f"convex {s}": (lambda s: lambda a, b, c, q: convex(a, b, s))(s) for s in (0.2, 0.3, 0.4, 0.5)},
        **{f"coverage^{p}": (lambda p: lambda a, b, c, q: rrf(a, b, c**p))(p) for p in (0.5, 1, 2, 3)},
        **{f"codes, else {w}": (lambda w: lambda a, b, c, q: rrf(a, b, 1.0 if _CODE.search(q.text) else w))(w) for w in (0.3, 0.5, 0.7)},
        **{f"convex*coverage {s}": (lambda s: lambda a, b, c, q: convex(a, b, s * c))(s) for s in (0.5, 0.7, 0.9)},
    }  # fmt: skip

    def score(questions: list[Question], names: list[str]):
        a, b, c = inputs(questions)
        print("coverage", np.percentile(c, [10, 50, 90]).round(2))
        return {
            n: evaluate(
                [variants[n](*row) for row in zip(a, b, c, questions, strict=True)], questions
            )
            for n in names
        }

    tuned = score(data.tune, list(variants))
    for name, scores in tuned.items():
        print(f"{name:24}", mean(scores), "vs rrf", versus(scores, tuned["rrf 1:1"])["mrr@10"])
    families = {
        "weight": "rrf 1:0",
        "convex": "convex 0",
        "coverage": "coverage^",
        "codes": "codes",
        "both": "convex*",
    }
    chosen = [
        max((n for n in tuned if n.startswith(p)), key=lambda n: np.mean(tuned[n]["mrr@10"]))
        for p in families.values()
    ]
    report = score(data.report, ["dense", "bm25", "rrf 1:1", *chosen])
    result = {
        name: {**mean(scores), "versus_rrf": versus(scores, report["rrf 1:1"])}
        for name, scores in report.items()
    }
    print("\nREPORT")
    for name, row in result.items():
        print(
            f"{name:24}",
            {k: v for k, v in row.items() if k != "versus_rrf"},
            row["versus_rrf"]["mrr@10"],
        )
    print(json.dumps(result))


if __name__ == "__main__":
    main()
