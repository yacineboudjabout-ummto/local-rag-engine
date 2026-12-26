import { describe, expect, it } from "vitest";
import { applyEvent, newExchange, toHistory } from "@/hooks/use-conversation";
import { api, ApiError } from "@/lib/api";
import { citedNumber, linkCitations } from "@/lib/citations";
import { translator } from "@/lib/i18n";
import { formatBytes, formatDelta, formatMs, metricLabel, shortModel } from "@/lib/format";
import { readEvents } from "@/lib/sse";
import type { ChatEvent } from "@/types";
import { errorResponse, sse, streamOf, stubApi } from "./helpers";

describe("readEvents", () => {
  it.each([1, 7, 1000])("reassembles events from pieces of %i bytes", async (size) => {
    const events = [{ type: "token", text: "Größe 😀" }, { type: "token", text: "line\n\nbreak" }, { type: "done" }];
    const seen = [];
    for await (const event of readEvents(streamOf(sse(events), size))) seen.push(event);
    expect(seen).toEqual(events);
  });

  it("cancels the request when the reader stops early", async () => {
    let cancelled = false;
    const stream = new ReadableStream<Uint8Array>({
      pull: (controller) => controller.enqueue(new TextEncoder().encode('data: {"n":1}\n\n')),
      cancel: () => {
        cancelled = true;
      },
    });
    for await (const event of readEvents(stream)) {
      expect(event).toEqual({ n: 1 });
      break;
    }
    expect(cancelled).toBe(true);
  });
});

describe("api errors", () => {
  it("carries the server's message, code and details", async () => {
    stubApi({ "GET /api/stats": () => errorResponse(503, "model_unavailable", "No model.", { a: 1 }) });
    await expect(api.stats()).rejects.toMatchObject({
      message: "No model.",
      code: "model_unavailable",
      status: 503,
      details: { a: 1 },
    });
  });

  it("explains an unreachable backend", async () => {
    stubApi({});
    await expect(api.stats()).rejects.toThrow(/make backend/);
    await expect(api.stats()).rejects.toBeInstanceOf(ApiError);
  });
});

describe("citations", () => {
  it("become links and nothing else does", () => {
    const text = "A [Source 1, Page 4][Source 2]. B [link](https://x.y) and [Source x].";
    expect(linkCitations(text)).toBe("A [1](#source-1)[2](#source-2). B [link](https://x.y) and [Source x].");
    expect(citedNumber("#source-12")).toBe(12);
    expect(citedNumber("https://example.com/#source-1")).toBeNull();
    expect(citedNumber(undefined)).toBeNull();
  });
});

describe("chat state", () => {
  const start = newExchange("1", "Q", "dense");
  const done: ChatEvent = {
    type: "done", answer: "Hello.", cited_sources: [], removed_citations: 0, insufficient_context: false, model: "m", first_token_ms: 1, generation_ms: 2, total_ms: 3,
  }; // prettier-ignore

  it("follows the event stream", () => {
    let state = applyEvent(start, { type: "sources", strategy: "bm25", sources: [], timings_ms: {}, retrieval_ms: 4 });
    expect(state).toMatchObject({ status: "answering", strategy: "bm25", retrievalMs: 4 });
    state = applyEvent(applyEvent(state, { type: "token", text: "Hel" }), { type: "token", text: "lo." });
    expect(state.answer).toBe("Hello.");
    expect(applyEvent(state, done).status).toBe("done");
    expect(applyEvent(state, { type: "error", code: "llm_error", message: "Down" }).error?.message).toBe("Down");
  });

  it("sends only finished answers as history", () => {
    const finished = { ...start, status: "done" as const, answer: "A" };
    expect(toHistory([finished, { ...finished, status: "stopped" }])).toEqual([
      { role: "user", content: "Q" },
      { role: "assistant", content: "A" },
    ]);
    expect(toHistory(Array(10).fill(finished))).toHaveLength(6);
  });
});

describe("formatting", () => {
  it("formats", () => {
    expect([formatMs(0.123), formatMs(12.34), formatMs(345.6), formatMs(2345), formatMs(61_000)]).toEqual([
      "0.12 ms", "12.3 ms", "346 ms", "2.3 s", "61 s",
    ]); // prettier-ignore
    expect([formatBytes(12), formatBytes(2048), formatBytes(50 * 1024 ** 2)]).toEqual(["12 B", "2.0 KB", "50 MB"]);
    expect([formatDelta(0.05), formatDelta(-0.05), formatDelta(0)]).toEqual(["+0.050", "−0.050", "±0.000"]);
    expect(["recall@5", "mrr", "ndcg@10", "hit_rate@1"].map((name) => metricLabel(name, translator("en")))).toEqual([
      "Recall@5",
      "MRR@10",
      "NDCG@10",
      "Hit rate@1",
    ]);
    expect(metricLabel("recall@5", translator("fr"))).toBe("Rappel@5");
    expect(shortModel("BAAI/bge-small")).toBe("bge-small");
  });
});
