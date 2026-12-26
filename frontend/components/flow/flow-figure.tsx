"use client";

import { useT } from "@/components/providers/i18n";
import { useWidth } from "@/hooks/use-width";
import { placeOf } from "@/lib/citations";
import type { Flow, FlowPath } from "@/lib/flow";
import type { SearchHit } from "@/types";

interface Props {
  flow: Flow;
  /** The passages of the result. Their names appear as soon as they are known. */
  hits: SearchHit[];
  /** Key of the emphasised passage. */
  active: number | null;
  onSelect?: (key: number) => void;
  onPoint?: (key: number | null) => void;
  /** Lines draw themselves when they appear. Only while a search is running. */
  live?: boolean;
}

const HEADER = 24;
const VISIBLE = 8;
const FUSED_VISIBLE = 16;
const NARROW = 470;

interface Point {
  x: number;
  y: number;
}
const curve = (a: Point, b: Point) =>
  `M${a.x} ${a.y}C${(a.x + b.x) / 2} ${a.y} ${(a.x + b.x) / 2} ${b.y} ${b.x} ${b.y}`;

/** How each passage travelled: its place in dense and BM25 search, after the fusion, and in the
 * final order. Small dots are places taken by passages that did not get further. */
export function FlowFigure({ flow, hits, active, onSelect, onPoint, live = false }: Props) {
  const t = useT();
  const [box, width] = useWidth<HTMLDivElement>();
  const narrow = width > 0 && width < NARROW;
  const row = 11;
  const end = narrow ? 24 : 21;
  // Its own proportions on a phone instead of the same figure made smaller: text keeps its size.
  const size = narrow ? { width: 340, x: [56, 130, 196] } : { width: 620, x: [70, 223, 384] };
  const [sourceX = 0, fusedX = 0, finalX = 0] = size.x;
  const block = HEADER + (VISIBLE + 1) * row;
  const height = 2 * block + 14;
  const centre = (count: number, step: number) => Math.max(0, (height - HEADER - count * step) / 2);

  const [dense, bm25, fused] = flow.columns;
  const lastX = flow.reranked ? finalX : fusedX;
  const columns = {
    dense: { x: sourceX, top: 0, visible: VISIBLE, step: row },
    bm25: { x: sourceX, top: block + 14, visible: VISIBLE, step: row },
    fused: { x: fusedX, top: centre(FUSED_VISIBLE + 1, row), visible: FUSED_VISIBLE, step: row },
    final: { x: finalX, top: centre(flow.paths.length, end), visible: Math.max(flow.paths.length, 1), step: end },
  };
  const point = (name: keyof typeof columns, rank: number | null): Point | null => {
    if (!rank) return null;
    const { x, top, visible, step } = columns[name];
    return { x, y: top + HEADER + (Math.min(rank, visible + 1) - 0.5) * step };
  };
  const heading = (name: keyof typeof columns, text: string) => (
    <text x={columns[name].x} y={columns[name].top + 12} textAnchor="middle" className="fill-ink text-[13px] font-bold">
      {text}
    </text>
  );
  const ghosts = (name: keyof typeof columns, count: number) => {
    const { x, top, visible, step } = columns[name];
    return Array.from({ length: Math.min(count, visible) }, (_, i) => (
      <circle
        key={`${name}-${i}`}
        cx={x}
        cy={top + HEADER + (i + 0.5) * step}
        r="1.6"
        className={`fill-line-strong ${live ? "flow-appear" : ""}`}
      />
    ));
  };
  const beyond = (name: "dense" | "bm25" | "fused") =>
    flow.paths.some((path) => (path[name] ?? 0) > columns[name].visible) && (
      <text
        x={columns[name].x - 11}
        y={columns[name].top + HEADER + (columns[name].visible + 0.5) * row + 4}
        textAnchor="end"
        className="fill-ink-2 text-[11.5px]"
      >
        {t("found.after", { count: columns[name].visible })}
      </text>
    );

  const describe = (path: FlowPath, hit: SearchHit | undefined) => {
    const rank = (name: string, value: number | null) => `${name} ${value ?? t("found.missing")}`;
    return t("found.path", {
      place: hit ? placeOf(hit, t) : "",
      section: hit?.section?.split(" > ").at(-1) ?? "",
      ranks: [
        rank(t("found.dense"), path.dense),
        rank(t("found.bm25"), path.bm25),
        rank(t("found.fused"), path.fused),
        ...(flow.reranked ? [rank(t("found.reranked"), path.final)] : []),
      ].join(", "),
    });
  };
  const drawing = `flow-path ${live ? "drawing" : ""}`;

  return (
    <div ref={box}>
      <svg
        viewBox={`0 0 ${size.width} ${height}`}
        role="group"
        aria-label={t("found.figure")}
        // Ranks and places are the same in every writing direction; the figure reads like a chart.
        direction="ltr"
        className="block h-auto w-full max-w-[40rem] overflow-visible"
      >
        {heading("dense", t("found.dense"))}
        {heading("bm25", t("found.bm25"))}
        {heading("fused", t("found.fused"))}
        {flow.reranked && heading("final", t("found.reranked"))}
        {ghosts("dense", dense.length)}
        {ghosts("bm25", bm25.length)}
        {ghosts("fused", fused.length)}
        {beyond("dense")}
        {beyond("bm25")}
        {beyond("fused")}
        {flow.paths.toReversed().map((path) => {
          const at = {
            dense: point("dense", path.dense),
            bm25: point("bm25", path.bm25),
            fused: point("fused", path.fused),
            final: point("final", path.final),
          };
          const hit = hits.find((candidate) => candidate.key === path.key);
          const on = active === path.key;
          const faint = active !== null && !on;
          const last = flow.reranked ? at.final : at.fused;
          const name = hit?.section?.split(" > ").at(-1) ?? hit?.filename;
          const place = path.final ?? path.fused;
          const line = (key: string, from: Point | null, to: Point | null, stroke: string) =>
            from &&
            to && <path key={`${key}-line`} d={curve(from, to)} stroke={stroke} pathLength={1} className={drawing} />;
          const dot = (key: string, p: Point | null, fill: string) =>
            p && (
              <circle
                key={`${key}-dot`}
                cx={p.x}
                cy={p.y}
                r={on ? 5.5 : 4.2}
                fill={fill}
                strokeWidth="2"
                className={`stroke-desk ${live ? "flow-appear" : ""}`}
              />
            );
          return (
            <g
              key={path.key}
              fill="none"
              strokeWidth={on ? 3 : 1.6}
              className={onSelect ? "group cursor-pointer outline-none" : undefined}
              {...(onSelect && {
                role: "button",
                tabIndex: 0,
                "aria-label": describe(path, hit),
                "aria-pressed": on,
                onClick: () => onSelect(path.key),
                onFocus: () => onPoint?.(path.key),
                onBlur: () => onPoint?.(null),
                onPointerEnter: () => onPoint?.(path.key),
                onPointerLeave: () => onPoint?.(null),
                onKeyDown: (event: React.KeyboardEvent) => {
                  if (event.key !== "Enter" && event.key !== " ") return;
                  event.preventDefault();
                  onSelect(path.key);
                },
              })}
            >
              <g opacity={faint ? 0.3 : 1}>
                {line("d", at.dense, at.fused, "var(--dense)")}
                {line("b", at.bm25, at.fused, "var(--bm25)")}
                {line("f", at.fused, at.final, "var(--rerank)")}
                {dot("d", at.dense, "var(--dense)")}
                {dot("b", at.bm25, "var(--bm25)")}
                {dot("f", at.fused, "var(--hybrid)")}
                {dot("r", at.final, "var(--rerank)")}
              </g>
              {last && name && (
                <>
                  {/* A wide invisible area makes the thin line and its name easy to hit. */}
                  <rect
                    x={lastX - 8}
                    y={last.y - end / 2}
                    width={size.width - lastX + 8}
                    height={end}
                    fill="transparent"
                  />
                  <circle
                    cx={last.x}
                    cy={last.y}
                    r="8.5"
                    strokeWidth="2"
                    className="stroke-transparent group-focus-visible:stroke-ink"
                  />
                  <text
                    x={last.x + 14}
                    y={last.y + 4.5}
                    className={`text-[13px] ${on ? "fill-ink font-bold" : faint ? "fill-ink-2" : "fill-ink"}`}
                  >
                    {place}
                    {"\u2002"}
                    {shorten(name, narrow ? 17 : 30)}
                  </text>
                </>
              )}
            </g>
          );
        })}
      </svg>
    </div>
  );
}

const shorten = (text: string, length: number) => (text.length > length ? `${text.slice(0, length - 1)}…` : text);
