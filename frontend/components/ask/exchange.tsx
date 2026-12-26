"use client";

import { Check, Copy, Pencil, RotateCcw } from "lucide-react";
import Link from "next/link";
import { useState, type Ref } from "react";
import { FlowFigure } from "@/components/flow/flow-figure";
import { useT } from "@/components/providers/i18n";
import { Button } from "@/components/ui/button";
import { Notice } from "@/components/ui/feedback";
import { Menu, MenuItem } from "@/components/ui/menu";
import { StrategyDot } from "@/components/ui/strategy";
import type { Exchange } from "@/hooks/use-conversation";
import { useResource } from "@/hooks/use-resource";
import { api } from "@/lib/api";
import { copyText, placeOf, plainText } from "@/lib/citations";
import { flowFromHits, flowFromStages } from "@/lib/flow";
import { formatMs } from "@/lib/format";
import { STRATEGIES, STRATEGY } from "@/lib/strategies";
import type { Strategy } from "@/types";
import { Answer } from "./answer";

interface Props {
  exchange: Exchange;
  /** The source of this answer that is open in the reader. */
  active: number | null;
  /** The newest one shows how it was found; older ones keep it folded. */
  latest: boolean;
  /** How many passages the search returns, to draw the figure before the result is there. */
  resultSize: number;
  /** Asked before all documents had been read. */
  early: boolean;
  busy: boolean;
  onSelect: (number: number) => void;
  onPoint: (number: number | null) => void;
  onRepeat: (question: string, change: { strategy?: Strategy; model?: string }) => void;
  answerEnd?: Ref<HTMLDivElement>;
}

export function ExchangeView(props: Props) {
  const { exchange, active, latest, resultSize, early, busy, onSelect, onPoint, onRepeat, answerEnd } = props;
  const t = useT();
  const [editing, setEditing] = useState(false);
  const { status, sources, answer } = exchange;
  const color = STRATEGY[exchange.strategy].color;
  const finished = status === "done";
  const uncited = finished && !exchange.declined && exchange.cited.length === 0;
  const listed = status === "passages" || (finished && exchange.declined && sources.length > 0);

  return (
    <article data-exchange={exchange.id} className="scroll-mt-4">
      {editing ? (
        <EditQuestion
          question={exchange.question}
          onCancel={() => setEditing(false)}
          onSubmit={(question) => {
            setEditing(false);
            onRepeat(question, {});
          }}
        />
      ) : (
        <div className="group/question flex items-start gap-2">
          <h2
            dir="auto"
            className="max-w-[21em] min-w-0 flex-1 font-read text-question font-semibold tracking-[-0.012em] text-balance break-words max-sm:text-2xl"
          >
            {exchange.question}
          </h2>
          <Button
            variant="quiet"
            aria-label={t("ask.edit")}
            title={t("ask.edit")}
            disabled={busy}
            icon={<Pencil />}
            className="mt-1 px-2 opacity-0 group-hover/question:opacity-100 focus-visible:opacity-100 max-lg:opacity-100"
            onClick={() => setEditing(true)}
          />
        </div>
      )}
      {exchange.query && (
        <p dir="auto" className="mt-2 text-sm text-ink-2">
          {t("ask.rewritten", { query: exchange.query })}
        </p>
      )}

      <div className="mt-5 space-y-4" data-answer>
        {answer && (
          <Answer text={answer} sources={sources} active={active} color={color} onSelect={onSelect} onPoint={onPoint} />
        )}
        <div ref={answerEnd} className="scroll-mb-40" />
      </div>
      {/* Read out once, when the answer is complete, instead of again with every token. */}
      <p role="status" aria-label={t("ask.answer")} className="sr-only">
        {finished && plainText(answer)}
        {status === "passages" && t("ask.passages", { count: sources.length })}
      </p>
      <Progress exchange={exchange} />

      <div className="mt-4 max-w-[40rem] space-y-4 empty:hidden">
        {uncited && <Notice tone="warn">{t("ask.uncited")}</Notice>}
        {exchange.removed > 0 && <Notice tone="warn">{t("ask.removed", { count: exchange.removed })}</Notice>}
        {status === "stopped" && <p className="text-sm text-ink-2">{t("ask.stopped")}</p>}
        {exchange.error && (
          <Notice
            tone="bad"
            action={
              exchange.error.code === "llm_not_configured" && (
                <Link href="/settings" className="font-medium underline underline-offset-4">
                  {t("ask.noModelAction")}
                </Link>
              )
            }
          >
            {exchange.error.code === "interrupted" ? t("ask.interrupted") : exchange.error.message}
          </Notice>
        )}
        {early && finished && exchange.declined && <p className="mt-2 text-sm">{t("ask.tooEarly")}</p>}
        {listed && <Passages early={early} exchange={exchange} active={active} onSelect={onSelect} onPoint={onPoint} />}
      </div>

      {!busy && (finished || status === "stopped" || status === "error" || status === "passages") && (
        <Actions exchange={exchange} onRepeat={onRepeat} />
      )}
      <Found
        exchange={exchange}
        active={active}
        latest={latest}
        resultSize={resultSize}
        onSelect={onSelect}
        onPoint={onPoint}
      />
    </article>
  );
}

