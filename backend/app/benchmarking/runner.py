"""Compares the four strategies on the same questions, corpus and parameters."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from app.benchmarking.environment import capture_environment
from app.core.model_registry import ModelRegistry
from app.evaluation.corpus import CorpusBuilder
from app.evaluation.dataset import LoadedDataset
from app.evaluation.scoring import average, average_by_category, ranking_depth, score_ranking
from app.evaluation.statistics import paired_bootstrap, summarize_latency
from app.models.retrieval import RetrievalParams, Strategy
from app.models.settings import RuntimeSettings

Progress = Callable[[float, str], None]

STRATEGIES = tuple(Strategy)
_SEARCH_STAGES = ("embed_query", "vector_search", "bm25", "fusion", "rerank")
_WARMUP_QUESTIONS = 3
_COMPARED_METRICS = ("recall@1", "recall@5", "mrr", "ndcg@10")


class BenchmarkRunner:
    def __init__(self, corpora: CorpusBuilder, models: ModelRegistry) -> None:
        self._corpora = corpora
        self._models = models

    def run(
        self, loaded: LoadedDataset, settings: RuntimeSettings, repeats: int, progress: Progress
    ) -> dict[str, Any]:
        """Blocking. Quality comes from the first pass; every pass contributes latency."""
        progress(0.01, "Indexing the dataset")
        corpus = self._corpora.build(loaded, settings)
        k_values = sorted({1, 3, 5, 10, *settings.evaluation.k_values})
        saved = RetrievalParams(**settings.retrieval.model_dump(exclude={"strategy"}))
        depth = ranking_depth(k_values, saved.final_top_k)
        params = saved.model_copy(
            update={
                "final_top_k": depth,
                "rerank_candidates": max(saved.rerank_candidates, depth),
            }
        )

        def search(question: str, strategy: Strategy) -> Any:
            # The query cache would let whichever strategy runs second skip the embedding.
            return corpus.engine.search(
                question,
                strategy,
                params,
                reranker_model=settings.reranker.model,
                rerank_batch_size=settings.reranker.batch_size,
                use_cache=False,
            )

        progress(0.1, "Warming up")
        for labeled in corpus.questions[:_WARMUP_QUESTIONS]:
            for strategy in STRATEGIES:
                search(labeled.question.question, strategy)

        rankings: dict[Strategy, list[list[str]]] = {s: [] for s in STRATEGIES}
        timings: dict[Strategy, list[dict[str, float]]] = {s: [] for s in STRATEGIES}
        totals: dict[Strategy, list[float]] = {s: [] for s in STRATEGIES}
        unstable = 0
        steps = repeats * len(corpus.questions)
        for step in range(steps):
            repeat, position = divmod(step, len(corpus.questions))
            question = corpus.questions[position].question.question
            # Rotate the order so no strategy always runs first or right after another one.
            shift = step % len(STRATEGIES)
            for strategy in STRATEGIES[shift:] + STRATEGIES[:shift]:
                response = search(question, strategy)
                timings[strategy].append(response.timings_ms)
                totals[strategy].append(response.total_ms)
                ranking = [hit.chunk_id for hit in response.hits]
                if repeat == 0:
                    rankings[strategy].append(ranking)
                elif ranking != rankings[strategy][position]:
                    unstable += 1
            progress(0.12 + 0.86 * (step + 1) / steps, f"Pass {repeat + 1} of {repeats}")

        scores = {
            strategy: [
                score_ranking(ranking, labeled, k_values, saved.final_top_k)
                for ranking, labeled in zip(rankings[strategy], corpus.questions, strict=True)
            ]
            for strategy in STRATEGIES
        }
        baseline = scores[Strategy.DENSE]
        return {
            "strategies": {
                strategy.value: {
                    "metrics": average(scores[strategy]),
                    "by_category": average_by_category(corpus.questions, scores[strategy]),
                    "latency_ms": _latency(timings[strategy], totals[strategy]),
                    "versus_dense": None
                    if strategy is Strategy.DENSE
                    else {
                        metric: paired_bootstrap(
                            [row[metric] for row in scores[strategy]],
                            [row[metric] for row in baseline],
                        )
                        for metric in _COMPARED_METRICS
                    },
                }
                for strategy in STRATEGIES
            },
            "corpus": {
                "documents": corpus.document_count,
                "chunks": corpus.chunk_count,
                "questions": len(corpus.questions),
                "fingerprint": loaded.fingerprint,
            },
            "protocol": {
                "repeats": repeats,
                "warmup_questions": min(_WARMUP_QUESTIONS, len(corpus.questions)),
                "query_cache": False,
                "k_values": k_values,
                "context_k": saved.final_top_k,
                "rankings_changed_between_repeats": unstable,
            },
            "params": params.model_dump(),
            "models": {
                "embedding": corpus.embedding_model,
                "reranker": settings.reranker.model,
            },
            "environment": capture_environment(self._models.device),
            "questions": [
                {
                    "id": labeled.question.id,
                    "question": labeled.question.question,
                    "category": labeled.question.category,
                    "relevant_chunks": sorted(labeled.relevant),
                    "strategies": {
                        strategy.value: {
                            "retrieved_chunks": rankings[strategy][position],
                            "metrics": scores[strategy][position],
                        }
                        for strategy in STRATEGIES
                    },
                }
                for position, labeled in enumerate(corpus.questions)
            ],
        }


def _latency(timings: list[dict[str, float]], totals: list[float]) -> dict[str, Any]:
    """``retrieval`` is the search work itself. ``total`` adds query preprocessing and loading
    the passages. Neither includes answer generation, which no strategy here performs."""
    stages = [name for name in ("preprocess", *_SEARCH_STAGES, "load_chunks") if name in timings[0]]
    summary: dict[str, Any] = {
        name: summarize_latency([sample.get(name, 0.0) for sample in timings]) for name in stages
    }
    summary["retrieval"] = summarize_latency(
        [sum(sample.get(name, 0.0) for name in _SEARCH_STAGES) for sample in timings]
    )
    summary["total"] = summarize_latency(totals)
    return summary
