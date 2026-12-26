"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useT } from "@/components/providers/i18n";
import { SourceReader } from "@/components/reader/source-reader";
import { Dialog } from "@/components/ui/dialog";
import { ErrorNotice, Loading } from "@/components/ui/feedback";
import { useConversation, type Exchange } from "@/hooks/use-conversation";
import { useFollow } from "@/hooks/use-follow";
import { useResource, type Resource } from "@/hooks/use-resource";
import { useWide } from "@/hooks/use-wide";
import { api } from "@/lib/api";
import { STRATEGY } from "@/lib/strategies";
import type { DocumentInfo, Settings, Strategy } from "@/types";
import { Composer } from "./composer";
import { Consent, useConversations } from "./conversations";
import { ExchangeView } from "./exchange";
import { FirstRun } from "./first-run";
import { Thread } from "./thread";

const working = (document: DocumentInfo) => document.status === "queued" || document.status === "processing";

export function Ask() {
  const settings = useResource(api.settings);
  const { fresh } = useConversations();
  if (settings.error && !settings.data) {
    return (
      <div className="p-8">
        <ErrorNotice error={settings.error} />
      </div>
    );
  }
  if (!settings.data) return <Loading />;
  return <Workspace key={fresh} settings={settings.data} onSettings={settings.reload} />;
}