function Progress({ exchange }: { exchange: Exchange }) {
  const t = useT();
  const text =
    exchange.status === "searching"
      ? t("ask.searching")
      : exchange.status === "answering" && !exchange.answer
        ? t("ask.reading", { count: exchange.sources.length })
        : null;
  return text ? (
    <p role="status" className="text-sm text-ink-2">
      {text}
    </p>
  ) : null;
}

/** The passages themselves, when there is no written answer to read. */
function Passages({
  exchange,
  active,
  onSelect,
  onPoint,
  early,
}: Pick<Props, "exchange" | "active" | "onSelect" | "onPoint" | "early">) {
  const t = useT();
  const { sources, declined } = exchange;
  if (sources.length === 0) return <p>{t(early ? "ask.tooEarly" : "ask.noPassages")}</p>;
  return (
    <div>
      <p className="text-sm text-ink-2">{t(declined ? "ask.declined" : "ask.passages", { count: sources.length })}</p>
      <ol className="mt-2">
        {sources.map(({ number, hit }) => (
          <li key={number} className="border-t border-line first:border-0">
            <button
              type="button"
              data-cite={number}
              aria-pressed={active === number}
              onClick={() => onSelect(number)}
              onPointerEnter={() => onPoint(number)}
              onPointerLeave={() => onPoint(null)}
              className={`grid w-full grid-cols-[1.9rem_1fr] gap-x-1 rounded px-2 py-3 text-start ${active === number ? "bg-raised" : "hover:bg-raised/50"}`}
            >
              <span className="font-bold tabular-nums">{number}</span>
              <span className="min-w-0">
                <span className="block text-sm">
                  <span className="font-bold">{placeOf(hit, t)}</span>
                  {hit.section && <span className="text-ink-2"> {hit.section.split(" > ").at(-1)}</span>}
                </span>
                <span
                  dir="auto"
                  className="mt-1 line-clamp-4 font-read leading-relaxed break-words whitespace-pre-line"
                >
                  {hit.text}
                </span>
              </span>
            </button>
          </li>
        ))}
      </ol>
    </div>
  );
}

function Found({
  exchange,
  active,
  latest,
  resultSize,
  onSelect,
  onPoint,
}: Omit<Props, "busy" | "onRepeat" | "answerEnd" | "early">) {
  const t = useT();
  const [open, setOpen] = useState<boolean | null>(null);
  const { strategy, sources, stages, retrievalMs } = exchange;
  const merges = strategy === "hybrid" || strategy === "hybrid_rerank";
  const reranked = strategy === "hybrid_rerank";
  const running = Object.keys(stages).length > 0;
  if (!running && sources.length === 0) return null;

  const hits = sources.map((source) => source.hit);
  const flow = running ? flowFromStages(stages, hits.length || resultSize) : flowFromHits(hits, reranked, retrievalMs);
  const shown = { ...flow, reranked };
  const time = retrievalMs ?? flow.ms;
  const numberOf = (key: number) => sources.find((source) => source.hit.key === key)?.number;
  const summary = (
    <>
      <span className="font-bold">{t("found.title")}</span>
      <span className="ms-3 inline-flex flex-wrap items-baseline gap-x-1.5 text-ink-2">
        <StrategyDot strategy={strategy} />
        {t(`strategy.${strategy}`)},{" "}
        {time !== null &&
          (flow.compared
            ? t("found.summary", { count: flow.compared, time: formatMs(time) })
            : t("found.time", { time: formatMs(time) }))}
      </span>
    </>
  );
  if (!merges) return <p className="mt-6 max-w-[40rem] border-t border-line pt-3 text-sm">{summary}</p>;
  return (
    <details
      open={open ?? latest}
      onToggle={(event) => setOpen(event.currentTarget.open)}
      className="mt-6 max-w-[40rem] border-t border-line pt-3 text-sm"
    >
      <summary className="w-fit">{summary}</summary>
      <div className="mt-4">
        <FlowFigure
          flow={shown}
          hits={hits}
          active={hits.find((hit) => numberOf(hit.key) === active)?.key ?? null}
          live={running}
          onSelect={sources.length ? (key) => onSelect(numberOf(key) ?? 1) : undefined}
          onPoint={(key) => onPoint(key === null ? null : (numberOf(key) ?? null))}
        />
      </div>
    </details>
  );
}

