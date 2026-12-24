import { curve, FUSED_ROWS, layoutRankFlow, SOURCE_ROWS, type FlowPoint } from "@/lib/rank-flow";
import type { SearchHit } from "@/types";

interface Props {
  hits: SearchHit[];
  reranked: boolean;
  active: string | null;
  onActivate: (id: string | null) => void;
}

/** Shows how each result travelled: its rank in dense and BM25 search, after fusion, and in the
 * final order. Faint dots are ranks taken by passages that did not make it. */
export function RankFlow({ hits, reranked, active, onActivate }: Props) {
  const layout = layoutRankFlow(hits);
  const { columns, tops, slots, row } = layout;
  const finalColor = reranked ? "var(--rerank)" : "var(--hybrid)";
  const heading = (x: number, top: number, text: string, anchor: "start" | "middle" | "end" = "middle") => (
    <text x={x} y={top + 14} textAnchor={anchor} className="fill-ink text-[13px] font-medium">
      {text}
    </text>
  );
  const ghosts = (x: number, top: number, count: number) =>
    Array.from({ length: count }, (_, i) => (
      <circle key={`${x}-${top}-${i}`} cx={x} cy={top + 26 + (i + 0.5) * row} r="2" className="fill-line-strong" />
    ));
  const overflow = (x: number, top: number, visible: number) => (
    <text x={x - 12} y={top + 26 + (visible + 0.5) * row + 4} textAnchor="end" className="fill-ink-2 text-[11px]">
      after {visible}
    </text>
  );
  const dot = (point: FlowPoint, color: string) => (
    <circle cx={point.x} cy={point.y} r="5" fill={color} className="stroke-surface" strokeWidth="2" />
  );

  return (
    <div className="relative overflow-x-auto">
      <svg
        viewBox={`0 0 ${layout.width} ${layout.height}`}
        className="w-full min-w-[34rem]"
        role="img"
        aria-label="How each result moved from its dense and BM25 ranks through fusion to the final order"
      >
        {heading(columns.source, tops.dense, "Dense")}
        {heading(columns.source, tops.bm25, "BM25")}
        {heading(columns.fused, tops.fused, "Fused")}
        {heading(columns.final, tops.final, reranked ? "Reranked" : "Result")}
        {ghosts(columns.source, tops.dense, SOURCE_ROWS)}
        {ghosts(columns.source, tops.bm25, SOURCE_ROWS)}
        {ghosts(columns.fused, tops.fused, Math.min(slots.fused, FUSED_ROWS))}
        {layout.paths.some((path) => path.dense?.beyond) && overflow(columns.source, tops.dense, SOURCE_ROWS)}
        {layout.paths.some((path) => path.bm25?.beyond) && overflow(columns.source, tops.bm25, SOURCE_ROWS)}

        {layout.paths.map((path) => (
          <g
            key={path.id}
            fill="none"
            strokeWidth={active === path.id ? 3 : 1.75}
            className="transition-opacity duration-150"
            opacity={active === null ? 0.85 : active === path.id ? 1 : 0.15}
            onMouseEnter={() => onActivate(path.id)}
            onMouseLeave={() => onActivate(null)}
          >
            {path.dense && <path d={curve(path.dense, path.fused)} stroke="var(--dense)" />}
            {path.bm25 && <path d={curve(path.bm25, path.fused)} stroke="var(--bm25)" />}
            <path d={curve(path.fused, path.final)} stroke={finalColor} />
            {/* A wide invisible stroke makes the thin line easy to point at. */}
            <path d={curve(path.fused, path.final)} stroke="transparent" strokeWidth="14" />
            {path.dense && dot(path.dense, "var(--dense)")}
            {path.bm25 && dot(path.bm25, "var(--bm25)")}
            {dot(path.fused, "var(--hybrid)")}
            {dot(path.final, finalColor)}
            <text x={path.final.x + 14} y={path.final.y + 4.5} className="fill-ink text-[13px] font-medium">
              {path.final.rank}
            </text>
          </g>
        ))}
      </svg>
    </div>
  );
}
