"use client";

import { Download, Play } from "lucide-react";
import { useCallback, useState } from "react";
import { DifferencePlot } from "@/components/charts/difference-plot";
import { HistoryLines } from "@/components/charts/history-lines";
import { RowBars } from "@/components/charts/row-bars";
import { StrategyBars } from "@/components/charts/strategy-bars";
import { Button } from "@/components/ui/button";
import { Empty, ErrorNotice, Loading } from "@/components/ui/feedback";
import { controlLook } from "@/components/ui/fields";
import { PageHeader, Panel } from "@/components/ui/layout";
import { StrategyName } from "@/components/ui/strategy";
import { useAction } from "@/hooks/use-action";
import { useResource } from "@/hooks/use-resource";
import { api } from "@/lib/api";
import { formatMs, formatScore, metricLabel, plural, shortModel, STAGE_ORDER, stageLabel } from "@/lib/format";
import { STRATEGIES, STRATEGY } from "@/lib/strategies";
import type { BenchmarkDetail, BenchmarkResult, Metrics, Strategy } from "@/types";
import { CategoryTable } from "./category-table";
import { isActive, RunPicker, RunStatus } from "./run-picker";

const HEADLINE = ["recall@1", "recall@3", "recall@5", "recall@10", "mrr", "ndcg@10"];
const DATASET = "nimbus_handbook";

function MetricSelect({
  value,
  onChange,
  options,
}: {
  value: string;
  onChange: (v: string) => void;
  options: string[];
}) {
  return (
    <select
      aria-label="Metric"
      className={`${controlLook} h-9 text-sm`}
      value={value}
      onChange={(e) => onChange(e.target.value)}
    >
      {options.map((name) => (
        <option key={name} value={name}>
          {metricLabel(name)}
        </option>
      ))}
    </select>
  );
}

