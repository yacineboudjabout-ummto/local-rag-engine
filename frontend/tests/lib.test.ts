import { describe, expect, it } from "vitest";
import { applyEvent, toHistory, type Exchange } from "@/hooks/use-chat";
import { api, ApiError } from "@/lib/api";
import { citedNumber, linkCitations } from "@/lib/citations";
import { formatBytes, formatDelta, formatMs, metricLabel, plural, shortModel } from "@/lib/format";
import { layoutRankFlow, SOURCE_ROWS } from "@/lib/rank-flow";
import { readEvents } from "@/lib/sse";
import type { ChatEvent } from "@/types";
import { errorResponse, makeHit, sse, streamOf, stubApi } from "./helpers";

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
  const start: Exchange = {
    id: "1", question: "Q", strategy: "dense", status: "searching", answer: "", sources: [], retrievalMs: null, done: null, error: null,
  }; // prettier-ignore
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

describe("rank flow layout", () => {
  it("places ranks in order and gathers distant ones in a last slot", () => {
    const hits = [makeHit(1), makeHit(2, { scores: { ...makeHit(2).scores, dense_rank: 28, bm25_rank: null } })];
    const { paths, height } = layoutRankFlow(hits);
    expect(paths[0]?.dense?.beyond).toBe(false);
    expect(paths[1]?.dense).toMatchObject({ rank: 28, beyond: true });
    expect(paths[1]?.bm25).toBeNull();
    expect(paths[0]!.final.y).toBeLessThan(paths[1]!.final.y);
    const oneFurther = layoutRankFlow([makeHit(1, { scores: { ...makeHit(1).scores, dense_rank: SOURCE_ROWS + 1 } })]);
    expect(oneFurther.paths[0]?.dense?.y).toBe(paths[1]?.dense?.y);
    for (const path of paths) expect(path.final.y).toBeLessThan(height);
  });
});

describe("formatting", () => {
  it("formats", () => {
    expect([formatMs(0.123), formatMs(12.34), formatMs(345.6), formatMs(2345), formatMs(61_000)]).toEqual([
      "0.12 ms", "12.3 ms", "346 ms", "2.3 s", "61 s",
    ]); // prettier-ignore
    expect([formatBytes(12), formatBytes(2048), formatBytes(50 * 1024 ** 2)]).toEqual(["12 B", "2.0 KB", "50 MB"]);
    expect([formatDelta(0.05), formatDelta(-0.05), formatDelta(0)]).toEqual(["+0.050", "−0.050", "±0.000"]);
    expect([metricLabel("recall@5"), metricLabel("mrr"), metricLabel("hit_rate@1")]).toEqual([
      "Recall@5",
      "MRR@10",
      "Hit rate@1",
    ]);
    expect([plural(1, "pass", "passes"), plural(1200, "chunk")]).toEqual(["1 pass", "1,200 chunks"]);
    expect(shortModel("BAAI/bge-small")).toBe("bge-small");
  });
});
