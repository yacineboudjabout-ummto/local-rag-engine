import { useT } from "@/components/providers/i18n";
import { formatScore, metricLabel } from "@/lib/format";
import { STRATEGIES, type Category } from "@/lib/strategies";
import type { BenchmarkResult } from "@/types";
import { StrategyName } from "../ui/strategy";

/** One metric per question type and strategy. The best value of a row is bold. */
export function CategoryTable({ result, metric }: { result: BenchmarkResult; metric: string }) {
  const t = useT();
  const categories = Object.keys(result.strategies.dense.by_category);
  return (
    <div className="relative overflow-x-auto">
      <table className="w-full min-w-[38rem] text-sm">
        <thead className="text-start text-ink-2">
          <tr className="border-b border-line">
            <th className="py-2 pe-4 text-start font-medium">{t("eval.kind")}</th>
            {STRATEGIES.map((strategy) => (
              <th key={strategy} className="px-3 py-2 text-end font-medium">
                <StrategyName strategy={strategy} />
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {categories.map((category) => {
            const values = STRATEGIES.map((s) => result.strategies[s].by_category[category]?.[metric] ?? 0);
            const best = Math.max(...values);
            const count = result.strategies.dense.by_category[category]?.questions;
            return (
              <tr key={category} className="border-b border-line last:border-0">
                <th scope="row" className="py-2.5 pe-4 text-start font-normal">
                  <span className="font-medium">{t(`category.${category as Category}`)}</span>{" "}
                  <span className="text-ink-2">({count})</span>
                  <span className="block text-xs text-ink-2">{t(`category.${category as Category}Text`)}</span>
                </th>
                {values.map((value, index) => (
                  <td
                    key={STRATEGIES[index]}
                    className={`px-3 py-2.5 text-end align-top ${value === best ? "font-bold" : "text-ink-2"}`}
                  >
                    {formatScore(value)}
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
        <caption className="caption-bottom pt-3 text-start text-xs text-ink-2">
          {t("bmk.kindsNote", { metric: metricLabel(metric, t) })}
        </caption>
      </table>
    </div>
  );
}
