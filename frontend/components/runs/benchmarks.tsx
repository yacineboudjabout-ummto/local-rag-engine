"use client";

import { useI18n, useT } from "@/components/providers/i18n";
import { Download, Play } from "lucide-react";
import { useCallback, useState } from "react";
import { DifferencePlot } from "@/components/charts/difference-plot";
import { RowBars } from "@/components/charts/row-bars";
import { StrategyBars } from "@/components/charts/strategy-bars";
import { RunComparison } from "@/components/lab/run-comparison";
import { Button } from "@/components/ui/button";
import { Empty, ErrorNotice, Loading } from "@/components/ui/feedback";
import { controlLook } from "@/components/ui/fields";
import { PageHeader, Panel } from "@/components/ui/layout";
import { StrategyName } from "@/components/ui/strategy";
import { useAction } from "@/hooks/use-action";
import { useResource } from "@/hooks/use-resource";
import { api } from "@/lib/api";
import { formatMs, formatScore, metricLabel, STAGE_ORDER } from "@/lib/format";
import { STRATEGIES, STRATEGY } from "@/lib/strategies";
import { formatMoment, type MessageKey } from "@/lib/i18n";
import type { BenchmarkDetail, BenchmarkResult, Metrics, Strategy } from "@/types";
import { CategoryTable } from "./category-table";
import { DatasetSelect, DEFAULT_DATASET } from "./dataset-select";
import { isActive, RunPicker, RunStatus } from "./run-picker";

const HEADLINE = ["recall@1", "recall@3", "recall@5", "recall@10", "mrr", "ndcg@10"];

function MetricSelect({
  value,
  onChange,
  options,
}: {
  value: string;
  onChange: (v: string) => void;
  options: string[];
}) {
  const t = useT();
  return (
    <select
      aria-label={t("runs.metric")}
      className={`${controlLook} h-9 text-sm`}
      value={value}
      onChange={(e) => onChange(e.target.value)}
    >
      {options.map((name) => (
        <option key={name} value={name}>
          {metricLabel(name, t)}
        </option>
      ))}
    </select>
  );
}

