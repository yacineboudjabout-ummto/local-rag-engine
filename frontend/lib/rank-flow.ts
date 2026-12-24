import type { SearchHit } from "@/types";

export interface FlowPoint {
  x: number;
  y: number;
  rank: number;
  beyond: boolean;
}

export interface FlowPath {
  id: string;
  dense: FlowPoint | null;
  bm25: FlowPoint | null;
  fused: FlowPoint;
  final: FlowPoint;
}

export interface FlowLayout {
  width: number;
  height: number;
  row: number;
  tops: { dense: number; bm25: number; fused: number; final: number };
  slots: { source: number; fused: number; final: number };
  columns: { source: number; fused: number; final: number };
  paths: FlowPath[];
}

const ROW = 17;
const HEADER = 26;
const GAP = 22;
/** Ranks after this share one last slot, so a passage from rank 28 does not stretch the figure. */
export const SOURCE_ROWS = 10;
export const FUSED_ROWS = 20;

/** Positions for the rank flow figure: dense and BM25 rankings stacked on the left, the fused
 * ranking in the middle, the final order on the right. */
export function layoutRankFlow(hits: SearchHit[]): FlowLayout {
  const columns = { source: 96, fused: 330, final: 560 };
  const slots = {
    source: SOURCE_ROWS + 1,
    fused: Math.min(FUSED_ROWS, Math.max(...hits.map((h) => h.scores.rrf_rank ?? 0), hits.length)) + 1,
    final: hits.length,
  };
  const block = HEADER + slots.source * ROW;
  const height = 2 * block + GAP;
  const centered = (count: number) => Math.max(0, (height - HEADER - count * ROW) / 2);
  const tops = { dense: 0, bm25: block + GAP, fused: centered(slots.fused), final: centered(slots.final) };

  const point = (x: number, top: number, rank: number, visible: number): FlowPoint => {
    const slot = Math.min(rank, visible + 1);
    return { x, y: top + HEADER + (slot - 0.5) * ROW, rank, beyond: rank > visible };
  };
  const paths = hits.map((hit) => {
    const { dense_rank: dense, bm25_rank: bm25, rrf_rank: fused } = hit.scores;
    return {
      id: hit.chunk_id,
      dense: dense ? point(columns.source, tops.dense, dense, SOURCE_ROWS) : null,
      bm25: bm25 ? point(columns.source, tops.bm25, bm25, SOURCE_ROWS) : null,
      fused: point(columns.fused, tops.fused, fused ?? hit.rank, FUSED_ROWS),
      final: point(columns.final, tops.final, hit.rank, hits.length),
    };
  });
  return { width: 640, height, row: ROW, tops, slots, columns, paths };
}

export function curve(from: FlowPoint, to: FlowPoint): string {
  const middle = (from.x + to.x) / 2;
  return `M${from.x} ${from.y}C${middle} ${from.y} ${middle} ${to.y} ${to.x} ${to.y}`;
}
