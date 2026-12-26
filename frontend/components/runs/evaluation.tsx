"use client";

import { useI18n, useT } from "@/components/providers/i18n";
import { Play } from "lucide-react";
import { useCallback, useState } from "react";
import { RowBars } from "@/components/charts/row-bars";
import { StrategyBars } from "@/components/charts/strategy-bars";
import { RunComparison } from "@/components/lab/run-comparison";
import { Button } from "@/components/ui/button";
import { Empty, ErrorNotice, Loading, Notice } from "@/components/ui/feedback";
import { Figures, PageHeader, Panel } from "@/components/ui/layout";
import { StrategyName, StrategyPicker } from "@/components/ui/strategy";
import { useAction } from "@/hooks/use-action";
import { useResource } from "@/hooks/use-resource";
import { api } from "@/lib/api";
import { formatMs, formatScore, STAGE_ORDER } from "@/lib/format";
import { formatMoment, type MessageKey } from "@/lib/i18n";
import type { EvaluationResult, Strategy } from "@/types";
import { QuestionTable } from "./question-table";
import { DatasetSelect, DEFAULT_DATASET } from "./dataset-select";
import { isActive, RunPicker, RunStatus } from "./run-picker";

function EvaluationView({ result }: { result: EvaluationResult }) {
  const t = useT();
  const { metrics, generation, latency_ms: latency } = result;
  const at = (prefix: string) =>
    Object.keys(metrics)
      .filter((name) => name.startsWith(`${prefix}@`))
      .toSorted((a, b) => Number(a.split("@")[1]) - Number(b.split("@")[1]));
  const data = { [result.strategy]: metrics };
  const stages = STAGE_ORDER.filter((stage) => latency[stage]);
  return (
    <div className="space-y-4">
      <p className="text-sm text-ink-2">
        <span className="text-ink">
          <StrategyName strategy={result.strategy} />
        </span>
        {": "}
        {t("eval.corpus", {
          questions: t("count.questions", { count: result.corpus.questions }),
          documents: t("library.count", { count: result.corpus.documents }),
          chunks: t("count.chunks", { count: result.corpus.chunks }),
        })}
      </p>
      <Figures
        items={[
          { label: "MRR@10", value: formatScore(metrics.mrr ?? 0), note: t("eval.mrr") },
          { label: "NDCG@10", value: formatScore(metrics["ndcg@10"] ?? 0), note: t("eval.ndcg") },
          {
            label: t("eval.contextRecall"),
            value: formatScore(metrics.context_recall ?? 0),
            note: t("eval.contextRecallNote", { count: result.context_k }),
          },
          {
            label: t("eval.faithfulness"),
            value: generation.faithfulness === null ? t("eval.notMeasured") : formatScore(generation.faithfulness),
            note:
              generation.faithfulness === null
                ? undefined
                : t("eval.estimate", { count: generation.judged_answers ?? 0 }),
          },
          {
            label: t("eval.time"),
            value: formatMs(latency.retrieval_total?.mean ?? 0),
            note: t("eval.within", { time: formatMs(latency.retrieval_total?.p95 ?? 0) }),
          },
        ]}
      />
      {generation.reason && <Notice tone="warn">{t("eval.unmeasured", { reason: generation.reason })}</Notice>}
      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title={t("metric.recall")} description={t("eval.recall")}>
          <StrategyBars data={data} metrics={at("recall")} height={220} />
        </Panel>
        <Panel title={t("metric.precision")} description={t("eval.precision")}>
          <StrategyBars data={data} metrics={at("precision")} height={220} />
        </Panel>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title={t("eval.stages")}>
          <RowBars
            label={t("eval.stages")}
            rows={stages.map((stage) => ({
              key: stage,
              label: t(`time.${stage}` as MessageKey),
              value: latency[stage]?.mean ?? 0,
              display: formatMs(latency[stage]?.mean ?? 0),
            }))}
          />
        </Panel>
        <Panel title={t("eval.answers")}>
          {generation.status === "unavailable" && !generation.generated_answers ? (
            <p className="text-sm text-ink-2">{t("eval.noAnswers")}</p>
          ) : (
            <dl className="grid grid-cols-[1fr_auto] gap-y-1.5 text-sm">
              {[
                [t("eval.generated"), generation.generated_answers],
                [t("eval.judged"), generation.judged_answers],
                [t("eval.cited"), generation.answers_with_citations],
                [t("eval.declined"), generation.declined_answers],
                [t("eval.removed"), generation.removed_citations],
                [t("eval.failed"), generation.failed_answers],
                [
                  t("eval.accuracy"),
                  typeof generation.judge_accuracy === "number"
                    ? `${Math.round(generation.judge_accuracy * 100)}%`
                    : t("eval.notMeasured"),
                ],
                [t("eval.writtenBy"), generation.model],
                [t("eval.judgedBy"), generation.judge_model],
              ].map(([label, value]) => (
                <div key={String(label)} className="contents">
                  <dt className="text-ink-2">{label}</dt>
                  <dd className="text-end tabular-nums">{value ?? 0}</dd>
                </div>
              ))}
            </dl>
          )}
          <p className="mt-4 text-xs text-ink-2">{t("eval.explain")}</p>
        </Panel>
      </div>
      <Panel title={t("eval.questions")} description={t("eval.worst")}>
        <QuestionTable questions={result.questions} />
      </Panel>
    </div>
  );
}