function ResultTable({ result }: { result: BenchmarkResult }) {
  const t = useT();
  const rows = [
    ...Object.keys(result.strategies.dense.metrics).map((metric) => {
      const values = STRATEGIES.map((s) => result.strategies[s].metrics[metric] ?? 0);
      return {
        label: metricLabel(metric, t),
        values,
        best: Math.max(...values),
        format: (v: number) => formatScore(v),
      };
    }),
    ...(["retrieval", "total"] as const).flatMap((scope) =>
      (["mean", "p95"] as const).map((statistic) => {
        const values = STRATEGIES.map((s) => result.strategies[s].latency_ms[scope]?.[statistic] ?? 0);
        const label = t(`bmk.latency.${scope}.${statistic}`);
        return { label, values, best: Math.min(...values), format: formatMs };
      }),
    ),
  ];
  return (
    <div className="relative overflow-x-auto">
      <table className="w-full min-w-[40rem] text-sm">
        <thead className="text-ink-2">
          <tr className="border-b border-line">
            <th className="py-2 text-start font-medium">{t("runs.metric")}</th>
            {STRATEGIES.map((strategy) => (
              <th key={strategy} className="px-3 py-2 text-end font-medium">
                <StrategyName strategy={strategy} />
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.label} className="border-b border-line last:border-0">
              <th scope="row" className="py-1.5 pe-4 text-start font-normal">
                {row.label}
              </th>
              {row.values.map((value, index) => (
                <td
                  key={STRATEGIES[index]}
                  className={`px-3 py-1.5 text-end ${value === row.best ? "font-bold" : "text-ink-2"}`}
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
  const t = useT();
  const { environment: env, protocol, corpus, models } = result;
  const facts: [string, string][] = [
    [t("bmk.corpus"), [t("library.count", { count: corpus.documents }), t("count.chunks", { count: corpus.chunks }), t("count.questions", { count: corpus.questions })].join(", ")],
    [t("bmk.protocol"), t("bmk.protocolText", { passes: t("count.passes", { count: protocol.repeats }) })],
    [t("bmk.stable"), protocol.rankings_changed_between_repeats === 0 ? t("bmk.identical") : t("bmk.changed", { count: protocol.rankings_changed_between_repeats })],
    [t("settings.embedding"), models.embedding],
    [t("settings.reranker"), models.reranker],
    [t("bmk.cpu"), t("bmk.cpuText", { cpu: env.cpu, cores: env.physical_cores ?? "?", threads: env.torch_threads })],
    [t("bmk.memory"), `${env.memory_gb} GB`],
    [t("bmk.device"), env.gpu ?? env.device.toUpperCase()],
    [t("bmk.system"), `${env.os}, Python ${env.python}`],
    [t("bmk.libraries"), Object.entries(env.packages).map(([name, version]) => `${name} ${version}`).join(", ")],
    [t("runs.run"), run.id],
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
  const t = useT();
  const [metric, setMetric] = useState("mrr");
  const compared = Object.keys(result.strategies.hybrid_rerank.versus_dense ?? {});
  const metrics = Object.fromEntries(STRATEGIES.map((s) => [s, result.strategies[s].metrics])) as Record<
    Strategy,
    Metrics
  >;
  const rerankStages = result.strategies.hybrid_rerank.latency_ms;
  return (
    <div className="space-y-4">
      <Panel title={t("bmk.quality")} description={t("bmk.qualityText")}>
        <StrategyBars data={metrics} metrics={HEADLINE} />
      </Panel>
      <Panel
        title={t("bmk.versus")}
        description={t("bmk.versusText")}
        aside={<MetricSelect value={metric} onChange={setMetric} options={compared} />}
      >
        <DifferencePlot result={result} metric={metric} />
      </Panel>
      <Panel title={t("bmk.kinds")} description={t("bmk.kindsText")}>
        <CategoryTable result={result} metric={metric} />
      </Panel>
      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title={t("bmk.time")} description={t("bmk.timeText")}>
          <RowBars
            label={t("bmk.time")}
            rows={STRATEGIES.map((strategy) => ({
              key: strategy,
              label: <StrategyName strategy={strategy} />,
              value: result.strategies[strategy].latency_ms.total?.mean ?? 0,
              display: formatMs(result.strategies[strategy].latency_ms.total?.mean ?? 0),
              color: STRATEGY[strategy].color,
            }))}
          />
        </Panel>
        <Panel title={t("bmk.stages")} description={t("bmk.stagesText")}>
          <RowBars
            label={t("bmk.stages")}
            rows={STAGE_ORDER.filter((stage) => rerankStages[stage]).map((stage) => ({
              key: stage,
              label: t(`time.${stage}` as MessageKey),
              value: rerankStages[stage]?.mean ?? 0,
              display: formatMs(rerankStages[stage]?.mean ?? 0),
            }))}
          />
        </Panel>
      </div>
      <Panel
        title={t("bmk.all")}
        aside={
          <div className="flex flex-wrap gap-2">
            {(
              [
                ["csv", t("bmk.csvSummary")],
                ["questions_csv", t("bmk.csvQuestions")],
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
      <Panel title={t("bmk.how")}>
        <RunFacts run={run} result={result} />
      </Panel>
    </div>
  );
}

export function Benchmarks() {
  const { t, locale } = useI18n();
  const runs = useResource(api.benchmarks, (list) => list.some(isActive));
  const [picked, setPicked] = useState<string | null>(null);
  const start = useAction(api.startBenchmark);
  const settings = useResource(api.settings);
  const datasets = useResource(api.datasets);
  const [dataset, setDataset] = useState(DEFAULT_DATASET);

  const list = runs.data ?? [];
  const completed = list.filter((run) => run.status === "completed");
  const selected = picked ?? completed[0]?.id ?? null;
  const load = useCallback((signal: AbortSignal) => api.benchmark(selected ?? "", signal), [selected]);
  const detail = useResource(selected ? load : null);
  const running = list.some(isActive);

  const launch = async () => {
    const run = await start.run(settings.data?.evaluation.benchmark_repeats ?? 3, dataset);
    if (run) setPicked(null); // show the new run as soon as it completes
    runs.reload();
  };
  const datasetSelect = datasets.data && (
    <DatasetSelect datasets={datasets.data} value={dataset} onChange={setDataset} />
  );
  const button = (
    <Button variant="primary" icon={<Play />} pending={start.pending || running} onClick={launch}>
      {t("bmk.start")}
    </Button>
  );

  return (
    <>
      <PageHeader
        description={t("bmk.intro")}
        actions={
          completed.length > 0 && (
            <>
              <RunPicker
                runs={list}
                selected={selected}
                onSelect={setPicked}
                describe={(run) => `${run.dataset}, ${t("count.passes", { count: Number(run.config.repeats) })}`}
              />
              {datasetSelect}
              {button}
            </>
          )
        }
      />
      <div className="space-y-4">
        <ErrorNotice error={runs.error ?? start.error ?? detail.error} />
        <RunStatus runs={list} />
        {(runs.loading || detail.loading) && <Loading />}
        {runs.data && completed.length === 0 && !running && (
          <Empty
            title={t("runs.none")}
            action={
              <div className="flex flex-wrap items-end justify-center gap-3 text-start">
                {datasetSelect}
                {button}
              </div>
            }
          >
            {t("bmk.empty")}
          </Empty>
        )}
        {detail.data?.result && <BenchmarkView run={detail.data} result={detail.data.result} />}
        {detail.data?.result && (
          <RunComparison
            key={detail.data.id}
            kind="benchmark"
            runs={list}
            selected={detail.data}
            describe={(run) => `${formatMoment(run.created_at, locale)}, ${run.dataset}`}
          />
        )}
      </div>
    </>
  );
}
