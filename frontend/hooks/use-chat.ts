"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import type { ChatEvent, ChatTurn, Source, Strategy } from "@/types";

export interface Exchange {
  id: string;
  question: string;
  strategy: Strategy;
  status: "searching" | "answering" | "done" | "stopped" | "error";
  answer: string;
  sources: Source[];
  retrievalMs: number | null;
  done: Extract<ChatEvent, { type: "done" }> | null;
  error: { code: string; message: string } | null;
}

const STORAGE_KEY = "rag.conversation";
const HISTORY_TURNS = 6;

function restore(): Exchange[] {
  try {
    const stored: Exchange[] = JSON.parse(sessionStorage.getItem(STORAGE_KEY) ?? "[]");
    // A page reload ends any answer that was still streaming.
    return stored.map((e) => (e.status === "searching" || e.status === "answering" ? { ...e, status: "stopped" } : e));
  } catch {
    return [];
  }
}

export function toHistory(exchanges: Exchange[]): ChatTurn[] {
  return exchanges
    .filter((exchange) => exchange.status === "done" && exchange.answer)
    .flatMap((exchange): ChatTurn[] => [
      { role: "user", content: exchange.question },
      { role: "assistant", content: exchange.answer },
    ])
    .slice(-HISTORY_TURNS);
}

export function applyEvent(exchange: Exchange, event: ChatEvent): Exchange {
  switch (event.type) {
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
      return { ...exchange, status: "done", answer: event.answer, done: event };
    case "error":
      return { ...exchange, status: "error", error: { code: event.code, message: event.message } };
  }
}

/** The conversation lives in this browser tab only; the backend stores no questions. */
export function useChat() {
  const [exchanges, setExchanges] = useState<Exchange[]>([]);
  const [ready, setReady] = useState(false);
  const controller = useRef<AbortController | null>(null);

  useEffect(() => {
    // sessionStorage does not exist during server rendering, so it is read after mounting.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setExchanges(restore());
    setReady(true);
    return () => controller.current?.abort();
  }, []);

  useEffect(() => {
    if (ready) sessionStorage.setItem(STORAGE_KEY, JSON.stringify(exchanges));
  }, [exchanges, ready]);

  const ask = useCallback(
    async (question: string, strategy: Strategy) => {
      const id = crypto.randomUUID();
      const abort = new AbortController();
      controller.current = abort;
      const change = (update: (exchange: Exchange) => Exchange) =>
        setExchanges((all) => all.map((exchange) => (exchange.id === id ? update(exchange) : exchange)));

      const history = toHistory(exchanges);
      setExchanges((all) => [
        ...all,
        {
          id, question, strategy, status: "searching", answer: "", sources: [], retrievalMs: null, done: null, error: null,
        }, // prettier-ignore
      ]);
      try {
        for await (const event of api.chat({ question, strategy, history }, abort.signal)) {
          change((exchange) => applyEvent(exchange, event));
        }
        change((e) =>
          e.status === "done" || e.status === "error"
            ? e
            : { ...e, status: "error", error: { code: "interrupted", message: "The connection ended early." } },
        );
      } catch (caught) {
        if (abort.signal.aborted) {
          change((exchange) => ({ ...exchange, status: "stopped" }));
          return;
        }
        const error = caught as Error & { code?: string };
        change((exchange) => ({
          ...exchange,
          status: "error",
          error: { code: error.code ?? "unknown", message: error.message },
        }));
      }
    },
    [exchanges],
  );

  const last = exchanges.at(-1);
  return {
    exchanges,
    ask,
    busy: last?.status === "searching" || last?.status === "answering",
    stop: useCallback(() => controller.current?.abort(), []),
    clear: useCallback(() => {
      controller.current?.abort();
      setExchanges([]);
    }, []),
  };
}
