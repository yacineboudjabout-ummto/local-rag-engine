const integer = new Intl.NumberFormat("en-US");

export const formatCount = (value: number): string => integer.format(value);

export const plural = (count: number, singular: string, many = `${singular}s`): string =>
  `${formatCount(count)} ${count === 1 ? singular : many}`;

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  const units = ["KB", "MB", "GB"];
  let value = bytes / 1024;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${value.toFixed(value < 10 ? 1 : 0)} ${units[unit]}`;
}

export function formatMs(ms: number): string {
  if (ms >= 10_000) return `${(ms / 1000).toFixed(0)} s`;
  if (ms >= 1000) return `${(ms / 1000).toFixed(1)} s`;
  if (ms >= 100) return `${ms.toFixed(0)} ms`;
  if (ms >= 0.95) return `${ms.toFixed(1)} ms`;
  return `${ms.toFixed(2)} ms`;
}

export const formatScore = (value: number, digits = 3): string => value.toFixed(digits);

export const formatDelta = (value: number, digits = 3): string =>
  `${value > 0 ? "+" : value < 0 ? "−" : "±"}${Math.abs(value).toFixed(digits)}`;

export const formatDate = (iso: string): string =>
  new Date(iso).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

/** "BAAI/bge-small-en-v1.5" -> "bge-small-en-v1.5" */
export const shortModel = (name: string): string => name.split("/").at(-1) ?? name;

const METRIC_LABELS: Record<string, string> = {
  mrr: "MRR@10",
  "ndcg@10": "NDCG@10",
  context_precision: "Context precision",
  context_recall: "Context recall",
};

export function metricLabel(name: string): string {
  const known = METRIC_LABELS[name];
  if (known) return known;
  const [base = name, k] = name.split("@");
  const text = base.replace("_", " ");
  return `${text.charAt(0).toUpperCase()}${text.slice(1)}${k ? `@${k}` : ""}`;
}

const STAGE_LABELS: Record<string, string> = {
  preprocess: "Prepare query",
  embed_query: "Embed query",
  vector_search: "Vector search",
  bm25: "BM25 search",
  fusion: "Rank fusion",
  load_chunks: "Load passages",
  rerank: "Rerank",
  retrieval: "Search only",
  retrieval_total: "Retrieval, total",
  total: "Total",
  generation: "Generate answer",
  response_total: "Full response",
};

export const stageLabel = (name: string): string => STAGE_LABELS[name] ?? name;

/** Stages in the order they run. */
export const STAGE_ORDER = [
  "preprocess", "embed_query", "vector_search", "bm25", "fusion", "load_chunks", "rerank", "generation",
]; // prettier-ignore
