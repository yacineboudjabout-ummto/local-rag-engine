import { readEvents } from "@/lib/sse";
import type {
  BenchmarkDetail,
  BenchmarkRun,
  ChatEvent,
  ChatTurn,
  ChunkPage,
  CompareResponse,
  DatasetInfo,
  DocumentInfo,
  DocumentText,
  EvaluationDetail,
  EvaluationRun,
  LlmCheck,
  RetrievalParams,
  SearchResponse,
  Settings,
  SettingsUpdate,
  Stats,
  Strategy,
  UploadResult,
} from "@/types";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly code: string,
    readonly status: number,
    readonly details: unknown = null,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function send(path: string, init?: RequestInit): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, { cache: "no-store", ...init });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ApiError(`The backend at ${API_URL} is not reachable. Start it with: make backend`, "offline", 0);
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const error = body?.error;
    throw new ApiError(
      error?.message ?? `The server answered with status ${response.status}.`,
      error?.code ?? "http_error",
      response.status,
      error?.details,
    );
  }
  return response;
}

const get = async <T>(path: string, signal?: AbortSignal): Promise<T> => (await send(path, { signal })).json();

const write = (method: "POST" | "PUT", path: string, body: unknown, signal?: AbortSignal) =>
  send(path, { method, signal, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

const post = async <T>(path: string, body: unknown = {}): Promise<T> => (await write("POST", path, body)).json();

export interface ChatRequest {
  question: string;
  history: ChatTurn[];
  strategy: Strategy;
}

export const api = {
  stats: (signal?: AbortSignal) => get<Stats>("/api/stats", signal),

  documents: (signal?: AbortSignal) => get<DocumentInfo[]>("/api/documents", signal),
  chunks: (id: string, offset: number, limit: number, signal?: AbortSignal) =>
    get<ChunkPage>(`/api/documents/${encodeURIComponent(id)}/chunks?offset=${offset}&limit=${limit}`, signal),
  documentText: (id: string, signal?: AbortSignal) =>
    get<DocumentText>(`/api/documents/${encodeURIComponent(id)}/text`, signal),
  upload: async (files: File[]): Promise<UploadResult> => {
    const form = new FormData();
    for (const file of files) form.append("files", file);
    return (await send("/api/documents/upload", { method: "POST", body: form })).json();
  },
  deleteDocument: async (id: string): Promise<void> => {
    await send(`/api/documents/${encodeURIComponent(id)}`, { method: "DELETE" });
  },
  reindexDocument: (id: string) => post<DocumentInfo>(`/api/documents/${encodeURIComponent(id)}/reindex`),
  rebuildIndex: () => post<{ documents: number }>("/api/index/rebuild"),

  search: (query: string, strategy: Strategy, params: RetrievalParams) =>
    post<SearchResponse>("/api/retrieval/search", { query, strategy, params }),
  compare: (query: string, params: RetrievalParams) =>
    post<CompareResponse>("/api/retrieval/compare", { query, params }),

  chat: async function* (request: ChatRequest, signal: AbortSignal): AsyncGenerator<ChatEvent> {
    const response = await write("POST", "/api/chat", { ...request, stream: true }, signal);
    if (!response.body) throw new ApiError("The server sent no answer.", "empty_response", response.status);
    yield* readEvents<ChatEvent>(response.body);
  },

  datasets: (signal?: AbortSignal) => get<DatasetInfo[]>("/api/evaluation/datasets", signal),
  startEvaluation: (strategy: Strategy, dataset: string) =>
    post<EvaluationRun>("/api/evaluation/run", { strategy, dataset }),
  evaluations: (signal?: AbortSignal) => get<EvaluationRun[]>("/api/evaluation/results", signal),
  evaluation: (id: string, signal?: AbortSignal) => get<EvaluationDetail>(`/api/evaluation/results/${id}`, signal),

  startBenchmark: (repeats: number, dataset: string) => post<BenchmarkRun>("/api/benchmark/run", { repeats, dataset }),
  benchmarks: (signal?: AbortSignal) => get<BenchmarkRun[]>("/api/benchmark/results", signal),
  benchmark: (id: string, signal?: AbortSignal) => get<BenchmarkDetail>(`/api/benchmark/results/${id}`, signal),
  benchmarkExportUrl: (id: string, format: "json" | "csv" | "questions_csv") =>
    `${API_URL}/api/benchmark/results/${id}/export?format=${format}`,

  settings: (signal?: AbortSignal) => get<Settings>("/api/settings", signal),
  saveSettings: async (change: SettingsUpdate): Promise<Settings> =>
    (await write("PUT", "/api/settings", change)).json(),
  checkLlm: () => post<LlmCheck>("/api/settings/llm/check"),
};
