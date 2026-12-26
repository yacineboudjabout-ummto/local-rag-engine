/** Names for the generated API types, plus the shape of run results.
 *
 * `api.d.ts` is generated from the backend's OpenAPI schema (`make types`). Run results are free
 * form JSON in that schema, so they are described here by hand. */
import type { components } from "./api";

type Schemas = components["schemas"];

export type Strategy = Schemas["Strategy"];
export type DocumentInfo = Schemas["DocumentOut"];
export type ChunkInfo = Schemas["ChunkOut"];
export type ChunkPage = Schemas["ChunkPage"];
export type DocumentText = Schemas["DocumentTextOut"];
export type UploadResult = Schemas["UploadResponse"];
export type RejectedFile = Schemas["RejectedFile"];
export type SearchHit = Schemas["SearchHit"];
export type SearchResponse = Schemas["SearchResponse"];
export type CompareResponse = Schemas["CompareResponse"];
export type RetrievalParams = Required<Schemas["RetrievalParams"]>;
export type ChatTurn = Schemas["ChatTurn"];
export type DatasetInfo = Schemas["DatasetInfo"];
export type LlmCheck = Schemas["LLMCheckResponse"];

type Filled<T> = { [K in keyof T]-?: T[K] extends object | undefined ? Required<NonNullable<T[K]>> : T[K] };
export type Settings = Omit<Filled<Schemas["SettingsResponse"]>, "stale_reasons" | "reset_sections"> &
  Pick<Schemas["SettingsResponse"], "stale_reasons" | "reset_sections">;
export type SettingsSection = "embedding" | "reranker" | "chunking" | "retrieval" | "llm" | "evaluation";
export type SettingsUpdate = Partial<Pick<Settings, SettingsSection | "privacy">> & { llm_api_key?: string };

export interface Source {
  number: number;
  label: string;
  hit: SearchHit;
}

export type Scope = Schemas["Scope"];
export type Positions = NonNullable<SearchHit["positions"]>;
export type TextRange = Schemas["TextRange"];
export type Passage = Schemas["Passage"];
export type RankingsResponse = Schemas["RankingsResponse"];
export type LocateResponse = Schemas["LocateResponse"];
export type RunComparison = Schemas["RunComparison"];
export type DatasetDetail = Schemas["DatasetDetail"];
export type QuestionInput = Schemas["QuestionIn"];
export type ChunkPreview = Schemas["ChunkPreview"];
export type OrganizeInput = Schemas["OrganizeRequest"];
export type SearchModel = Schemas["SearchModel"];
export type Collection = Schemas["CollectionOut"];
export type Suggestion = Schemas["Suggestion"];
export type ConversationSummary = Schemas["ConversationSummary"];
export type Conversation = Schemas["ConversationOut"];
export type StoredExchange = Schemas["ExchangeOut"];

export interface StageEvent {
  type: "stage";
  stage: "dense" | "bm25" | "fused" | "reranked";
  ranking: { key: number; score: number }[];
  elapsed_ms: number;
}
export type SearchEvent = StageEvent | { type: "result"; response: SearchResponse };

export type ChatEvent =
  | { type: "query"; original: string; query: string; duration_ms: number }
  | StageEvent
  | { type: "sources"; strategy: Strategy; sources: Source[]; timings_ms: Record<string, number>; retrieval_ms: number }
  | { type: "token"; text: string }
  | {
      type: "done";
      answer: string;
      cited_sources: number[];
      removed_citations: number;
      insufficient_context: boolean;
      model: string | null;
      first_token_ms: number | null;
      generation_ms: number;
      total_ms: number;
    }
  | { type: "error"; code: string; message: string };

export type Metrics = Record<string, number>;

export interface LatencySummary {
  mean: number;
  std: number;
  p50: number;
  p95: number;
  samples: number;
}

export interface Interval {
  difference: number;
  low: number;
  high: number;
}

export interface StrategyOutcome {
  metrics: Metrics;
  by_category: Record<string, Metrics>;
  latency_ms: Record<string, LatencySummary>;
  versus_dense: Record<string, Interval> | null;
}

export interface BenchmarkResult {
  strategies: Record<Strategy, StrategyOutcome>;
  corpus: { documents: number; chunks: number; questions: number; fingerprint: string };
  protocol: {
    repeats: number;
    warmup_questions: number;
    query_cache: boolean;
    k_values: number[];
    context_k: number;
    rankings_changed_between_repeats: number;
  };
  params: RetrievalParams;
  models: { embedding: string; reranker: string };
  environment: {
    cpu: string;
    physical_cores: number;
    logical_cores: number;
    memory_gb: number;
    gpu: string | null;
    device: string;
    torch_threads: number;
    os: string;
    kernel: string;
    python: string;
    packages: Record<string, string | null>;
  };
  questions: {
    id: string;
    question: string;
    category: string;
    relevant_chunks: string[];
    strategies: Record<Strategy, { retrieved_chunks: string[]; metrics: Metrics }>;
  }[];
}

export interface EvaluatedQuestion {
  id: string;
  question: string;
  category: string;
  expected_answer: string | null;
  relevant_chunks: string[];
  retrieved_chunks: string[];
  metrics: Metrics;
  retrieval_ms: number;
  answer?: string;
  answer_error?: string;
  faithfulness?: number | null;
  judge_problem?: string;
  statements?: { statement: string; supported: boolean }[];
}

export interface EvaluationResult {
  strategy: Strategy;
  metrics: Metrics;
  by_category: Record<string, Metrics>;
  latency_ms: Record<string, LatencySummary>;
  generation: {
    status: "measured" | "unavailable";
    reason: string | null;
    faithfulness: number | null;
    judged_answers?: number;
    judge_accuracy?: number | null;
    control_statements?: number;
    generated_answers?: number;
    failed_answers?: number;
    answers_with_citations?: number;
    removed_citations?: number;
    declined_answers?: number;
    model?: string;
    judge_model?: string;
  };
  corpus: { documents: number; chunks: number; questions: number };
  context_k: number;
  questions: EvaluatedQuestion[];
}

type BaseRun = Omit<Schemas["RunSummary"], "summary">;

export type BenchmarkSummary = Record<Strategy, { metrics: Metrics; retrieval_ms: number; total_ms: number }>;
export interface EvaluationSummary {
  strategy: Strategy;
  metrics: Metrics;
  faithfulness: number | null;
  retrieval_ms: number;
}

export type BenchmarkRun = BaseRun & { summary: BenchmarkSummary | null };
export type EvaluationRun = BaseRun & { summary: EvaluationSummary | null };
export type BenchmarkDetail = BenchmarkRun & { result: BenchmarkResult | null };
export type EvaluationDetail = EvaluationRun & { result: EvaluationResult | null };

export type Health = Schemas["HealthResponse"];
export type Stats = Omit<Schemas["StatsResponse"], "latest_evaluation" | "latest_benchmark" | "queries"> & {
  queries: { total: number; searches: number; chats: number; last_24h: number };
  latest_evaluation: EvaluationRun | null;
  latest_benchmark: BenchmarkRun | null;
};
