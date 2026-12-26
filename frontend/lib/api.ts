import { readEvents } from "@/lib/sse";
import type {
  BenchmarkDetail,
  BenchmarkRun,
  ChatEvent,
  ChatTurn,
  ChunkPage,
  ChunkPreview,
  Collection,
  CompareResponse,
  Conversation,
  ConversationSummary,
  DatasetDetail,
  DatasetInfo,
  DocumentInfo,
  DocumentText,
  EvaluationDetail,
  EvaluationRun,
  LlmCheck,
  LocateResponse,
  OrganizeInput,
  Passage,
  QuestionInput,
  RankingsResponse,
  RunComparison,
  RetrievalParams,
  Scope,
  SearchEvent,
  SearchResponse,
  SearchModel,
  Settings,
  SettingsUpdate,
  Health,
  Stats,
  Strategy,
  Suggestion,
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

const write = (method: "POST" | "PUT" | "PATCH", path: string, body: unknown, signal?: AbortSignal) =>
  send(path, { method, signal, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

const post = async <T>(path: string, body: unknown = {}): Promise<T> => (await write("POST", path, body)).json();

export interface ChatRequest {
  question: string;
  strategy?: Strategy;
  scope?: Scope;
  /** For private questions only. A stored conversation has its own history. */
  history?: ChatTurn[];
  conversation_id?: string;
  exchange_id?: string;
  replace_from?: string;
  model?: string;
}

export const api = {
  health: (signal?: AbortSignal) => get<Health>("/api/health", signal),
  stats: (signal?: AbortSignal) => get<Stats>("/api/stats", signal),

  documents: (signal?: AbortSignal) => get<DocumentInfo[]>("/api/documents", signal),
  chunks: (id: string, offset: number, limit: number, signal?: AbortSignal) =>
    get<ChunkPage>(`/api/documents/${encodeURIComponent(id)}/chunks?offset=${offset}&limit=${limit}`, signal),
  documentText: (id: string, signal?: AbortSignal) =>
    get<DocumentText>(`/api/documents/${encodeURIComponent(id)}/text`, signal),
  /** One request per file: the server limits how many it takes at once, and a file that it
   * refuses does not affect the others. */
  upload: async (files: File[]): Promise<UploadResult> => {
    const result: UploadResult = { accepted: [], rejected: [] };
    for (const file of files) {
      const form = new FormData();
      form.append("files", file);
      try {
        const answer: UploadResult = await (await send("/api/documents/upload", { method: "POST", body: form })).json();
        result.accepted.push(...answer.accepted);
      } catch (error) {
        if (!(error instanceof ApiError) || error.status === 0) throw error;
        result.rejected.push({ filename: file.name, code: error.code, message: error.message });
      }
    }
    return result;
  },
  /** `keepalive` lets the request finish although the page is being closed. */
  deleteDocument: async (id: string, keepalive = false): Promise<void> => {
    await send(`/api/documents/${encodeURIComponent(id)}`, { method: "DELETE", keepalive });
  },
  organize: async (ids: string[], change: Omit<Partial<OrganizeInput>, "document_ids">): Promise<void> => {
    await write("POST", "/api/documents/organize", { document_ids: ids, ...change });
  },
  previewChunks: async (
    id: string,
    chunking: { chunk_size: number; chunk_overlap: number },
    signal?: AbortSignal,
  ): Promise<ChunkPreview> =>
    (await write("POST", `/api/documents/${encodeURIComponent(id)}/preview`, chunking, signal)).json(),
  createCollection: (name: string) => post<Collection>("/api/collections", { name }),
  renameCollection: async (id: string, name: string): Promise<Collection> =>
    (await write("PATCH", `/api/collections/${encodeURIComponent(id)}`, { name })).json(),
  deleteCollection: async (id: string): Promise<void> => {
    await send(`/api/collections/${encodeURIComponent(id)}`, { method: "DELETE" });
  },
  searchModels: (signal?: AbortSignal) => get<SearchModel[]>("/api/models", signal),
  deleteAllConversations: async (): Promise<{ conversations: number; backups: number }> =>
    (await send("/api/conversations", { method: "DELETE" })).json(),
  reindexDocument: (id: string) => post<DocumentInfo>(`/api/documents/${encodeURIComponent(id)}/reindex`),
  rebuildIndex: () => post<{ documents: number }>("/api/index/rebuild"),

  addExamples: () => post<UploadResult>("/api/documents/examples"),
  suggestions: (signal?: AbortSignal) => get<Suggestion[]>("/api/suggestions", signal),
  originalUrl: (id: string, download = false) =>
    `${API_URL}/api/documents/${encodeURIComponent(id)}/original${download ? "?download=true" : ""}`,
  /** What the positions of a file without pages refer to. */
  readingText: async (id: string, signal?: AbortSignal): Promise<string> =>
    (await send(`/api/documents/${encodeURIComponent(id)}/reading`, { signal })).text(),
  document: (id: string, signal?: AbortSignal) => get<DocumentInfo>(`/api/documents/${encodeURIComponent(id)}`, signal),
  collections: (signal?: AbortSignal) => get<Collection[]>("/api/collections", signal),

  conversations: (query: string, signal?: AbortSignal) =>
    get<ConversationSummary[]>(`/api/conversations${query ? `?query=${encodeURIComponent(query)}` : ""}`, signal),
  conversation: (id: string, signal?: AbortSignal) =>
    get<Conversation>(`/api/conversations/${encodeURIComponent(id)}`, signal),
  createConversation: (scope?: Scope) => post<ConversationSummary>("/api/conversations", { scope }),
  renameConversation: async (id: string, title: string): Promise<ConversationSummary> =>
    (await write("PATCH", `/api/conversations/${encodeURIComponent(id)}`, { title })).json(),
  deleteConversation: async (id: string): Promise<void> => {
    await send(`/api/conversations/${encodeURIComponent(id)}`, { method: "DELETE" });
  },
  conversationExportUrl: (id: string) => `${API_URL}/api/conversations/${encodeURIComponent(id)}/export`,

  /** A search that reports its stages while it runs, for when there is no language model. */
  followSearch: async function* (
    request: { query: string; strategy?: Strategy; scope?: Scope; params?: RetrievalParams },
    signal: AbortSignal,
  ): AsyncGenerator<SearchEvent> {
    const response = await write("POST", "/api/retrieval/stream", request, signal);
    if (!response.body) throw new ApiError("The server sent no result.", "empty_response", response.status);
    yield* readEvents<SearchEvent>(response.body);
  },

  rankings: (query: string) => post<RankingsResponse>("/api/retrieval/rankings", { query }),
  rerank: (query: string, keys: number[]) =>
    post<{ scores: Record<number, number>; duration_ms: number }>("/api/retrieval/rerank", { query, keys }),
  passages: (keys: number[]) => post<Passage[]>("/api/retrieval/passages", { keys }),
  locate: (query: string, chunkId: string) =>
    post<LocateResponse>("/api/retrieval/locate", { query, chunk_id: chunkId }),

  dataset: (key: string, signal?: AbortSignal) =>
    get<DatasetDetail>(`/api/evaluation/datasets/${encodeURIComponent(key)}`, signal),
  addQuestion: (key: string, question: QuestionInput) =>
    post<DatasetDetail>(`/api/evaluation/datasets/${encodeURIComponent(key)}/questions`, question),
  removeQuestion: async (key: string, id: string): Promise<DatasetDetail> =>
    (
      await send(`/api/evaluation/datasets/${encodeURIComponent(key)}/questions/${encodeURIComponent(id)}`, {
        method: "DELETE",
      })
    ).json(),
  compareRuns: (kind: "evaluation" | "benchmark", before: string, after: string, strategy?: Strategy) =>
    post<RunComparison>(`/api/${kind}/compare`, { before, after, strategy }),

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
  checkLlm: () => post<LlmCheck>("/api/settings/llm/check", null),
  /** Looks at a server without saving it. */
  tryLlm: (provider: "ollama" | "openai", base_url: string) =>
    post<LlmCheck>("/api/settings/llm/check", { provider, base_url }),
};
