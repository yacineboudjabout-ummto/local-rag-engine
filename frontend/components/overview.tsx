"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { StrategyBars } from "@/components/charts/strategy-bars";
import { Empty, ErrorNotice, Loading, Notice } from "@/components/ui/feedback";
import { Figures, PageHeader, Panel } from "@/components/ui/layout";
import { StrategyName } from "@/components/ui/strategy";
import { useResource } from "@/hooks/use-resource";
import { api } from "@/lib/api";
import { formatCount, formatDate, formatMs, formatScore, shortModel } from "@/lib/format";
import { STRATEGIES } from "@/lib/strategies";
import type { BenchmarkRun, EvaluationRun, Metrics, Stats, Strategy } from "@/types";

const PROVIDERS: Record<string, string> = { ollama: "Ollama", openai: "OpenAI-compatible server" };

function TextLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <Link href={href} className="text-sm font-medium underline underline-offset-4">
      {children}
    </Link>
  );
}

function BenchmarkPanel({ run }: { run: BenchmarkRun | null }) {
  const summary = run?.summary;
  if (!run || !summary) {
    return (
      <Empty
        title="Retrieval has not been measured yet"
        action={<TextLink href="/benchmarks">Go to benchmarks</TextLink>}
      >
        A benchmark compares the four strategies on this computer.
      </Empty>
    );
  }
  const metrics = Object.fromEntries(STRATEGIES.map((s) => [s, summary[s].metrics])) as Record<Strategy, Metrics>;
  return (
    <Panel
      title="Retrieval performance"
      description={`Benchmark from ${formatDate(run.created_at)} on the example documents`}
      aside={<TextLink href="/benchmarks">Details</TextLink>}
    >
      <StrategyBars data={metrics} metrics={["recall@1", "recall@5", "mrr", "ndcg@10"]} height={240} />
      <dl className="mt-4 flex flex-wrap gap-x-8 gap-y-2 border-t border-line pt-4 text-sm">
        {STRATEGIES.map((strategy) => (
          <div key={strategy}>
            <dt className="text-ink-2">
              <StrategyName strategy={strategy} />
            </dt>
            <dd className="pl-4.5 font-medium tabular-nums">{formatMs(summary[strategy].total_ms)} per query</dd>
          </div>
        ))}
      </dl>
    </Panel>
  );
}

function EvaluationPanel({ run }: { run: EvaluationRun | null }) {
  const summary = run?.summary;
  return (
    <Panel title="Latest evaluation" aside={<TextLink href="/evaluation">{run ? "Details" : "Run one"}</TextLink>}>
      {run && summary ? (
        <dl className="grid grid-cols-[1fr_auto] gap-y-1.5 text-sm">
          {(
            [
              ["Strategy", <StrategyName key="s" strategy={summary.strategy} />],
              ["Date", formatDate(run.created_at)],
              ["Recall@5", formatScore(summary.metrics["recall@5"] ?? 0)],
              ["MRR@10", formatScore(summary.metrics.mrr ?? 0)],
              ["Faithfulness", summary.faithfulness === null ? "Not measured" : formatScore(summary.faithfulness)],
            ] as [string, ReactNode][]
          ).map(([label, value]) => (
            <div key={label} className="contents">
              <dt className="text-ink-2">{label}</dt>
              <dd className="text-right tabular-nums">{value}</dd>
            </div>
          ))}
        </dl>
      ) : (
        <p className="text-sm text-ink-2">No evaluation has been run yet.</p>
      )}
    </Panel>
  );
}

function ModelsPanel({ stats }: { stats: Stats }) {
  const llm = stats.llm.provider === "none" ? null : (PROVIDERS[stats.llm.provider] ?? stats.llm.provider);
  return (
    <Panel title="In use" aside={<TextLink href="/settings">Change</TextLink>}>
      <dl className="space-y-2.5 text-sm">
        <div>
          <dt className="text-ink-2">Embedding model</dt>
          <dd className="break-words">{shortModel(stats.embedding_model)}</dd>
        </div>
        <div>
          <dt className="text-ink-2">Reranker</dt>
          <dd className="break-words">{shortModel(stats.reranker_model)}</dd>
        </div>
        <div>
          <dt className="text-ink-2">Language model</dt>
          <dd className="break-words">
            {llm ? `${stats.llm.model ?? "No model selected"}, ${llm}` : "None, chat is off"}
          </dd>
        </div>
        <div>
          <dt className="text-ink-2">Default strategy</dt>
          <dd>
            <StrategyName strategy={stats.default_strategy as Strategy} />
          </dd>
        </div>
      </dl>
    </Panel>
  );
}

export function Overview() {
  const { data: stats, error, loading } = useResource(api.stats);
  const failed = stats?.documents_by_status.failed ?? 0;
  return (
    <>
      <PageHeader
        title="Overview"
        description="Hybrid search over your own documents, measured on your own computer."
      />
      <div className="space-y-4">
        <ErrorNotice error={error} />
        {loading && <Loading />}
        {stats && (
          <>
            {stats.index_stale && (
              <Notice tone="warn" action={<TextLink href="/settings">Rebuild</TextLink>}>
                The embedding model was changed. The library still uses the previous one until it is rebuilt.
              </Notice>
            )}
            <Figures
              items={[
                {
                  label: "Documents",
                  value: formatCount(stats.documents),
                  note: failed > 0 ? <span className="text-bad">{failed} failed</span> : undefined,
                },
                { label: "Searchable chunks", value: formatCount(stats.chunks) },
                { label: "Searches", value: formatCount(stats.queries.searches) },
                { label: "Questions answered", value: formatCount(stats.queries.chats) },
              ]}
            />
            {stats.documents === 0 && (
              <Notice tone="warn" action={<TextLink href="/documents">Add documents</TextLink>}>
                The library is empty.
              </Notice>
            )}
            <div className="grid items-start gap-4 lg:grid-cols-[2fr_1fr]">
              <BenchmarkPanel run={stats.latest_benchmark} />
              <div className="space-y-4">
                <ModelsPanel stats={stats} />
                <EvaluationPanel run={stats.latest_evaluation} />
              </div>
            </div>
          </>
        )}
      </div>
    </>
  );
}
