"use client";

import { Play } from "lucide-react";
import { useCallback, useState } from "react";
import { RowBars } from "@/components/charts/row-bars";
import { StrategyBars } from "@/components/charts/strategy-bars";
import { Button } from "@/components/ui/button";
import { Empty, ErrorNotice, Loading, Notice } from "@/components/ui/feedback";
import { Figures, PageHeader, Panel } from "@/components/ui/layout";
import { StrategyName, StrategyPicker } from "@/components/ui/strategy";
import { useAction } from "@/hooks/use-action";
import { useResource } from "@/hooks/use-resource";
import { api } from "@/lib/api";
import { formatMs, formatScore, plural, STAGE_ORDER, stageLabel } from "@/lib/format";
import { STRATEGY } from "@/lib/strategies";
import type { EvaluationResult, Strategy } from "@/types";
import { QuestionTable } from "./question-table";
import { isActive, RunPicker, RunStatus } from "./run-picker";

const DATASET = "nimbus_handbook";

function EvaluationView({ result }: { result: EvaluationResult }) {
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
        </span>{" "}
        on {plural(result.corpus.questions, "question")} about {plural(result.corpus.documents, "document")}, split into{" "}
        {plural(result.corpus.chunks, "chunk")}.
      </p>
      <Figures
        items={[
          { label: "MRR@10", value: formatScore(metrics.mrr ?? 0), note: "How early the first right passage appears" },
          { label: "NDCG@10", value: formatScore(metrics["ndcg@10"] ?? 0), note: "Order of all right passages" },
          {
            label: "Context recall",
            value: formatScore(metrics.context_recall ?? 0),
            note: `Evidence in the first ${result.context_k} passages`,
          },
          {
            label: "Faithfulness",
            value: generation.faithfulness === null ? "Not measured" : formatScore(generation.faithfulness),
            note:
              generation.faithfulness === null
                ? undefined
                : `Estimate from ${plural(generation.judged_answers ?? 0, "answer")}`,
          },
          {
            label: "Retrieval time",
            value: formatMs(latency.retrieval_total?.mean ?? 0),
            note: `95% within ${formatMs(latency.retrieval_total?.p95 ?? 0)}`,
          },
        ]}
      />
      {generation.reason && <Notice tone="warn">Faithfulness was not measured. {generation.reason}</Notice>}
      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title="Recall" description="Share of the right passages found among the first K results.">
          <StrategyBars data={data} metrics={at("recall")} height={220} />
        </Panel>
        <Panel
          title="Precision"
          description="Share of the first K results that are right. Most questions have one or two right passages, so this falls as K grows."
        >
          <StrategyBars data={data} metrics={at("precision")} height={220} />
        </Panel>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title="Average time per stage">
          <RowBars
            label="Average time per stage"
            rows={stages.map((stage) => ({
              key: stage,
              label: stageLabel(stage),
              value: latency[stage]?.mean ?? 0,
              display: formatMs(latency[stage]?.mean ?? 0),
            }))}
          />
        </Panel>
        <Panel title="Generated answers">
          {generation.status === "unavailable" && !generation.generated_answers ? (
            <p className="text-sm text-ink-2">No answers were generated in this run.</p>
          ) : (
            <dl className="grid grid-cols-[1fr_auto] gap-y-1.5 text-sm">
              {[
                ["Generated", generation.generated_answers],
                ["Judged for faithfulness", generation.judged_answers],
                ["With at least one citation", generation.answers_with_citations],
                ["Declined for lack of information", generation.declined_answers],
                ["Invented citations removed", generation.removed_citations],
                ["Failed", generation.failed_answers],
                [
                  "Judge's accuracy on control statements",
                  typeof generation.judge_accuracy === "number"
                    ? `${Math.round(generation.judge_accuracy * 100)}%`
                    : "Not measured",
                ],
                ["Answers written by", generation.model],
                ["Judged by", generation.judge_model],
              ].map(([label, value]) => (
                <div key={String(label)} className="contents">
                  <dt className="text-ink-2">{label}</dt>
                  <dd className="text-right tabular-nums">{value ?? 0}</dd>
                </div>
              ))}
            </dl>
          )}
          <p className="mt-4 text-xs text-ink-2">
            Faithfulness is the share of statements in an answer that a language model found supported by the passages.
            It is an estimate and not ground truth. The judge also gets statements whose truth is known; below 80%
            correct, no score is shown.
          </p>
        </Panel>
      </div>
      <Panel title="Questions" description="Worst results first.">
        <QuestionTable questions={result.questions} />
      </Panel>
    </div>
  );
}

export function Evaluation() {
  const runs = useResource(api.evaluations, (list) => list.some(isActive));
  const settings = useResource(api.settings);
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
    const run = await start.run(strategy, DATASET);
    if (run) setPicked(null);
    runs.reload();
  };

  return (
    <>
      <PageHeader
        title="Evaluation"
        description="Measures one strategy in depth on questions whose right passages are known."
        actions={
          <RunPicker
            runs={list}
            selected={selected}
            onSelect={setPicked}
            describe={(run) => STRATEGY[run.config.strategy as Strategy].label}
          />
        }
      />
      <div className="space-y-4">
        <div className="flex flex-wrap items-center gap-3 rounded-lg bg-surface p-3">
          <StrategyPicker label="Strategy to evaluate" value={strategy} onChange={setChosen} />
          <Button variant="primary" icon={<Play />} pending={start.pending || running} onClick={launch}>
            Run evaluation
          </Button>
        </div>
        <ErrorNotice error={runs.error ?? start.error ?? detail.error} />
        <RunStatus runs={list} noun="evaluation" />
        {(runs.loading || detail.loading) && <Loading />}
        {runs.data && completed.length === 0 && !running && (
          <Empty title="No results yet">
            Choose a strategy and run an evaluation. If a language model is configured, answers are generated and judged
            too.
          </Empty>
        )}
        {detail.data?.result && <EvaluationView result={detail.data.result} />}
      </div>
    </>
  );
}