function Actions({ exchange, onRepeat }: Pick<Props, "exchange" | "onRepeat">) {
  const t = useT();
  const [copied, setCopied] = useState(false);
  const [wanted, setWanted] = useState(false);
  const check = useResource(wanted ? api.checkLlm : null);
  const models = (check.data?.models ?? []).filter((name) => name !== exchange.model);
  const hasAnswer = Boolean(exchange.answer);
  return (
    <div className="mt-3 -ms-2 flex flex-wrap items-center gap-x-1 text-sm text-ink-2">
      <Menu
        icon={<RotateCcw />}
        label={t("ask.again")}
        className="h-8 px-2 font-normal"
        onOpen={() => setWanted(hasAnswer)}
      >
        {(close) => {
          const repeat = (change: { strategy?: Strategy; model?: string }) => {
            close();
            onRepeat(exchange.question, change);
          };
          return (
            <>
              <p className="px-2 py-1 text-ink-2">{t("ask.againWith")}</p>
              {STRATEGIES.map((name) => (
                <MenuItem key={name} onClick={() => repeat({ strategy: name })}>
                  <StrategyDot strategy={name} />
                  {t(`strategy.${name}`)}
                </MenuItem>
              ))}
              {models.length > 0 && (
                <>
                  <p className="mt-1 border-t border-line px-2 pt-2 pb-1 text-ink-2">{t("ask.model")}</p>
                  {models.map((name) => (
                    <MenuItem key={name} onClick={() => repeat({ model: name, strategy: exchange.strategy })}>
                      {name}
                    </MenuItem>
                  ))}
                </>
              )}
            </>
          );
        }}
      </Menu>
      {hasAnswer && (
        <Button
          variant="quiet"
          className="h-8 px-2 font-normal"
          icon={copied ? <Check /> : <Copy />}
          onClick={async () => {
            await navigator.clipboard.writeText(copyText(exchange, t));
            setCopied(true);
            setTimeout(() => setCopied(false), 1500);
          }}
        >
          {t(copied ? "common.copied" : "ask.copy")}
        </Button>
      )}
      {exchange.model && exchange.generationMs !== null && (
        <span className="px-2">
          {t("ask.written", { model: exchange.model, time: formatMs(exchange.generationMs) })}
        </span>
      )}
    </div>
  );
}

function EditQuestion({
  question,
  onCancel,
  onSubmit,
}: {
  question: string;
  onCancel: () => void;
  onSubmit: (question: string) => void;
}) {
  const t = useT();
  const [text, setText] = useState(question);
  return (
    <form
      className="max-w-2xl space-y-2"
      onSubmit={(event) => {
        event.preventDefault();
        if (text.trim()) onSubmit(text.trim());
      }}
    >
      <textarea
        aria-label={t("ask.question")}
        value={text}
        maxLength={2000}
        dir="auto"
        autoFocus
        onChange={(event) => setText(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Escape") onCancel();
          if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
            event.preventDefault();
            event.currentTarget.form?.requestSubmit();
          }
        }}
        className="field-sizing-content w-full resize-none rounded-md border-[1.5px] border-ink bg-field px-3 py-2 font-read text-xl font-semibold"
      />
      <div className="flex flex-wrap items-center gap-2">
        <Button type="submit" variant="primary" disabled={!text.trim()}>
          {t("ask.editSubmit")}
        </Button>
        <Button onClick={onCancel}>{t("common.cancel")}</Button>
        <span className="text-sm text-ink-2">{t("ask.editNote")}</span>
      </div>
    </form>
  );
}
