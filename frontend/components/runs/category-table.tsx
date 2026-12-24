import { formatScore, metricLabel } from "@/lib/format";
import { CATEGORY, STRATEGIES } from "@/lib/strategies";
import type { BenchmarkResult } from "@/types";
import { StrategyName } from "../ui/strategy";

/** One metric per question type and strategy. The best value of a row is bold. */
export function CategoryTable({ result, metric }: { result: BenchmarkResult; metric: string }) {
  const categories = Object.keys(result.strategies.dense.by_category);
  return (
    <div className="relative overflow-x-auto">
      <table className="w-full min-w-[38rem] text-sm">
        <thead className="text-left text-ink-2">
          <tr className="border-b border-line">
            <th className="py-2 pr-4 font-medium">Question type</th>
            {STRATEGIES.map((strategy) => (
              <th key={strategy} className="px-3 py-2 text-right font-medium">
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
                <th scope="row" className="py-2.5 pr-4 text-left font-normal">
                  <span className="font-medium">{CATEGORY[category]?.label ?? category}</span>{" "}
                  <span className="text-ink-2">({count})</span>
                  <span className="block text-xs text-ink-2">{CATEGORY[category]?.description}</span>
                </th>
                {values.map((value, index) => (
                  <td
                    key={STRATEGIES[index]}
                    className={`px-3 py-2.5 text-right align-top ${value === best ? "font-bold" : "text-ink-2"}`}
                  >
                    {formatScore(value)}
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
        <caption className="caption-bottom pt-3 text-left text-xs text-ink-2">
          {metricLabel(metric)}. The number of questions is in brackets.
        </caption>
      </table>
    </div>
  );
}
