import { vi } from "vitest";
import type { DocumentInfo, SearchHit, SearchResponse, Settings, Strategy } from "@/types";

type Handler = (request: { method: string; url: URL; body: unknown }) => unknown;

/** Replaces the backend. Keys are "METHOD /path"; a handler may return a Response or JSON data. */
export function stubApi(handlers: Record<string, Handler>) {
  const calls: { key: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: string, init: RequestInit = {}) => {
      const url = new URL(input);
      const method = init.method ?? "GET";
      const body = typeof init.body === "string" ? JSON.parse(init.body) : init.body;
      const key = `${method} ${url.pathname}`;
      const handler = handlers[key];
      if (!handler) throw new Error(`Unexpected request: ${key}`);
      calls.push({ key, body });
      const result = await handler({ method, url, body });
      return result instanceof Response ? result : Response.json(result);
    }),
  );
  return calls;
}

export const errorResponse = (status: number, code: string, message: string, details: unknown = null) =>
  Response.json({ error: { code, message, details } }, { status });

/** Delivers text in small pieces, cutting through events and multi-byte characters. */
export function streamOf(text: string, size = 7): ReadableStream<Uint8Array> {
  const bytes = new TextEncoder().encode(text);
  let offset = 0;
  return new ReadableStream({
    pull(controller) {
      if (offset >= bytes.length) return controller.close();
      controller.enqueue(bytes.slice(offset, offset + size));
      offset += size;
    },
  });
}

export const sse = (events: { type: string }[]): string =>
  events.map((event) => `event: ${event.type}\ndata: ${JSON.stringify(event)}\n\n`).join("");

export function makeHit(rank: number, overrides: Partial<SearchHit> = {}): SearchHit {
  return {
    key: rank,
    rank,
    score: 1 / rank,
    chunk_id: `doc_1_${rank}`,
    document_id: "doc_1",
    filename: "manual.pdf",
    page_number: rank,
    section: "Chapter",
    chunk_index: rank,
    text: `Text of passage ${rank}`,
    scores: {
      dense_score: 0.8,
      dense_rank: rank,
      bm25_score: 3.2,
      bm25_rank: rank + 1,
      rrf_score: 0.03,
      rrf_rank: rank,
      rerank_score: 5.5,
    },
    ...overrides,
  };
}

export const PARAMS = {
  dense_top_k: 30,
  bm25_top_k: 30,
  rrf_k: 60,
  dense_weight: 1,
  bm25_weight: 1,
  rerank_candidates: 20,
  final_top_k: 5,
};

export function makeResponse(strategy: Strategy, hits: SearchHit[], indexSize = 40): SearchResponse {
  return {
    query: "q",
    strategy,
    params: PARAMS,
    hits,
    timings_ms: { preprocess: 0.1, bm25: 0.3 },
    total_ms: 1.5,
    index_size: indexSize,
  };
}

export const SETTINGS: Settings = {
  embedding: { model: "BAAI/bge-small-en-v1.5", batch_size: 32 },
  reranker: { model: "cross-encoder/ms-marco-MiniLM-L6-v2", batch_size: 16 },
  chunking: { chunk_size: 220, chunk_overlap: 40 },
  retrieval: { ...PARAMS, strategy: "hybrid_rerank" },
  llm: {
    provider: "none",
    model: "",
    base_url: "http://127.0.0.1:11434",
    temperature: 0.1,
    max_tokens: 768,
    context_window: 4096,
    stream: true,
    timeout_seconds: 180,
    min_relevance: null,
    rewrite_follow_ups: true,
  },
  evaluation: {
    k_values: [1, 3, 5, 10],
    faithfulness_enabled: true,
    max_generated_answers: 10,
    judge_model: "",
    benchmark_repeats: 3,
  },
  privacy: { store_conversations: null },
  llm_api_key_set: false,
  index_stale: false,
  stale_reasons: [],
  stale_documents: 0,
  reset_sections: [],
  index_embedding_model: null,
  unsuited_documents: 0,
};

export function makeDocument(overrides: Partial<DocumentInfo> = {}): DocumentInfo {
  return {
    id: "doc_1",
    filename: "manual.pdf",
    file_type: "pdf",
    size_bytes: 2048,
    title: "The Manual",
    status: "ready",
    stage: null,
    progress: 1,
    error: null,
    page_count: 3,
    chunk_count: 12,
    token_count: 900,
    embedding_model: "BAAI/bge-small-en-v1.5",
    metadata: {},
    collections: [],
    tags: [],
    created_at: "2026-01-01T10:00:00Z",
    updated_at: "2026-01-01T10:00:00Z",
    indexed_at: "2026-01-01T10:00:00Z",
    ...overrides,
  };
}
