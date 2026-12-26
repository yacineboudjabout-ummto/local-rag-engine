"""Rankings of every retriever on a question set, computed once and kept in the cache."""

from __future__ import annotations

import hashlib
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from sets import CACHE, Question, QuestionSet

from app.core.model_registry import ModelRegistry
from app.evaluation.statistics import paired_bootstrap
from app.retrieval.bm25 import PostingsBM25
from app.retrieval.text import preprocess_query, tokenize

DEPTH = 100
Ranking = list[tuple[int, float]]
Tokenizer = Callable[[str], list[str]]
models = ModelRegistry(device="cpu")


def _stored(kind: str, key: str, compute: Callable[[], NDArray]) -> NDArray:
    path = CACHE / f"{kind}-{hashlib.sha256(key.encode()).hexdigest()[:16]}.npy"
    if not path.exists():
        np.save(path, compute())
    return np.load(path)


def dense(data: QuestionSet, questions: Sequence[Question], model: str) -> list[Ranking]:
    key = f"{model}|{data.name}|{len(data.passages)}"
    passages = _stored(
        "passages", key, lambda: models.embedder(model).embed_documents(data.passages, 16)
    )

    def embed() -> NDArray:
        embedder = models.embedder(model)
        return np.stack([embedder.embed_query(preprocess_query(q.text).text) for q in questions])

    ids = hashlib.sha256(" ".join(q.id for q in questions).encode()).hexdigest()
    scores = _stored("queries", f"{key}|{ids}", embed) @ passages.T
    best = np.argsort(-scores, axis=1, kind="stable")[:, :DEPTH]
    return [
        [(int(i), float(row[i])) for i in order] for row, order in zip(scores, best, strict=True)
    ]


@dataclass(slots=True)
class Keywords:
    """BM25 with the engine's own index, and what an adaptive fusion may look at."""

    index: PostingsBM25
    tokenizer: Tokenizer

    @classmethod
    def build(cls, passages: Sequence[str], tokenizer: Tokenizer = tokenize) -> Keywords:
        return cls(PostingsBM25([tokenizer(text) for text in passages]), tokenizer)

    def tokens(self, text: str) -> list[str]:
        return list(dict.fromkeys(self.tokenizer(text)))

    def search(self, text: str) -> Ranking:
        tokens = self.tokens(text)
        rows = self.index.matching(tokens)
        scores = self.index.get_scores(tokens)[rows]
        order = np.lexsort((rows, -scores))[:DEPTH]
        return [(int(rows[i]), float(scores[i])) for i in order]


def metrics(ranking: Sequence[int], relevant: frozenset[int]) -> dict[str, float]:
    hits = [item in relevant for item in ranking[:10]]
    gain = sum(hit / np.log2(rank + 1) for rank, hit in enumerate(hits, 1))
    ideal = sum(1 / np.log2(rank + 1) for rank in range(1, min(len(relevant), 10) + 1))
    return {
        "mrr@10": next((1 / rank for rank, hit in enumerate(hits, 1) if hit), 0.0),
        "ndcg@10": float(gain / ideal),
        "recall@5": sum(hits[:5]) / len(relevant),
        "recall@10": sum(hits) / len(relevant),
    }


Scores = dict[str, list[float]]


def evaluate(rankings: Sequence[Ranking], questions: Sequence[Question]) -> Scores:
    rows = [
        metrics([item for item, _ in ranking], question.relevant)
        for ranking, question in zip(rankings, questions, strict=True)
    ]
    return {name: [row[name] for row in rows] for name in rows[0]}


def mean(scores: Scores) -> dict[str, float]:
    return {name: round(float(np.mean(values)), 4) for name, values in scores.items()}


def versus(treatment: Scores, baseline: Scores) -> dict[str, list[float]]:
    result = {}
    for name in treatment:
        interval = paired_bootstrap(treatment[name], baseline[name], resamples=4000)
        result[name] = [round(interval[part], 4) for part in ("difference", "low", "high")]
    return result
