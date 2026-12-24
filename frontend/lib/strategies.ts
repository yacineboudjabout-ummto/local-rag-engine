import type { Strategy } from "@/types";

export const STRATEGIES: readonly Strategy[] = ["dense", "bm25", "hybrid", "hybrid_rerank"];

interface StrategyStyle {
  label: string;
  color: string;
  description: string;
}

export const STRATEGY: Record<Strategy, StrategyStyle> = {
  dense: {
    label: "Dense",
    color: "var(--dense)",
    description: "Finds passages with a similar meaning, even if they use other words.",
  },
  bm25: {
    label: "BM25",
    color: "var(--bm25)",
    description: "Finds passages that contain the same words. Best for codes and names.",
  },
  hybrid: {
    label: "Hybrid",
    color: "var(--hybrid)",
    description: "Runs both and merges the two rankings by position.",
  },
  hybrid_rerank: {
    label: "Hybrid + reranking",
    color: "var(--rerank)",
    description: "Lets a cross-encoder read the best merged candidates and reorder them.",
  },
};

export const CATEGORY: Record<string, { label: string; description: string }> = {
  semantic: { label: "Reworded", description: "Asked in different words than the document uses" },
  keyword: { label: "Exact term", description: "Depends on a code, command, name or number" },
  mixed: { label: "Mixed", description: "Shares some words with the document" },
  multi: { label: "Two passages", description: "Needs two passages to answer" },
};
