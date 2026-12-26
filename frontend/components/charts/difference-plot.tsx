import { useT } from "@/components/providers/i18n";
import { formatDelta, metricLabel } from "@/lib/format";
import { STRATEGY } from "@/lib/strategies";
import type { BenchmarkResult, Strategy } from "@/types";
import { StrategyName } from "../ui/strategy";

const COMPARED: Strategy[] = ["bm25", "hybrid", "hybrid_rerank"];

/** Difference to dense search with its 95% interval. An interval that includes zero means the
 * dataset cannot tell the two apart, which a plain bar chart would hide. */
export function DifferencePlot({ result, metric }: { result: BenchmarkResult; metric: string }) {
  const t = useT();
  const rows = COMPARED.flatMap((strategy) => {
    const interval = result.strategies[strategy].versus_dense?.[metric];
    return interval ? [{ strategy, ...interval }] : [];
  });
  const extent = Math.max(0.05, ...rows.flatMap((row) => [Math.abs(row.low), Math.abs(row.high)])) * 1.1;
  const at = (value: number) => `${((value + extent) / (2 * extent)) * 100}%`;
  return (
    <div>
      <div dir="ltr" className="mb-1 flex justify-between text-xs text-ink-2 sm:mx-44">
        <span>{t("bmk.worse")}</span>
        <span>{t("bmk.better")}</span>
      </div>
      <ul className="space-y-3 text-sm sm:space-y-0">
        {rows.map((row) => {
          const conclusive = row.low > 0 || row.high < 0;
          const verdict = t(
            conclusive ? (row.difference > 0 ? "bmk.clearlyBetter" : "bmk.clearlyWorse") : "bmk.inconclusive",
          );
          return (
            <li key={row.strategy} className="grid items-center sm:grid-cols-[11rem_1fr_10rem]">
              <StrategyName strategy={row.strategy} />
              <div
                dir="ltr"
                className="relative h-9"
                role="img"
                aria-label={`${t(`strategy.${row.strategy}`)}, ${metricLabel(metric, t)}: ${formatDelta(row.difference)}, ${t("bmk.interval", { low: formatDelta(row.low), high: formatDelta(row.high) })}`}
                title={t("bmk.interval", { low: formatDelta(row.low), high: formatDelta(row.high) })}
              >
                <div className="absolute inset-y-0 left-1/2 w-px bg-line-strong" />
                <div
                  className="absolute top-1/2 h-0.5 -translate-y-1/2 rounded-full bg-ink-2"
                  style={{ left: at(row.low), right: `calc(100% - ${at(row.high)})` }}
                />
                <div
                  className="absolute top-1/2 size-3 -translate-x-1/2 -translate-y-1/2 rounded-full ring-2 ring-field"
                  style={{ left: at(row.difference), background: STRATEGY[row.strategy].color }}
                />
              </div>
              <p className="sm:text-end">
                <span className="font-medium tabular-nums">{formatDelta(row.difference)}</span>{" "}
                <span className="text-ink-2">{verdict}</span>
              </p>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
