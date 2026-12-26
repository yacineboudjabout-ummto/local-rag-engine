"use client";

import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { useConversations } from "@/components/ask/conversations";
import { api } from "@/lib/api";
import { addStage, type Stages } from "@/lib/flow";
import type { ChatEvent, ChatTurn, Scope, Source, StoredExchange, Strategy } from "@/types";

export interface Exchange {
  id: string;
  question: string;
  /** The rewritten question, if the search used another wording. */
  query: string | null;
  strategy: Strategy;
  /** "passages": there is no language model, so the passages are the result. */
  status: "searching" | "answering" | "done" | "stopped" | "error" | "passages";
  answer: string;
  sources: Source[];
  cited: number[];
  removed: number;
  declined: boolean;
  model: string | null;
  retrievalMs: number | null;
  generationMs: number | null;
  error: { code: string; message: string } | null;
  /** Rankings as they arrived. Empty for an answer that was loaded. */
  stages: Stages;
}

export interface AskOptions {
  strategy: Strategy;
  scope?: Scope;
  model?: string;
  /** Ask this one again, with whatever came after it removed. */
  replace?: string;
}

const HISTORY_TURNS = 6;

export const isActive = (exchange: Exchange | undefined): boolean =>
  exchange?.status === "searching" || exchange?.status === "answering";

export function toHistory(exchanges: Exchange[]): ChatTurn[] {
  return exchanges
    .filter((exchange) => exchange.status === "done" && exchange.answer)
    .flatMap((exchange): ChatTurn[] => [
      { role: "user", content: exchange.question },
      { role: "assistant", content: exchange.answer },
    ])
    .slice(-HISTORY_TURNS);
}

export function newExchange(id: string, question: string, strategy: Strategy): Exchange {
  return {
    id, question, strategy, query: null, status: "searching", answer: "", sources: [], cited: [], removed: 0,
    declined: false, model: null, retrievalMs: null, generationMs: null, error: null, stages: {},
  }; // prettier-ignore
}

export const fromStored = (stored: StoredExchange): Exchange => ({
  id: stored.id,
  question: stored.question,
  query: stored.query ?? null,
  strategy: stored.strategy,
  status: stored.status,
  answer: stored.answer,
  sources: stored.sources,
  cited: stored.cited_sources ?? [],
  removed: stored.removed_citations ?? 0,
  declined: stored.insufficient_context ?? false,
  model: stored.model ?? null,
  retrievalMs: stored.retrieval_ms ?? null,
  generationMs: stored.generation_ms ?? null,
  error: stored.error ?? null,
  stages: {},
});

export function applyEvent(exchange: Exchange, event: ChatEvent): Exchange {
  switch (event.type) {
    case "query":
      return { ...exchange, query: event.query };
    case "stage":
      return { ...exchange, stages: addStage(exchange.stages, event) };
    case "sources":
      return {
        ...exchange,
        status: "answering",
        sources: event.sources,
        strategy: event.strategy,
        retrievalMs: event.retrieval_ms,
      };
    case "token":
      return { ...exchange, answer: exchange.answer + event.text };
    case "done":
      return {
        ...exchange,
        status: "done",
        answer: event.answer,
        cited: event.cited_sources,
        removed: event.removed_citations,
        declined: event.insufficient_context,
        model: event.model,
        generationMs: event.generation_ms,
      };
    case "error":
      return { ...exchange, status: "error", error: { code: event.code, message: event.message } };
  }
}

/** The open conversation. It is stored if the user has chosen that, and otherwise lives in this
 * page only. Its id is part of the address, so it can be bookmarked and reached with "back". */
export function useConversation({ hasModel }: { hasModel: boolean }) {
  const id = useSearchParams().get("c");
  const { keep, isPrivate, reload } = useConversations();
  const [exchanges, setExchanges] = useState<Exchange[]>([]);
  const [failure, setFailure] = useState<Error | null>(null);
  const [scope, setScope] = useState<Scope | undefined>();
  const controller = useRef<AbortController | null>(null);
  /** The conversation that `exchanges` belongs to. */
  const shown = useRef<string | null>(null);
  const [loading, setLoading] = useState(id !== null);

  useEffect(() => {
    if (id === shown.current) return;
    controller.current?.abort();
    shown.current = id;
    const request = new AbortController();
    const show = (next: Exchange[], error: Error | null = null, nextScope?: Scope) => {
      setExchanges(next);
      setFailure(error);
      setScope(nextScope);
      setLoading(false);
    };
    if (id === null) queueMicrotask(() => !request.signal.aborted && show([]));
    else {
      api.conversation(id, request.signal).then(
        (found) => show(found.exchanges.map(fromStored), null, found.scope ?? undefined),
        (error: Error) => !request.signal.aborted && show([], error),
      );
    }
    return () => {
      request.abort();
      // React runs effects twice in development; the second run has to load again.
      if (shown.current === id) shown.current = null;
    };
  }, [id]);
  useEffect(() => () => controller.current?.abort(), []);

  const ask = useCallback(
    async (question: string, options: AskOptions) => {
      const abort = new AbortController();
      controller.current?.abort();
      controller.current = abort;
      const exchangeId = crypto.randomUUID().replaceAll("-", "");
      const position = exchanges.findIndex((exchange) => exchange.id === options.replace);
      const before = position < 0 ? exchanges : exchanges.slice(0, position);
      setFailure(null);
      setExchanges([...before, newExchange(exchangeId, question, options.strategy)]);
      const change = (update: (exchange: Exchange) => Exchange) =>
        setExchanges((all) => all.map((exchange) => (exchange.id === exchangeId ? update(exchange) : exchange)));

      try {
        const { strategy, model } = options;
        const limits = options.scope;
        if (!hasModel) {
          for await (const event of api.followSearch({ query: question, strategy, scope: limits }, abort.signal)) {
            if (event.type === "stage") change((exchange) => applyEvent(exchange, event));
            else {
              const sources = event.response.hits.map((hit, i) => ({ number: i + 1, label: "", hit }));
              change((e) => ({ ...e, status: "passages", sources, retrievalMs: event.response.total_ms }));
            }
          }
          return;
        }
        let conversation = shown.current;
        if (keep && !isPrivate && conversation === null) {
          conversation = (await api.createConversation(limits)).id;
          shown.current = conversation;
          window.history.replaceState(null, "", `/?c=${conversation}`);
        }
        const request = conversation
          ? { conversation_id: conversation, exchange_id: exchangeId, replace_from: options.replace }
          : { history: toHistory(before) };
        for await (const event of api.chat({ question, strategy, model, scope: limits, ...request }, abort.signal)) {
          change((exchange) => applyEvent(exchange, event));
        }
        change((e) => (isActive(e) ? { ...e, status: "error", error: { code: "interrupted", message: "" } } : e));
      } catch (caught) {
        if (abort.signal.aborted) change((e) => (isActive(e) ? { ...e, status: "stopped" } : e));
        else {
          const error = caught as Error & { code?: string };
          change((e) => ({ ...e, status: "error", error: { code: error.code ?? "unknown", message: error.message } }));
        }
      } finally {
        reload();
      }
    },
    [exchanges, hasModel, keep, isPrivate, reload],
  );

  return {
    id, exchanges, ask, scope, setScope, failure, loading,
    busy: isActive(exchanges.at(-1)),
    stop: useCallback(() => controller.current?.abort(), []),
  }; // prettier-ignore
}
