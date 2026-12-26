"use client";

import { useCallback, useState } from "react";
import { useI18n, useT } from "@/components/providers/i18n";
import { ErrorNotice, Loading } from "@/components/ui/feedback";
import { controlLook } from "@/components/ui/fields";
import { StrategyName, StrategyPicker } from "@/components/ui/strategy";
import { useResource } from "@/hooks/use-resource";
import { api } from "@/lib/api";
import { formatDelta, formatScore, metricLabel } from "@/lib/format";
import { formatDay, type MessageKey } from "@/lib/i18n";
import type { RunComparison as Comparison, Strategy } from "@/types";

interface RunLike {
  id: string;
  status: string;
  dataset: string;
  created_at: string;
  config: Record<string, unknown>;
}

interface Props<T extends RunLike> {
  kind: "evaluation" | "benchmark";
  runs: T[];
  selected: T;
  describe: (run: T) => string;
}

const SHOWN = ["recall@1", "recall@5", "recall@10", "mrr", "ndcg@10", "context_recall"];

/** The open run beside an earlier one: what got better, what got worse, and which questions did. */
export function RunComparison<T extends RunLike>({ kind, runs, selected, describe }: Props<T>) {
  const t = useT();
  const [other, setOther] = useState<string>("");
  const [strategy, setStrategy] = useState<Strategy>("hybrid_rerank");
  const candidates = runs.filter(
    (run) => run.status === "completed" && run.id !== selected.id && run.dataset === selected.dataset,
  );
  const base = candidates.find((run) => run.id === other);
  const load = useCallback(
    () => api.compareRuns(kind, other, selected.id, kind === "benchmark" ? strategy : undefined),
    [kind, other, selected.id, strategy],
  );
  const { data, error, loading } = useResource(base ? load : null);
  if (candidates.length === 0) return null;
  return (
    <section className="border-t border-line pt-5">
      <div className="flex flex-wrap items-end gap-x-6 gap-y-3">
        <label className="text-sm">
          <span className="mb-1 block text-lg font-bold">{t("runs.compare")}</span>
          <select
            value={other}
            onChange={(event) => setOther(event.target.value)}
            className={`${controlLook} h-9 w-72 max-w-full`}
          >
            <option value="">{t("runs.compareNone")}</option>
            {candidates.map((run) => (
              <option key={run.id} value={run.id}>
                {describe(run)}
              </option>
            ))}
          </select>
        </label>
        {kind === "benchmark" && base && (
          <StrategyPicker label={t("runs.strategy")} value={strategy} onChange={setStrategy} />
        )}
      </div>
      <div className="mt-4">
        <ErrorNotice error={error} />
        {loading && <Loading />}
        {data && base && (
          <Changes data={data} date={base.created_at} strategy={kind === "benchmark" ? strategy : null} />
        )}
      </div>
    </section>
  );
}

function verdict({ low, high, difference }: { low: number; high: number; difference: number }): MessageKey {
  if (difference === 0 && low === 0 && high === 0) return "runs.same";
  if (low > 0) return "runs.better";
  return high < 0 ? "runs.worse" : "runs.unclear";
}

function Changes({ data, date, strategy }: { data: Comparison; date: string; strategy: Strategy | null }) {
  const { t, locale } = useI18n();
  const names = [...SHOWN.filter((name) => name in data.metrics)];
  const settings = Object.entries(data.settings_changed);
  const rank = (value: number | null) => (value === null ? t("runs.missed") : t("runs.rank", { rank: value }));
  return (
    <div className="space-y-6">
      <div>
        <h3 className="font-bold">
          {t("runs.compareTitle", { date: formatDay(date, locale) })}
          {strategy && (
            <span className="ms-3 font-normal">
              <StrategyName strategy={strategy} />
            </span>
          )}
        </h3>
        <p className="max-w-2xl text-sm text-ink-2">{t("runs.compareText", { count: data.questions })}</p>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full max-w-4xl min-w-[36rem] text-sm">
            <thead className="text-ink-2">
              <tr className="border-b border-line-strong">
                {(["metric", "before", "after", "difference", "interval"] as const).map((name) => (
                  <th key={name} className={`py-1.5 font-medium ${name === "metric" ? "text-start" : "px-3 text-end"}`}>
                    {t(`runs.${name}`)}
                  </th>
                ))}
                <th />
              </tr>
            </thead>
            <tbody>
              {names.map((name) => {
                const metric = data.metrics[name];
                if (!metric) return null;
                const result = verdict(metric);
                return (
                  <tr key={name} className="border-b border-line">
                    <th scope="row" className="py-1.5 text-start font-normal">
                      {metricLabel(name, t)}
                    </th>
                    <td className="px-3 text-end text-ink-2">{formatScore(metric.before)}</td>
                    <td className="px-3 text-end">{formatScore(metric.after)}</td>
                    <td className="px-3 text-end font-bold" dir="ltr">
                      {formatDelta(metric.difference)}
                    </td>
                    <td className="px-3 text-end text-ink-2" dir="ltr">
                      {formatDelta(metric.low)} … {formatDelta(metric.high)}
                    </td>
                    <td
                      className={`ps-3 ${result === "runs.better" ? "font-bold text-good" : result === "runs.worse" ? "font-bold text-bad" : "text-ink-2"}`}
                    >
                      {t(result)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
      <div>
        <h3 className="font-bold">{t("runs.settings")}</h3>
        {settings.length === 0 ? (
          <p className="text-sm text-ink-2">{t("runs.settingsNone")}</p>
        ) : (
          <ul className="mt-1 text-sm" dir="ltr">
            {settings.map(([name, [before, after]]) => (
              <li key={name}>
                <code className="font-mono text-[0.92em]">{name}</code>:{" "}
                <span className="text-ink-2">{JSON.stringify(before)}</span> <span aria-hidden>›</span>{" "}
                <span className="font-bold">{JSON.stringify(after)}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
      <div>
        <h3 className="font-bold">{t("runs.questions")}</h3>
        {data.changes.length === 0 ? (
          <p className="text-sm text-ink-2">{t("runs.questionsNone")}</p>
        ) : (
          <ul className="mt-1 max-w-4xl text-sm">
            {data.changes.map((change) => {
              const better = (change.after_rank ?? Infinity) < (change.before_rank ?? Infinity);
              return (
                <li key={change.id} className="grid grid-cols-[1fr_auto] gap-x-6 border-b border-line py-1.5">
                  <span dir="auto">{change.question}</span>
                  <span className="text-end whitespace-nowrap">
                    <span className="text-ink-2">{rank(change.before_rank ?? null)}</span>{" "}
                    <span aria-hidden className="inline-block rtl:rotate-180">
                      ›
                    </span>{" "}
                    <span className={better ? "font-bold text-good" : "font-bold text-bad"}>
                      {rank(change.after_rank ?? null)}
                    </span>
                  </span>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </div>
  );
}
