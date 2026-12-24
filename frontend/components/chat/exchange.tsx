"use client";

import Link from "next/link";
import { useRef, useState } from "react";
import { PassageOrigin, ScoreList } from "@/components/passage";
import { Notice } from "@/components/ui/feedback";
import { StrategyName } from "@/components/ui/strategy";
import type { Exchange } from "@/hooks/use-chat";
import { formatMs, plural } from "@/lib/format";
import type { Source } from "@/types";
import { Answer } from "./answer";

function SourceItem({
  source,
  cited,
  open,
  onToggle,
}: {
  source: Source;
  cited: boolean;
  open: boolean;
  onToggle: () => void;
}) {
  return (
    <li id={`source-${source.number}`} className="rounded-md bg-surface">
      <button
        type="button"
        aria-expanded={open}
        onClick={onToggle}
        className="grid w-full grid-cols-[1.75rem_1fr_auto] items-start gap-1 px-3 py-2.5 text-left"
      >
        <span className="text-sm font-semibold tabular-nums">{source.number}</span>
        <PassageOrigin hit={source.hit} />
        <span className="text-xs text-ink-2">{cited ? "Cited" : "Not cited"}</span>
      </button>
      {open && (
        <div className="space-y-3 px-3 pb-3 pl-11">
          <p className="text-sm break-words whitespace-pre-wrap">{source.hit.text}</p>
          <ScoreList hit={source.hit} />
        </div>
      )}
    </li>
  );
}

function StatusLine({ exchange }: { exchange: Exchange }) {
  const { done, retrievalMs } = exchange;
  if (exchange.status === "searching")
    return (
      <p role="status" className="text-sm text-ink-2">
        Searching the library…
      </p>
    );
  if (exchange.status === "answering" && !exchange.answer) {
    return (
      <p role="status" className="text-sm text-ink-2">
        Reading {plural(exchange.sources.length, "passage")}…
      </p>
    );
  }
  if (exchange.status === "stopped") return <p className="text-sm text-ink-2">Stopped. This answer is incomplete.</p>;
  if (!done || retrievalMs === null) return null;
  return (
    <p className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-2">
      <StrategyName strategy={exchange.strategy} />
      <span>Search {formatMs(retrievalMs)}</span>
      <span>Answer {formatMs(done.generation_ms)}</span>
      {done.model && <span>{done.model}</span>}
    </p>
  );
}

function ExchangeError({ error }: { error: NonNullable<Exchange["error"]> }) {
  const link = error.code === "llm_not_configured" && (
    <Link href="/settings" className="font-medium underline underline-offset-4">
      Open settings
    </Link>
  );
  return (
    <Notice tone="bad" action={link}>
      {error.message}
    </Notice>
  );
}

export function ExchangeView({ exchange }: { exchange: Exchange }) {
  const [open, setOpen] = useState<number[]>([]);
  const list = useRef<HTMLOListElement>(null);
  const cited = exchange.done?.cited_sources ?? [];

  const showSource = (source: Source) => {
    setOpen((numbers) => (numbers.includes(source.number) ? numbers : [...numbers, source.number]));
    requestAnimationFrame(() =>
      list.current?.children[source.number - 1]?.scrollIntoView({ behavior: "smooth", block: "nearest" }),
    );
  };
  const toggle = (number: number) =>
    setOpen((numbers) => (numbers.includes(number) ? numbers.filter((n) => n !== number) : [...numbers, number]));

  const uncited = exchange.done && !exchange.done.insufficient_context && cited.length === 0;
  return (
    <article className="space-y-4 border-b border-line pb-8 last:border-0">
      <h2 className="text-lg leading-snug font-semibold break-words">{exchange.question}</h2>
      {exchange.answer && (
        <div aria-live="polite" aria-busy={exchange.status === "answering"}>
          <Answer text={exchange.answer} sources={exchange.sources} onCite={showSource} />
        </div>
      )}
      {uncited && <Notice tone="warn">This answer cites no source. Check it against the passages below.</Notice>}
      {exchange.done && exchange.done.removed_citations > 0 && (
        <Notice tone="warn">
          {plural(exchange.done.removed_citations, "citation")} pointed to a source that does not exist and{" "}
          {exchange.done.removed_citations === 1 ? "was" : "were"} removed.
        </Notice>
      )}
      {exchange.error && <ExchangeError error={exchange.error} />}
      <StatusLine exchange={exchange} />
      {exchange.sources.length > 0 && (
        <ol ref={list} aria-label="Sources" className="space-y-1">
          {exchange.sources.map((source) => (
            <SourceItem
              key={source.number}
              source={source}
              cited={cited.includes(source.number)}
              open={open.includes(source.number)}
              onToggle={() => toggle(source.number)}
            />
          ))}
        </ol>
      )}
    </article>
  );
}
