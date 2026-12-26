"use client";

import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useT } from "@/components/providers/i18n";
import { formatScore, metricLabel } from "@/lib/format";
import { STRATEGY } from "@/lib/strategies";
import type { Metrics, Strategy } from "@/types";
import { StrategyName } from "../ui/strategy";

export function StrategyLegend({ strategies }: { strategies: Strategy[] }) {
  return (
    <ul className="flex flex-wrap gap-x-5 gap-y-1 text-sm text-ink-2">
      {strategies.map((strategy) => (
        <li key={strategy}>
          <StrategyName strategy={strategy} />
        </li>
      ))}
    </ul>
  );
}

interface TooltipProps {
  active?: boolean;
  label?: string | number;
  payload?: { dataKey?: unknown; value?: unknown }[];
}

function MetricTooltip({ active, label, payload }: TooltipProps) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-md border border-line-strong bg-desk px-3 py-2 text-sm shadow-lg">
      <p className="mb-1 font-medium">{label}</p>
      <table>
        <tbody>
          {payload.map((entry) => (
            <tr key={String(entry.dataKey)}>
              <td className="pe-5">
                <StrategyName strategy={entry.dataKey as Strategy} />
              </td>
              <td className="text-end font-medium">{formatScore(Number(entry.value))}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

interface Props {
  data: Partial<Record<Strategy, Metrics>>;
  metrics: string[];
  height?: number;
}

/** Grouped columns: one group per metric, one column per strategy, all between 0 and 1. */
export function StrategyBars({ data, metrics, height = 280 }: Props) {
  const t = useT();
  const strategies = Object.keys(data) as Strategy[];
  const rows = metrics.map((metric) => ({
    metric: metricLabel(metric, t),
    ...Object.fromEntries(strategies.map((strategy) => [strategy, data[strategy]?.[metric] ?? 0])),
  }));
  return (
    <figure>
      {strategies.length > 1 && (
        <figcaption className="mb-3">
          <StrategyLegend strategies={strategies} />
        </figcaption>
      )}
      <div dir="ltr" className="overflow-x-auto">
        <div style={{ minWidth: `${metrics.length * 4.6}rem` }}>
          <ResponsiveContainer width="100%" height={height}>
            <BarChart data={rows} barGap={2} barCategoryGap="22%" margin={{ top: 8, right: 0, bottom: 0, left: -18 }}>
              <CartesianGrid vertical={false} stroke="var(--line)" />
              <XAxis
                dataKey="metric"
                tickLine={false}
                axisLine={{ stroke: "var(--line-strong)" }}
                tick={{ fill: "var(--ink-2)", fontSize: 13 }}
              />
              <YAxis
                domain={[0, 1]}
                ticks={[0, 0.25, 0.5, 0.75, 1]}
                tickLine={false}
                axisLine={false}
                tick={{ fill: "var(--ink-2)", fontSize: 13 }}
              />
              <Tooltip content={<MetricTooltip />} cursor={{ fill: "var(--raised)", opacity: 0.6 }} />
              {strategies.map((strategy) => (
                <Bar
                  key={strategy}
                  dataKey={strategy}
                  fill={STRATEGY[strategy].color}
                  radius={[4, 4, 0, 0]}
                  maxBarSize={22}
                  isAnimationActive={false}
                />
              ))}
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
    </figure>
  );
}