/** The first citation of an answer that is still being written, or the best passage. */
function firstSource(exchange: Exchange): number {
  if (exchange.cited[0]) return exchange.cited[0];
  const match = exchange.answer.match(/\[Source (\d+)/);
  return match ? Number(match[1]) : 1;
}

function Workspace({ settings, onSettings }: { settings: Settings; onSettings: () => void }) {
  const t = useT();
  const hasModel = settings.llm.provider !== "none" && Boolean(settings.llm.model);
  const talk = useConversation({ hasModel });
  const { exchanges, ask, busy, scope, setScope } = talk;
  const { keep, isPrivate } = useConversations();
  const wide = useWide();
  const [chosen, setChosen] = useState<Strategy | null>(null);
  const [picked, setPicked] = useState<{ exchange: string; number: number } | null>(null);
  const [pointed, setPointed] = useState<number | null>(null);
  const [sheetOpen, setSheetOpen] = useState(false);
  const { end, follow } = useFollow(exchanges);
  const strategy = chosen ?? settings.retrieval.strategy;
  const documents = useResource(api.documents, (list) => list.some(working));
  const waiting = documents.data?.filter(working).length ?? 0;
  const [early, setEarly] = useState(false); // about the latest question

  const latest = exchanges.at(-1);
  const open = exchanges.find((e) => e.id === picked?.exchange && e.sources.length > 0)
    ?? exchanges.findLast((e) => e.sources.length > 0); // prettier-ignore
  const number = open ? (picked?.exchange === open.id ? picked.number : firstSource(open)) : null;
  const color = open ? STRATEGY[open.strategy].color : "";
  const select = (exchange: string, next: number) => {
    setPicked({ exchange, number: next });
    setSheetOpen(true);
  };
  const send = (question: string, change: { strategy?: Strategy; model?: string } = {}, replace?: string) => {
    setPicked(null);
    setEarly(waiting > 0);
    follow();
    void ask(question, { strategy: change.strategy ?? strategy, model: change.model, scope, replace });
  };

  const composer = (
    <Composer
      first={exchanges.length === 0}
      busy={busy}
      hasModel={hasModel}
      disabled={talk.loading}
      strategy={strategy}
      scope={scope}
      stored={talk.id !== null}
      onStrategy={setChosen}
      onScope={setScope}
      onAsk={(question) => send(question)}
      onStop={talk.stop}
    />
  );
  const reader = open && number !== null && (
    <SourceReader
      sources={open.sources}
      cited={open.cited}
      selected={number}
      pointed={pointed}
      color={color}
      onSelect={(next) => setPicked({ exchange: open.id, number: next })}
      onPoint={setPointed}
    />
  );

  if (talk.loading) return <Loading />;
  if (exchanges.length === 0) {
    return (
      <div className="flex min-h-[calc(100dvh-3.5rem)] flex-col justify-center gap-7 px-4 py-10 sm:px-14 lg:min-h-dvh lg:pb-28">
        {talk.failure && <ErrorNotice error={talk.failure} />}
        <h1 className="font-read text-4xl font-semibold tracking-[-0.015em] text-balance max-sm:text-3xl">
          {t("ask.title")}
        </h1>
        <Start
          documents={documents}
          settings={settings}
          hasModel={hasModel}
          composer={composer}
          onAsk={send}
          onSettings={onSettings}
        />
      </div>
    );
  }
  return (
    <div className={open && wide ? "grid grid-cols-[minmax(0,1fr)_minmax(0,42vw)]" : ""}>
      <div className="flex min-h-[calc(100dvh-3.5rem)] min-w-0 flex-col px-4 pt-6 sm:px-12 lg:min-h-dvh lg:pt-11">
        <h1 className="sr-only">{t("ask.title")}</h1>
        <div className="flex-1 space-y-14 pb-10">
          {exchanges.map((exchange) => (
            <ExchangeView
              key={exchange.id}
              exchange={exchange}
              active={exchange.id === open?.id ? (pointed ?? number) : null}
              latest={exchange === latest}
              resultSize={settings.retrieval.final_top_k}
              early={early && exchange === latest}
              busy={busy}
              onSelect={(next) => select(exchange.id, next)}
              onPoint={(next) => setPointed(exchange.id === open?.id ? next : null)}
              onRepeat={(question, change) => send(question, change, exchange.id)}
              answerEnd={exchange === latest ? end : undefined}
            />
          ))}
        </div>
        <div className="sticky bottom-0 z-10 max-w-[40rem] bg-desk pt-2 pb-3 shadow-[0_-14px_14px_-4px_var(--desk)]">
          {hasModel && keep !== null && talk.id === null && !busy && (
            <p className="mb-1.5 text-xs text-ink-2">{t(isPrivate || keep ? "talks.privateNow" : "talks.off")}</p>
          )}
          {waiting > 0 && (
            <p role="status" className="mb-1.5 text-xs text-ink-2">
              {t("ask.indexing", { count: waiting })}
            </p>
          )}
          {composer}
        </div>
      </div>
      {wide && open && (
        <aside className="sticky top-0 h-dvh py-5 ps-1 pe-3">
          {reader}
          <Thread exchangeId={open.id} color={color} />
        </aside>
      )}
      {!wide && (
        <Dialog
          open={sheetOpen && Boolean(reader)}
          onClose={() => setSheetOpen(false)}
          title={t("reader.label")}
          placement="side"
        >
          <div className="h-full">{reader}</div>
        </Dialog>
      )}
    </div>
  );
}

interface StartProps {
  documents: Resource<DocumentInfo[]>;
  settings: Settings;
  hasModel: boolean;
  composer: React.ReactNode;
  onAsk: (question: string) => void;
  onSettings: () => void;
}

/** The page before the first question. The question field comes first; what follows depends on what
 * is still missing. */
function Start({ documents, settings, hasModel, composer, onAsk, onSettings }: StartProps) {
  const t = useT();
  const waiting = documents.data?.filter(working).length ?? 0;
  const ready = documents.data?.filter((document) => document.chunk_count > 0).length ?? 0;
  const suggestions = useResource(ready > 0 ? api.suggestions : null);
  const empty = documents.data?.length === 0;
  // The first field is focused only once; a list that arrives later must not move it.
  useEffect(() => {
    document.querySelector<HTMLTextAreaElement>("[data-composer] textarea")?.focus({ preventScroll: true });
  }, []);

  if (empty) {
    return (
      <FirstRun
        settings={settings}
        onChange={() => {
          onSettings();
          documents.reload();
        }}
      />
    );
  }
  return (
    <>
      <div className="max-w-2xl">{composer}</div>
      {waiting > 0 && (
        <p role="status" className="text-sm text-ink-2">
          {t("ask.indexing", { count: waiting })}
        </p>
      )}
      <ErrorNotice error={documents.error} />
      {suggestions.data && suggestions.data.length > 0 && (
        <section aria-labelledby="topics" className="max-w-2xl">
          <h2 id="topics" className="text-sm text-ink-2">
            {t("ask.try")}
          </h2>
          <ul className="mt-1.5">
            {suggestions.data.map((topic) => {
              const question = t("ask.suggestion", { document: topic.document, section: topic.section });
              return (
                <li key={question}>
                  <button
                    type="button"
                    dir="auto"
                    className="w-full py-1 text-start font-read text-[1.0625rem] decoration-1 underline-offset-4 hover:underline"
                    onClick={() => onAsk(question)}
                  >
                    {question}
                  </button>
                </li>
              );
            })}
          </ul>
        </section>
      )}
      {!hasModel && (
        <p className="max-w-2xl text-sm text-ink-2">
          {t("ask.noModel")}{" "}
          <Link href="/settings" className="font-medium text-ink underline underline-offset-4">
            {t("ask.noModelAction")}
          </Link>
        </p>
      )}
      {hasModel && <Consent />}
    </>
  );
}
