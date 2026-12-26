"""Is it better to give the language model the neighbours of a hit, or simply more hits?

48 English Wikipedia articles from XQuAD are split by the application's own chunker. A context
counts as complete when it contains the passage with the answer. Every way of building it may use
the same number of tokens, because space is what both compete for.
"""

# ruff: noqa: E501
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

import numpy as np
from fusion import MODEL, rrf
from rankings import Keywords, dense, models
from sets import Question, QuestionSet, _cached

from app.evaluation.statistics import paired_bootstrap
from app.ingestion.extractors import get_extractor
from app.ingestion.pipeline import split
from app.models.settings import ChunkingSettings
from app.retrieval.text import preprocess_query

_URL = "https://raw.githubusercontent.com/google-deepmind/xquad/master/xquad.en.json"
RERANKER = "cross-encoder/ms-marco-MiniLM-L6-v2"


def articles() -> tuple[QuestionSet, list[int], list[tuple[int, int]]]:
    """The set, the tokens of every chunk, and for every chunk (article, position)."""
    texts: list[str] = []
    tokens: list[int] = []
    places: list[tuple[int, int]] = []
    halves: tuple[list[Question], list[Question]] = ([], [])
    embedder = models.embedder(MODEL)
    with tempfile.TemporaryDirectory() as folder:
        for number, article in enumerate(json.loads(_cached("xquad.en.json", _URL))["data"]):
            path = Path(folder) / f"{number}.md"
            title = article["title"].replace("_", " ")
            body = "\n\n".join(p["context"].replace("\n", " ") for p in article["paragraphs"])
            path.write_text(f"# {title}\n\n{body}\n", encoding="utf-8")
            _, chunks = split(get_extractor("markdown").extract(path), embedder, ChunkingSettings())
            first = len(texts)
            texts += [f"{c.section}\n{c.text}" if c.section else c.text for c in chunks]
            tokens += [c.token_count for c in chunks]
            places += [(number, c.index) for c in chunks]
            for paragraph in article["paragraphs"]:
                for item in paragraph["qas"]:
                    answer = item["answers"][0]
                    start = answer["answer_start"]
                    # The words around the answer, so that a short one such as "two" is not found
                    # in the wrong place.
                    context = paragraph["context"].replace("\n", " ")
                    exact = context[max(0, start - 25) : start + len(answer["text"]) + 10].strip()
                    right = {
                        i for i in range(first, len(texts))
                        if exact in texts[i].replace("\n", " ")
                    } or {i for i in range(first, len(texts)) if answer["text"] in texts[i]}  # fmt: skip
                    if right:
                        question = Question(item["id"], item["question"], frozenset(right))
                        halves[number % 2].append(question)
    return QuestionSet("xquad-en-chunks", texts, *halves), tokens, places


def main() -> None:
    data, tokens, places = articles()
    at = {place: index for index, place in enumerate(places)}
    print(len(data.passages), "chunks,", len(data.tune), "and", len(data.report), "questions")
    keywords = Keywords.build(data.passages)
    for half in ("tune", "report"):
        questions = getattr(data, half)
        merged = [
            [i for i, _ in rrf(a, keywords.search(q.text), 1.0)][:20]
            for a, q in zip(dense(data, questions, MODEL), questions, strict=True)
        ]
        rankings = {"hybrid": merged}
        if "--rerank" in sys.argv:
            reranker = models.reranker(RERANKER)
            best = []
            for q, ranking in zip(questions, merged, strict=True):
                scores = reranker.score(
                    preprocess_query(q.text).text, [data.passages[i] for i in ranking], 8
                )
                best.append(
                    [i for _, i in sorted(zip(scores, ranking, strict=True), key=lambda e: -e[0])]
                )
            rankings["reranked"] = best

        def fill(order: list[int], budget: int) -> set[int]:
            used, room = set(), budget
            for i in order:
                if i in used:
                    continue
                if tokens[i] > room:
                    break
                used.add(i)
                room -= tokens[i]
            return used

        def neighbours(ranking: list[int]) -> list[int]:
            order = []
            for i in ranking:
                article, position = places[i]
                around = [(article, position + 1), (article, position - 1)]
                order += [i, *(at[p] for p in around if p in at)]
            return order

        for name, ranking in rankings.items():
            for budget in (600, 1100, 2000):
                more = [
                    bool(fill(r, budget) & q.relevant)
                    for r, q in zip(ranking, questions, strict=True)
                ]
                near = [
                    bool(fill(neighbours(r), budget) & q.relevant)
                    for r, q in zip(ranking, questions, strict=True)
                ]
                print(
                    f"{half:7}{name:9}{budget:5} tokens: more hits {np.mean(more):.3f}, neighbours {np.mean(near):.3f}",
                    {
                        k: round(v, 3)
                        for k, v in paired_bootstrap(near, more, resamples=4000).items()
                    },
                )


if __name__ == "__main__":
    main()
