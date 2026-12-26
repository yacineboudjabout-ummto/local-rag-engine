import type { MessageKey, Translator } from "@/lib/i18n";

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

/** "BAAI/bge-small-en-v1.5" -> "bge-small-en-v1.5" */
export const shortModel = (name: string): string => name.split("/").at(-1) ?? name;

const METRICS: Record<string, MessageKey> = {
  recall: "metric.recall",
  precision: "metric.precision",
  hit_rate: "metric.hit_rate",
  context_precision: "metric.context_precision",
  context_recall: "eval.contextRecall",
};

/** "recall@5" -> "Recall@5". MRR and NDCG have the same name in every language. */
export function metricLabel(name: string, t: Translator): string {
  if (name === "mrr") return "MRR@10";
  const [base = name, k] = name.split("@");
  const key = METRICS[base];
  return `${key ? t(key) : base.toUpperCase()}${k ? `@${k}` : ""}`;
}

/** Stages in the order they run. */
export const STAGE_ORDER = [
  "preprocess", "embed_query", "vector_search", "bm25", "fusion", "load_chunks", "rerank", "generation",
]; // prettier-ignore
