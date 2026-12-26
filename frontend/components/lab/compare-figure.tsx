"use client";

import { useT } from "@/components/providers/i18n";
import { useWidth } from "@/hooks/use-width";
import { placeOf } from "@/lib/citations";
import type { Rankings } from "@/lib/fusion";
import { STRATEGIES, STRATEGY } from "@/lib/strategies";
import type { Passage } from "@/types";

interface Props {
  rankings: Rankings;
  /** Final ranking with the saved settings, to say what a change moved. */
  before: number[];
  /** Passages to draw, in the order of the result. */
  keys: number[];
  passages: Map<number, Passage>;
  active: number | null;
  onSelect: (key: number) => void;
}

const HEADER = 26;
const NARROW = 520;

/** The four rankings beside each other, each passage as one line through them. The lines have no
 * colour of their own: a colour would mean a strategy. */
export function CompareFigure({ rankings, before, keys, passages, active, onSelect }: Props) {
  const t = useT();
  const [box, width] = useWidth<HTMLDivElement>();
  const narrow = width > 0 && width < NARROW;
  const row = 19;
  const visible = 16;
  const size = narrow ? { width: 340, x: [22, 84, 146, 208] } : { width: 720, x: [52, 207, 362, 517] };
  const height = HEADER + (visible + 1) * row + 4;
  const point = (column: number, key: number) => {
    const rank = rankings[STRATEGIES[column] ?? "dense"].indexOf(key) + 1;
    if (!rank) return null;
    return { x: size.x[column] ?? 0, y: HEADER + (Math.min(rank, visible + 1) - 0.5) * row, rank };
  };
  const ordered = [...keys].reverse().sort((a, b) => Number(a === active) - Number(b === active));

  return (
    <div ref={box}>
      <svg
        viewBox={`0 0 ${size.width} ${height}`}
        role="group"
        aria-label={t("bench.figure")}
        direction="ltr"
        className="block h-auto w-full max-w-[52rem] overflow-visible"
      >
        {STRATEGIES.map((name, column) => {
          const x = size.x[column] ?? 0;
          const ranking = rankings[name];
          const hidden = keys.some((key) => ranking.indexOf(key) >= visible);
          return (
            <g key={name}>
              <text
                x={x}
                y={12}
                textAnchor={narrow && column === 0 ? "start" : "middle"}
                className="fill-ink text-[13px] font-bold"
                dx={narrow && column === 0 ? -10 : 0}
              >
                {narrow && column === 3 ? t("found.reranked") : t(`strategy.${name}`)}
              </text>
              {Array.from({ length: Math.min(ranking.length, visible) }, (_, i) => (
                <circle key={i} cx={x} cy={HEADER + (i + 0.5) * row} r="1.6" className="fill-line-strong" />
              ))}
              {hidden && (
                <text
                  x={x - 11}
                  y={HEADER + (visible + 0.5) * row + 4}
                  textAnchor="end"
                  className="fill-ink-2 text-[11.5px]"
                >
                  {t("found.after", { count: visible })}
                </text>
              )}
            </g>
          );
        })}
        {ordered.map((key) => {
          const points = STRATEGIES.map((_, column) => point(column, key));
          const found = points.filter((p) => p !== null);
          const on = key === active;
          const faint = active !== null && !on;
          const passage = passages.get(key);
          const name = passage?.section?.split(" > ").at(-1) ?? passage?.filename ?? "";
          const last = points[3] ?? found.at(-1);
          const old = before.indexOf(key) + 1;
          const now = points[3]?.rank ?? null;
          const moved = now !== null && old !== now ? (old ? t("bench.was", { rank: old }) : t("bench.isNew")) : null;
          const label = `${name}, ${passage ? placeOf(passage, t) : ""}: ${STRATEGIES.map(
            (strategy, column) => `${t(`strategy.${strategy}`)} ${points[column]?.rank ?? t("found.missing")}`,
          ).join(", ")}`;
          return (
            <g
              key={key}
              role="button"
              tabIndex={0}
              aria-label={label}
              aria-pressed={on}
              fill="none"
              className="group cursor-pointer outline-none"
              onClick={() => onSelect(key)}
              onKeyDown={(event) => {
                if (event.key !== "Enter" && event.key !== " ") return;
                event.preventDefault();
                onSelect(key);
              }}
            >
              <g opacity={faint ? 0.32 : 1} className="transition-opacity duration-150">
                {found.slice(1).map((to, index) => {
                  const from = found[index];
                  if (!from) return null;
                  const middle = (from.x + to.x) / 2;
                  return (
                    <path
                      key={to.x}
                      d={`M${from.x} ${from.y}C${middle} ${from.y} ${middle} ${to.y} ${to.x} ${to.y}`}
                      strokeWidth={on ? 3 : 1.5}
                      className="stroke-ink"
                    />
                  );
                })}
                {points.map(
                  (p, column) =>
                    p && (
                      <circle
                        key={p.x}
                        cx={p.x}
                        cy={p.y}
                        r={on ? 5.5 : 4.2}
                        fill={STRATEGY[STRATEGIES[column] ?? "dense"].color}
                        strokeWidth="2"
                        className="stroke-desk"
                      />
                    ),
                )}
              </g>
              {last && now !== null && (
                <>
                  <rect
                    x={last.x - 8}
                    y={last.y - row / 2}
                    width={size.width - last.x + 8}
                    height={row}
                    fill="transparent"
                  />
                  <text
                    x={last.x + 14}
                    y={last.y + 4.5}
                    className={`text-[13px] ${on ? "fill-ink font-bold" : faint ? "fill-ink-2" : "fill-ink"}`}
                  >
                    {now}
                    {"\u2002"}
                    {name.length > (narrow ? 14 : 28) ? `${name.slice(0, narrow ? 13 : 27)}…` : name}
                    {moved && !narrow && <tspan className="fill-ink-2 font-normal"> ({moved})</tspan>}
                  </text>
                </>
              )}
              {last && (
                <circle
                  cx={last.x}
                  cy={last.y}
                  r="8.5"
                  strokeWidth="2"
                  className="stroke-transparent group-focus-visible:stroke-ink"
                />
              )}
            </g>
          );
        })}
      </svg>
    </div>
  );
}