export function Evaluation() {
  const { t, locale } = useI18n();
  const runs = useResource(api.evaluations, (list) => list.some(isActive));
  const settings = useResource(api.settings);
  const datasets = useResource(api.datasets);
  const [dataset, setDataset] = useState(DEFAULT_DATASET);
  const [picked, setPicked] = useState<string | null>(null);
  const [chosen, setChosen] = useState<Strategy | null>(null);
  const start = useAction(api.startEvaluation);

  const list = runs.data ?? [];
  const completed = list.filter((run) => run.status === "completed");
  const selected = picked ?? completed[0]?.id ?? null;
  const load = useCallback((signal: AbortSignal) => api.evaluation(selected ?? "", signal), [selected]);
  const detail = useResource(selected ? load : null);
  const running = list.some(isActive);
  const strategy = chosen ?? settings.data?.retrieval.strategy ?? "hybrid_rerank";

  const launch = async () => {
    const run = await start.run(strategy, dataset);
    if (run) setPicked(null);
    runs.reload();
  };

  return (
    <>
      <PageHeader
        description={t("eval.intro")}
        actions={
          <RunPicker
            runs={list}
            selected={selected}
            onSelect={setPicked}
            describe={(run) => `${run.dataset}, ${t(`strategy.${run.config.strategy as Strategy}`)}`}
          />
        }
      />
      <div className="space-y-4">
        <div className="flex flex-wrap items-end gap-3 rounded-lg bg-field p-3">
          <StrategyPicker label={t("eval.strategy")} value={strategy} onChange={setChosen} />
          {datasets.data && <DatasetSelect datasets={datasets.data} value={dataset} onChange={setDataset} />}
          <Button variant="primary" icon={<Play />} pending={start.pending || running} onClick={launch}>
            {t("eval.start")}
          </Button>
        </div>
        <ErrorNotice error={runs.error ?? start.error ?? detail.error} />
        <RunStatus runs={list} />
        {(runs.loading || detail.loading) && <Loading />}
        {runs.data && completed.length === 0 && !running && <Empty title={t("runs.none")}>{t("eval.empty")}</Empty>}
        {detail.data?.result && <EvaluationView result={detail.data.result} />}
        {detail.data?.result && (
          <RunComparison
            key={detail.data.id}
            kind="evaluation"
            runs={list}
            selected={detail.data}
            describe={(run) =>
              `${formatMoment(run.created_at, locale)}, ${t(`strategy.${run.config.strategy as Strategy}`)}`
            }
          />
        )}
      </div>
    </>
  );
}
