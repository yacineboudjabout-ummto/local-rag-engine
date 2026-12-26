"""What the multilingual models change for Arabic, French, mixed and English questions.

Nothing is tuned here, so only the reporting half is used. Reranking is slow and is measured on the
first questions of it, with --rerank. Names of sets on the command line; all of them without any.
"""

# ruff: noqa: E501
from __future__ import annotations

import sys
import time

import numpy as np
from fusion import rrf
from rankings import Keywords, Ranking, dense, evaluate, mean, models, versus
from sets import Question, load

from app.retrieval.text import preprocess_query

STACKS = {
    "english": ("BAAI/bge-small-en-v1.5", "cross-encoder/ms-marco-MiniLM-L6-v2"),
    "multilingual": (
        "intfloat/multilingual-e5-small",
        "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1",
    ),
}
MOST = 600  # questions for retrieval
RERANKED = 80
SETS = ("xquad-ar", "xquad-ar-en", "piaf-fr", "scifact")


def rerank(name: str, passages: list[str], questions: list[Question], merged: list[Ranking]):
    model, result, spent = models.reranker(name), [], []
    for question, ranking in zip(questions, merged, strict=True):
        ids = [i for i, _ in ranking[:20]]
        started = time.perf_counter()
        scores = model.score(preprocess_query(question.text).text, [passages[i] for i in ids], 8)
        spent.append((time.perf_counter() - started) * 1000)
        result.append(sorted(zip(ids, scores, strict=True), key=lambda e: -e[1]))
    return result, float(np.median(spent))


def main() -> None:
    names = [name for name in sys.argv[1:] if name != "--rerank"] or SETS
    for name in names:
        data = load(name)
        questions = data.report[: RERANKED if "--rerank" in sys.argv else MOST]
        index = Keywords.build(data.passages)
        keywords = [index.search(q.text) for q in questions]
        print(f"\n{name}: {len(data.passages)} passages, {len(questions)} questions", flush=True)
        scores = {"bm25": evaluate(keywords, questions)}
        parts = ["dense", "hybrid"]
        for stack, (embedder, reranker) in STACKS.items():
            vectors = dense(data, questions, embedder)
            merged = [rrf(a, b, 1.0) for a, b in zip(vectors, keywords, strict=True)]
            scores[f"{stack} dense"] = evaluate(vectors, questions)
            scores[f"{stack} hybrid"] = evaluate(merged, questions)
            if "--rerank" in sys.argv:
                best, spent = rerank(reranker, data.passages, questions, merged)
                scores[f"{stack} reranked"] = evaluate(best, questions)
                print(f"{stack} reranking: {spent:.0f} ms", flush=True)
                parts = ["reranked"]
        for key, value in scores.items():
            print(f"{key:24}", mean(value))
        for part in parts:
            print(f"multilingual - english, {part}:", versus(scores[f"multilingual {part}"], scores[f"english {part}"]), flush=True)  # fmt: skip


if __name__ == "__main__":
    main()
