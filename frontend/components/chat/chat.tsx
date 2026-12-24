"use client";

import { ArrowUp, Square } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Empty, ErrorNotice, Notice } from "@/components/ui/feedback";
import { PageHeader } from "@/components/ui/layout";
import { useChat } from "@/hooks/use-chat";
import { useResource } from "@/hooks/use-resource";
import { api } from "@/lib/api";
import { STRATEGIES, STRATEGY } from "@/lib/strategies";
import type { Strategy } from "@/types";
import { ExchangeView } from "./exchange";

export function Chat() {
  const { exchanges, ask, busy, stop, clear } = useChat();
  const settings = useResource(api.settings);
  const stats = useResource(api.stats);
  const [question, setQuestion] = useState("");
  const [chosen, setChosen] = useState<Strategy | null>(null);
  const end = useRef<HTMLDivElement>(null);
  const strategy = chosen ?? settings.data?.retrieval.strategy ?? "hybrid_rerank";
  const noLlm = settings.data?.llm.provider === "none";
  const emptyLibrary = stats.data?.chunks === 0;

  useEffect(() => {
    if (exchanges.length > 0) end.current?.scrollIntoView({ block: "end" });
  }, [exchanges.length]);

  const submit = () => {
    const text = question.trim();
    if (!text || busy) return;
    setQuestion("");
    void ask(text, strategy);
  };

  return (
    <div className="mx-auto flex min-h-[calc(100dvh-8rem)] max-w-3xl flex-col lg:min-h-[calc(100dvh-4rem)]">
      <PageHeader
        title="Chat"
        description="Answers come from your documents, and every citation opens the passage it refers to."
        actions={exchanges.length > 0 && <Button onClick={clear}>Clear conversation</Button>}
      />
      <div className="flex-1 space-y-8">
        <ErrorNotice error={settings.error} />
        {noLlm && (
          <Notice
            tone="warn"
            action={
              <Link href="/settings" className="font-medium underline underline-offset-4">
                Choose a model
              </Link>
            }
          >
            Answers need a language model, and none is configured. Searching works in the playground without one.
          </Notice>
        )}
        {exchanges.length === 0 && !noLlm && (
          <Empty title={emptyLibrary ? "The library is empty" : "Ask your documents a question"}>
            {emptyLibrary ? (
              <Link href="/documents" className="underline underline-offset-4">
                Add documents
              </Link>
            ) : (
              "If the documents do not contain the answer, you will be told so."
            )}
          </Empty>
        )}
        {exchanges.map((exchange) => (
          <ExchangeView key={exchange.id} exchange={exchange} />
        ))}
        <div ref={end} className="scroll-mb-48" />
      </div>
      <form
        className="sticky bottom-4 mt-6 rounded-xl border border-line-strong bg-surface p-2 shadow-lg focus-within:border-ink"
        onSubmit={(event) => {
          event.preventDefault();
          submit();
        }}
      >
        <textarea
          aria-label="Question"
          placeholder="Ask a question"
          rows={2}
          maxLength={2000}
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
              event.preventDefault();
              submit();
            }
          }}
          className="w-full resize-none bg-transparent px-2 py-1.5 outline-none placeholder:text-ink-2"
        />
        <div className="flex items-center justify-between gap-2">
          <label className="flex items-center gap-2 pl-2 text-sm text-ink-2">
            <span className="size-2.5 rounded-full" style={{ background: STRATEGY[strategy].color }} aria-hidden />
            <span className="sr-only">Retrieval strategy</span>
            <select
              value={strategy}
              onChange={(event) => setChosen(event.target.value as Strategy)}
              className="h-8 rounded-md bg-surface pr-1 text-ink"
            >
              {STRATEGIES.map((name) => (
                <option key={name} value={name}>
                  {STRATEGY[name].label}
                </option>
              ))}
            </select>
          </label>
          {busy ? (
            <Button icon={<Square />} onClick={stop}>
              Stop
            </Button>
          ) : (
            <Button type="submit" variant="primary" disabled={!question.trim()} icon={<ArrowUp />}>
              Ask
            </Button>
          )}
        </div>
      </form>
    </div>
  );
}
