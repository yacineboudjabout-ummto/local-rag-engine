"use client";

import { useState } from "react";
import { RowBars } from "@/components/charts/row-bars";
import { PassageOrigin, ScoreList } from "@/components/passage";
import { Empty } from "@/components/ui/feedback";
import { Panel } from "@/components/ui/layout";
import { StrategyName } from "@/components/ui/strategy";
import { formatMs, plural, STAGE_ORDER, stageLabel } from "@/lib/format";
import { STRATEGIES } from "@/lib/strategies";
import type { CompareResponse, SearchHit, SearchResponse } from "@/types";
import { RankFlow } from "./rank-flow";

function Timing({ response }: { response: SearchResponse }) {
  const stages = STAGE_ORDER.filter((stage) => stage in response.timings_ms);
  return (
    <Panel title="Time spent" description={`${formatMs(response.total_ms)} in total`}>
      <RowBars
        label="Time per stage"
        rows={stages.map((stage) => ({
          key: stage,
          label: stageLabel(stage),
          value: response.timings_ms[stage] ?? 0,
          display: formatMs(response.timings_ms[stage] ?? 0),
        }))}
      />
    </Panel>
  );
}

interface HitProps {
  hit: SearchHit;
  active: boolean;
  onActivate: (id: string | null) => void;
}

function Hit({ hit, active, onActivate }: HitProps) {
  const [open, setOpen] = useState(false);
  const long = hit.text.length > 420;
  return (
    <li
      onMouseEnter={() => onActivate(hit.chunk_id)}
      onMouseLeave={() => onActivate(null)}
      className={`grid grid-cols-[2rem_1fr] rounded-lg p-4 transition-colors ${active ? "bg-raised" : "bg-surface"}`}
    >
      <span className="text-lg leading-snug font-semibold tabular-nums">{hit.rank}</span>
      <div className="min-w-0 space-y-2">
        <PassageOrigin hit={hit} />
        <p className={`text-sm break-words whitespace-pre-wrap ${open ? "" : "line-clamp-5"}`}>{hit.text}</p>
        {long && (
          <button
            type="button"
            className="text-sm font-medium underline underline-offset-4"
            onClick={() => setOpen(!open)}
          >
            {open ? "Show less" : "Show the whole passage"}
          </button>
        )}
        <ScoreList hit={hit} />
      </div>
    </li>
  );
}

function NoHits({ response }: { response: SearchResponse }) {
  if (response.index_size === 0) {
    return <Empty title="The library is empty">Add documents first, then search them here.</Empty>;
  }
  return (
    <Empty title="No passage matches">
      {response.strategy === "bm25"
        ? "No passage contains any of these words. Dense search can find passages that say it differently."
        : "Try a different wording."}
    </Empty>
  );
}

export function SearchResults({ response }: { response: SearchResponse }) {
  const [active, setActive] = useState<string | null>(null);
  if (response.hits.length === 0) return <NoHits response={response} />;
  const hybrid = response.strategy === "hybrid" || response.strategy === "hybrid_rerank";
  return (
    <div className="space-y-4">
      <div className={hybrid ? "grid items-start gap-4 lg:grid-cols-[1.7fr_1fr]" : ""}>
        {hybrid && (
          <Panel title="How the ranking came about" description="Point at a line or a result to follow one passage.">
            <RankFlow
              hits={response.hits}
              reranked={response.strategy === "hybrid_rerank"}
              active={active}
              onActivate={setActive}
            />
          </Panel>
        )}
        <Timing response={response} />
      </div>
      <h2 className="pt-2 text-lg font-semibold">
        {plural(response.hits.length, "result")} from {plural(response.index_size, "passage")}
      </h2>
      <ol className="space-y-2">
        {response.hits.map((hit) => (
          <Hit key={hit.chunk_id} hit={hit} active={active === hit.chunk_id} onActivate={setActive} />
        ))}
      </ol>
    </div>
  );
}

export function CompareResults({ response }: { response: CompareResponse }) {
  const [active, setActive] = useState<string | null>(null);
  if (response.results.dense?.index_size === 0) return <NoHits response={response.results.dense} />;
  return (
    <div>
      <p className="mb-3 text-sm text-ink-2">Point at a passage to find it in the other rankings.</p>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {STRATEGIES.map((strategy) => {
          const result = response.results[strategy];
          if (!result) return null;
          return (
            <section key={strategy} className="min-w-0 rounded-lg bg-surface p-3">
              <h2 className="flex items-baseline justify-between gap-2 px-1 pb-2 font-semibold">
                <StrategyName strategy={strategy} />
                <span className="text-xs font-normal text-ink-2 tabular-nums">{formatMs(result.total_ms)}</span>
              </h2>
              {result.hits.length === 0 && <p className="px-1 py-3 text-sm text-ink-2">No passage matches.</p>}
              <ol className="space-y-1">
                {result.hits.map((hit) => (
                  <li
                    key={hit.chunk_id}
                    onMouseEnter={() => setActive(hit.chunk_id)}
                    onMouseLeave={() => setActive(null)}
                    className={`grid grid-cols-[1.4rem_1fr] rounded-md p-1.5 text-sm transition-colors ${
                      active === hit.chunk_id ? "bg-ink text-plane" : ""
                    }`}
                  >
                    <span className="font-semibold tabular-nums">{hit.rank}</span>
                    <div className="min-w-0">
                      <p className="truncate font-medium" title={hit.filename}>
                        {hit.filename}
                        {hit.page_number !== null && `, page ${hit.page_number}`}
                      </p>
                      <p className="line-clamp-2 text-xs opacity-75">{hit.text}</p>
                    </div>
                  </li>
                ))}
              </ol>
            </section>
          );
        })}
      </div>
    </div>
  );
}
