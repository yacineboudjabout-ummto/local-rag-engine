"""Runs the four retrieval strategies over one corpus.

dense          query -> embedding -> FAISS
bm25           query -> tokens -> BM25
hybrid         both of the above -> Reciprocal Rank Fusion
hybrid_rerank  hybrid -> cross-encoder over the best candidates
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Literal

from app.core.model_registry import ModelProvider
from app.core.timing import StageTimer
from app.database.repositories import StoredChunk
from app.models.retrieval import (
    HitScores,
    RankedItem,
    RetrievalParams,
    SearchHit,
    SearchResponse,
    StageEvent,
    Strategy,
)
from app.retrieval.fusion import reciprocal_rank_fusion
from app.retrieval.index import CorpusIndex
from app.retrieval.text import ProcessedQuery, preprocess_query

Ranking = list[tuple[int, float]]
Observer = Callable[[StageEvent], None]


class _Trace:
    """Tells an observer about a stage when it is finished. Without one it does nothing, so
    benchmarks measure the search alone."""

    def __init__(self, timer: StageTimer, observer: Observer | None) -> None:
        self._timer = timer
        self._observer = observer

    def __call__(
        self, stage: Literal["dense", "bm25", "fused", "reranked"], ranking: Ranking
    ) -> None:
        if self._observer is not None:
            items = [RankedItem(key=key, score=score) for key, score in ranking]
            self._observer(
                StageEvent(stage=stage, ranking=items, elapsed_ms=self._timer.total_ms())
            )


class RetrievalEngine:
    def __init__(self, index: CorpusIndex, models: ModelProvider) -> None:
        self.index = index
        self._models = models

    def search(
        self,
        query: str,
        strategy: Strategy,
        params: RetrievalParams,
        *,
        reranker_model: str,
        rerank_batch_size: int = 8,
        use_cache: bool = True,
        allowed: Sequence[int] | None = None,
        observer: Observer | None = None,
    ) -> SearchResponse:
        """Blocking: call it from a worker thread. ``use_cache=False`` is for benchmarks, where
        a cached query embedding would hide the cost being measured. ``allowed`` limits the search
        to these passages; ``observer`` is called from the worker thread after every stage."""
        timer = StageTimer()
        with timer.stage("preprocess"):
            processed = preprocess_query(query)

        hits: list[SearchHit] = []
        size = len(self.index) if allowed is None else len(allowed)
        if size:
            hits = self._run(
                processed,
                strategy,
                params,
                timer,
                reranker_model,
                rerank_batch_size,
                use_cache,
                allowed,
                _Trace(timer, observer),
            )
        return SearchResponse(
            query=processed.text,
            strategy=strategy,
            params=params,
            hits=hits,
            timings_ms=timer.stages,
            total_ms=timer.total_ms(),
            index_size=size,
        )

    def rankings(
        self, query: str, *, allowed: Sequence[int] | None = None, limit: int | None = 500
    ) -> tuple[ProcessedQuery, Ranking, Ranking, StageTimer]:
        """Both rankings as deep as they go, up to ``limit``."""
        timer = StageTimer()
        processed = preprocess_query(query)
        size = len(self.index) if allowed is None else len(allowed)
        depth = size if limit is None else min(size, limit)
        dense = self._dense(processed, depth, timer, True, allowed) if depth else []
        with timer.stage("bm25"):
            sparse = self.index.search_keywords(processed.tokens, depth, allowed)
        return processed, dense, sparse, timer

    def rerank(
        self, query: str, keys: Sequence[int], *, reranker_model: str, batch_size: int
    ) -> dict[int, float]:
        chunks = self.index.load_chunks(keys)
        present = [key for key in keys if key in chunks]
        text = preprocess_query(query).text
        scores = self._models.reranker(reranker_model).score(
            text, [chunks[key].index_text for key in present], batch_size
        )
        return dict(zip(present, scores, strict=True))

    def _run(
        self,
        query: ProcessedQuery,
        strategy: Strategy,
        params: RetrievalParams,
        timer: StageTimer,
        reranker_model: str,
        rerank_batch_size: int,
        use_cache: bool,
        allowed: Sequence[int] | None,
        finished: _Trace,
    ) -> list[SearchHit]:
        reranking = strategy is Strategy.HYBRID_RERANK
        wanted = (
            max(params.final_top_k, params.rerank_candidates) if reranking else (params.final_top_k)
        )
        dense: Ranking = []
        sparse: Ranking = []
        hybrid = strategy in (Strategy.HYBRID, Strategy.HYBRID_RERANK)
        # A retriever with zero weight cannot influence the result, so it is not run.
        if strategy is Strategy.DENSE or (hybrid and params.dense_weight > 0):
            dense = self._dense(
                query, max(params.dense_top_k, params.final_top_k), timer, use_cache, allowed
            )
            finished("dense", dense)
        if strategy is Strategy.BM25 or (hybrid and params.bm25_weight > 0):
            with timer.stage("bm25"):
                sparse = self.index.search_keywords(
                    query.tokens, max(params.bm25_top_k, params.final_top_k), allowed
                )
            finished("bm25", sparse)

        fused: Ranking = []
        if hybrid:
            with timer.stage("fusion"):
                fused = reciprocal_rank_fusion(
                    [[i for i, _ in dense], [i for i, _ in sparse]],
                    k=params.rrf_k,
                    weights=[params.dense_weight, params.bm25_weight],
                )
            finished("fused", fused)
        ranking = (fused if hybrid else dense or sparse)[:wanted]

        with timer.stage("load_chunks"):
            chunks = self.index.load_chunks([i for i, _ in ranking])
        # A document can be deleted between the lookup and this read.
        ranking = [(i, score) for i, score in ranking if i in chunks]

        rerank_scores: dict[int, float] = {}
        if reranking and ranking:
            reranker = self._models.reranker(reranker_model)
            with timer.stage("rerank"):
                candidates = ranking[: params.rerank_candidates]
                scores = reranker.score(
                    query.text, [chunks[i].index_text for i, _ in candidates], rerank_batch_size
                )
                rerank_scores = {i: s for (i, _), s in zip(candidates, scores, strict=True)}
                reranked = sorted(rerank_scores.items(), key=lambda entry: -entry[1])
                ranking = reranked + ranking[params.rerank_candidates :]
            finished("reranked", reranked)

        return self._build_hits(
            ranking[: params.final_top_k], chunks, dense, sparse, fused, rerank_scores
        )

    def _dense(
        self,
        query: ProcessedQuery,
        k: int,
        timer: StageTimer,
        use_cache: bool,
        allowed: Sequence[int] | None,
    ) -> Ranking:
        model = self.index.embedding_model
        if model is None:
            return []
        embedder = self._models.embedder(model)
        with timer.stage("embed_query"):
            vector = embedder.embed_query(query.text, use_cache=use_cache)
        with timer.stage("vector_search"):
            return self.index.search_vectors(vector, k, allowed)

    @staticmethod
    def _build_hits(
        ranking: Ranking,
        chunks: dict[int, StoredChunk],
        dense: Ranking,
        sparse: Ranking,
        fused: Ranking,
        rerank_scores: dict[int, float],
    ) -> list[SearchHit]:
        dense_at, sparse_at, fused_at = _positions(dense), _positions(sparse), _positions(fused)
        hits = []
        for rank, (row_id, score) in enumerate(ranking, start=1):
            chunk = chunks[row_id]
            dense_rank, dense_score = dense_at.get(row_id, (None, None))
            bm25_rank, bm25_score = sparse_at.get(row_id, (None, None))
            rrf_rank, rrf_score = fused_at.get(row_id, (None, None))
            hits.append(
                SearchHit(
                    key=row_id,
                    rank=rank,
                    score=score,
                    chunk_id=chunk.id,
                    document_id=chunk.document_id,
                    filename=chunk.filename,
                    page_number=chunk.page_number,
                    section=chunk.section,
                    chunk_index=chunk.chunk_index,
                    text=chunk.text,
                    positions=chunk.positions,  # validated by pydantic
                    scores=HitScores(
                        dense_score=dense_score,
                        dense_rank=dense_rank,
                        bm25_score=bm25_score,
                        bm25_rank=bm25_rank,
                        rrf_score=rrf_score,
                        rrf_rank=rrf_rank,
                        rerank_score=rerank_scores.get(row_id),
                    ),
                )
            )
        return hits


def _positions(ranking: Sequence[tuple[int, float]]) -> dict[int, tuple[int, float]]:
    return {row_id: (rank, score) for rank, (row_id, score) in enumerate(ranking, start=1)}
