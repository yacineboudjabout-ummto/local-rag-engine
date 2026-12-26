import type { SearchHit, StageEvent } from "@/types";

export type Stages = Partial<Record<StageEvent["stage"], { ranking: StageEvent["ranking"]; ms: number }>>;

export interface FlowPath {
  key: number;
  dense: number | null;
  bm25: number | null;
  fused: number | null;
  final: number | null;
}

/** What the figure shows. Columns are dense, BM25, fused and final; a column that is empty has not
 * finished yet or does not exist in this strategy. */
export interface Flow {
  columns: [number[], number[], number[], number[]];
  paths: FlowPath[];
  reranked: boolean;
  /** Null if it is not known, for example for an answer that was stored. */
  compared: number | null;
  ms: number | null;
}

export function addStage(stages: Stages, event: StageEvent): Stages {
  return { ...stages, [event.stage]: { ranking: event.ranking, ms: event.elapsed_ms } };
}

/** From events of the running search. Nothing is drawn before its stage has reported. */
export function flowFromStages(stages: Stages, count: number): Flow {
  const keys = (name: keyof Stages) => stages[name]?.ranking.map((item) => item.key) ?? [];
  const dense = keys("dense");
  const bm25 = keys("bm25");
  const fused = keys("fused");
  const reranked = keys("reranked");
  const rank = (ranking: number[], key: number) => ranking.indexOf(key) + 1 || null;
  const shown = (reranked.length ? reranked : fused).slice(0, count);
  return {
    columns: [dense, bm25, fused, reranked],
    paths: shown.map((key) => ({
      key,
      dense: rank(dense, key),
      bm25: rank(bm25, key),
      fused: rank(fused, key),
      final: rank(reranked, key),
    })),
    reranked: true,
    compared: new Set([...dense, ...bm25]).size,
    ms: Math.max(0, ...Object.values(stages).map((stage) => stage.ms)),
  };
}

/** From the ranks that come with the passages of a finished answer. */
export function flowFromHits(hits: SearchHit[], reranked: boolean, ms: number | null): Flow {
  const size = (pick: (hit: SearchHit) => number | null | undefined) =>
    Array.from({ length: Math.max(0, ...hits.map((hit) => pick(hit) ?? 0)) }, (_, i) => -1 - i);
  return {
    columns: [
      size((hit) => hit.scores.dense_rank),
      size((hit) => hit.scores.bm25_rank),
      size((hit) => hit.scores.rrf_rank),
      reranked ? hits.map((hit) => hit.key) : [],
    ],
    paths: hits.map((hit) => ({
      key: hit.key,
      dense: hit.scores.dense_rank ?? null,
      bm25: hit.scores.bm25_rank ?? null,
      fused: hit.scores.rrf_rank ?? null,
      final: reranked ? hit.rank : null,
    })),
    reranked,
    compared: null,
    ms,
  };
}
