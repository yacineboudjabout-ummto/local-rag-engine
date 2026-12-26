import type { RetrievalParams } from "@/types";

/** Reciprocal Rank Fusion, exactly as in `backend/app/retrieval/fusion.py`. Both are tested with
 * the same cases. It needs no model, so the Lab can apply a new setting without asking. */
export function fuse(
  dense: number[],
  bm25: number[],
  { k, dense: denseWeight, bm25: bm25Weight }: { k: number; dense: number; bm25: number },
): number[] {
  const score = new Map<number, number>();
  const best = new Map<number, number>();
  for (const [ranking, weight] of [
    [dense, denseWeight],
    [bm25, bm25Weight],
  ] as const) {
    if (weight === 0) continue;
    ranking.forEach((key, index) => {
      score.set(key, (score.get(key) ?? 0) + weight / (k + index + 1));
      best.set(key, Math.min(best.get(key) ?? Infinity, index + 1));
    });
  }
  const value = (map: Map<number, number>, key: number) => map.get(key) ?? 0;
  // Sorting is stable, so remaining ties keep the order of the first list, as in Python.
  return [...score.keys()].sort((a, b) => value(score, b) - value(score, a) || value(best, a) - value(best, b));
}

export interface Rankings {
  dense: number[];
  bm25: number[];
  hybrid: number[];
  hybrid_rerank: number[];
  /** Candidates that the reranker has not scored yet. They are missing from the last ranking. */
  unscored: number[];
}

/** All four strategies from the raw rankings, the scores known so far, and the settings. */
export function compareRankings(
  raw: { dense: number[]; bm25: number[] },
  scores: Record<number, number>,
  params: RetrievalParams,
): Rankings {
  const dense = raw.dense.slice(0, Math.max(params.dense_top_k, params.final_top_k));
  const bm25 = raw.bm25.slice(0, Math.max(params.bm25_top_k, params.final_top_k));
  const hybrid = fuse(dense, bm25, { k: params.rrf_k, dense: params.dense_weight, bm25: params.bm25_weight });
  const candidates = hybrid.slice(0, params.rerank_candidates);
  const known = candidates.filter((key) => key in scores);
  return {
    dense,
    bm25,
    hybrid,
    hybrid_rerank: known.sort((a, b) => (scores[b] ?? 0) - (scores[a] ?? 0)),
    unscored: candidates.filter((key) => !(key in scores)),
  };
}