function ResultTable({ result }: { result: BenchmarkResult }) {
  const rows = [
    ...Object.keys(result.strategies.dense.metrics).map((metric) => {
      const values = STRATEGIES.map((s) => result.strategies[s].metrics[metric] ?? 0);
      return { label: metricLabel(metric), values, best: Math.max(...values), format: (v: number) => formatScore(v) };
    }),
    ...(["retrieval", "total"] as const).flatMap((scope) =>
      (["mean", "p95"] as const).map((statistic) => {
        const values = STRATEGIES.map((s) => result.strategies[s].latency_ms[scope]?.[statistic] ?? 0);
        const label = `${scope === "retrieval" ? "Retrieval" : "Total"} latency, ${statistic === "mean" ? "average" : "95th percentile"}`;
        return { label, values, best: Math.min(...values), format: formatMs };
      }),
    ),
  ];
  return (
    <div className="relative overflow-x-auto">
      <table className="w-full min-w-[40rem] text-sm">
        <thead className="text-ink-2">
          <tr className="border-b border-line">
            <th className="py-2 text-left font-medium">Metric</th>
            {STRATEGIES.map((strategy) => (
              <th key={strategy} className="px-3 py-2 text-right font-medium">
                <StrategyName strategy={strategy} />
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.label} className="border-b border-line last:border-0">
              <th scope="row" className="py-1.5 pr-4 text-left font-normal">
                {row.label}
              </th>
              {row.values.map((value, index) => (
                <td
                  key={STRATEGIES[index]}
                  className={`px-3 py-1.5 text-right ${value === row.best ? "font-bold" : "text-ink-2"}`}
                >
                  {row.format(value)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function RunFacts({ run, result }: { run: BenchmarkDetail; result: BenchmarkResult }) {
  const { environment: env, protocol, corpus, models } = result;
  const facts: [string, string][] = [
    ["Corpus", `${plural(corpus.documents, "document")}, ${plural(corpus.chunks, "chunk")}, ${plural(corpus.questions, "question")}`],
    ["Protocol", `${plural(protocol.repeats, "pass", "passes")} after a warm-up, query cache off, strategy order rotated`],
    ["Rankings between passes", protocol.rankings_changed_between_repeats === 0 ? "Identical" : `${protocol.rankings_changed_between_repeats} changed`],
    ["Embedding model", models.embedding],
    ["Reranker", models.reranker],
    ["Processor", `${env.cpu}, ${env.physical_cores} cores, ${env.torch_threads} threads used`],
    ["Memory", `${env.memory_gb} GB`],
    ["Device", env.gpu ?? env.device.toUpperCase()],
    ["System", `${env.os}, Python ${env.python}`],
    ["Libraries", Object.entries(env.packages).map(([name, version]) => `${name} ${version}`).join(", ")],
    ["Run", run.id],
  ]; // prettier-ignore
  return (
    <dl className="grid gap-x-6 gap-y-1.5 text-sm sm:grid-cols-[auto_1fr]">
      {facts.map(([name, value]) => (
        <div key={name} className="contents">
          <dt className="text-ink-2">{name}</dt>
          <dd className="break-words max-sm:mb-1.5">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

function BenchmarkView({ run, result }: { run: BenchmarkDetail; result: BenchmarkResult }) {
  const [metric, setMetric] = useState("mrr");
  const compared = Object.keys(result.strategies.hybrid_rerank.versus_dense ?? {});
  const metrics = Object.fromEntries(STRATEGIES.map((s) => [s, result.strategies[s].metrics])) as Record<
    Strategy,
    Metrics
  >;
  const rerankStages = result.strategies.hybrid_rerank.latency_ms;
  return (
    <div className="space-y-4">
      <Panel title="Ranking quality" description="Averages over all questions. 1 is perfect.">
        <StrategyBars data={metrics} metrics={HEADLINE} />
      </Panel>
      <Panel
        title="Compared with dense search"
        description="Average difference per question. The line is the 95% interval; if it crosses the middle, this dataset cannot tell which one is better."
        aside={<MetricSelect value={metric} onChange={setMetric} options={compared} />}
      >
        <DifferencePlot result={result} metric={metric} />
      </Panel>
      <Panel title="By type of question" description="Averages hide that the strategies fail on different questions.">
        <CategoryTable result={result} metric={metric} />
      </Panel>
      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title="Average time per query" description="From the raw query to loaded passages, without an answer.">
          <RowBars
            label="Average total latency"
            rows={STRATEGIES.map((strategy) => ({
              key: strategy,
              label: <StrategyName strategy={strategy} />,
              value: result.strategies[strategy].latency_ms.total?.mean ?? 0,
              display: formatMs(result.strategies[strategy].latency_ms.total?.mean ?? 0),
              color: STRATEGY[strategy].color,
            }))}
          />
        </Panel>
        <Panel title="Where the time goes" description="Stages of hybrid search with reranking.">
          <RowBars
            label="Latency per stage"
            rows={STAGE_ORDER.filter((stage) => rerankStages[stage]).map((stage) => ({
              key: stage,
              label: stageLabel(stage),
              value: rerankStages[stage]?.mean ?? 0,
              display: formatMs(rerankStages[stage]?.mean ?? 0),
            }))}
          />
        </Panel>
      </div>
      <Panel
        title="All values"
        aside={
          <div className="flex flex-wrap gap-2">
            {(
              [
                ["csv", "Summary CSV"],
                ["questions_csv", "Questions CSV"],
                ["json", "JSON"],
              ] as const
            ).map(([format, label]) => (
              <a
                key={format}
                href={api.benchmarkExportUrl(run.id, format)}
                className="inline-flex h-9 items-center gap-2 rounded-md border border-line-strong px-3 text-sm font-medium hover:bg-raised"
              >
                <Download className="size-4" aria-hidden /> {label}
              </a>
            ))}
          </div>
        }
      >
        <ResultTable result={result} />
      </Panel>
      <Panel title="How this was measured">
        <RunFacts run={run} result={result} />
      </Panel>
    </div>
  );
}

export function Benchmarks() {
  const runs = useResource(api.benchmarks, (list) => list.some(isActive));
  const [picked, setPicked] = useState<string | null>(null);
  const start = useAction(api.startBenchmark);
  const settings = useResource(api.settings);

  const list = runs.data ?? [];
  const completed = list.filter((run) => run.status === "completed");
  const selected = picked ?? completed[0]?.id ?? null;
  const load = useCallback((signal: AbortSignal) => api.benchmark(selected ?? "", signal), [selected]);
  const detail = useResource(selected ? load : null);
  const running = list.some(isActive);

  const launch = async () => {
    const run = await start.run(settings.data?.evaluation.benchmark_repeats ?? 3, DATASET);
    if (run) setPicked(null); // show the new run as soon as it completes
    runs.reload();
  };
  const button = (
    <Button variant="primary" icon={<Play />} pending={start.pending || running} onClick={launch}>
      Run benchmark
    </Button>
  );

  return (
    <>
      <PageHeader
        title="Benchmarks"
        description="All four strategies answer the same questions over the same documents on this computer."
        actions={
          completed.length > 0 && (
            <>
              <RunPicker
                runs={list}
                selected={selected}
                onSelect={setPicked}
                describe={(run) => plural(Number(run.config.repeats), "pass", "passes")}
              />
              {button}
            </>
          )
        }
      />
      <div className="space-y-4">
        <ErrorNotice error={runs.error ?? start.error ?? detail.error} />
        <RunStatus runs={list} noun="benchmark" />
        {(runs.loading || detail.loading) && <Loading />}
        {runs.data && completed.length === 0 && !running && (
          <Empty title="No results yet" action={button}>
            Nothing is shown here until a benchmark has really been executed. It uses the example documents, not your
            library, and takes a minute or two.
          </Empty>
        )}
        {detail.data?.result && <BenchmarkView run={detail.data} result={detail.data.result} />}
        {completed.length > 1 && (
          <Panel
            title="MRR@10 over time"
            description="Every completed run, oldest first. Settings may differ between runs."
          >
            <HistoryLines runs={list} metric="mrr" />
          </Panel>
        )}
      </div>
      {detail.data?.result && (
        <p className="mt-6 text-xs text-ink-2">
          Measured with {shortModel(detail.data.result.models.embedding)} and{" "}
          {shortModel(detail.data.result.models.reranker)}.
        </p>
      )}
    </>
  );
}
