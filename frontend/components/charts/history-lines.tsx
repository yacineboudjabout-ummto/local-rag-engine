"use client";

import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { formatDate, formatScore } from "@/lib/format";
import { STRATEGIES, STRATEGY } from "@/lib/strategies";
import type { BenchmarkRun, Strategy } from "@/types";
import { StrategyName } from "../ui/strategy";
import { StrategyLegend } from "./strategy-bars";

interface TooltipProps {
  active?: boolean;
  payload?: { dataKey?: unknown; value?: unknown; payload?: { date: string } }[];
}

function HistoryTooltip({ active, payload }: TooltipProps) {
  const date = payload?.[0]?.payload?.date;
  if (!active || !payload || !date) return null;
  return (
    <div className="rounded-md border border-line-strong bg-plane px-3 py-2 text-sm shadow-lg">
      <p className="mb-1 font-medium">{formatDate(date)}</p>
      {payload.map((entry) => (
        <p key={String(entry.dataKey)} className="flex justify-between gap-5">
          <StrategyName strategy={entry.dataKey as Strategy} />
          <span className="font-medium tabular-nums">{formatScore(Number(entry.value))}</span>
        </p>
      ))}
    </div>
  );
}

/** One metric over all completed runs, oldest first. */
export function HistoryLines({ runs, metric }: { runs: BenchmarkRun[]; metric: string }) {
  const rows = runs
    .filter((run) => run.summary)
    .toReversed()
    .map((run, index) => ({
      run: index + 1,
      date: run.created_at,
      ...Object.fromEntries(STRATEGIES.map((s) => [s, run.summary?.[s]?.metrics[metric]])),
    }));
  return (
    <figure>
      <figcaption className="mb-3">
        <StrategyLegend strategies={[...STRATEGIES]} />
      </figcaption>
      <ResponsiveContainer width="100%" height={220}>
        <LineChart data={rows} margin={{ top: 8, right: 12, bottom: 0, left: -18 }}>
          <CartesianGrid vertical={false} stroke="var(--line)" />
          <XAxis
            dataKey="run"
            tickLine={false}
            axisLine={{ stroke: "var(--line-strong)" }}
            tick={{ fill: "var(--ink-2)", fontSize: 13 }}
            tickFormatter={(run: number) => `Run ${run}`}
          />
          <YAxis
            domain={[0, 1]}
            ticks={[0, 0.25, 0.5, 0.75, 1]}
            tickLine={false}
            axisLine={false}
            tick={{ fill: "var(--ink-2)", fontSize: 13 }}
          />
          <Tooltip content={<HistoryTooltip />} cursor={{ stroke: "var(--line-strong)" }} />
          {STRATEGIES.map((strategy) => (
            <Line
              key={strategy}
              dataKey={strategy}
              stroke={STRATEGY[strategy].color}
              strokeWidth={2}
              dot={{ r: 4, fill: STRATEGY[strategy].color, stroke: "var(--surface)", strokeWidth: 2 }}
              isAnimationActive={false}
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </figure>
  );
}
