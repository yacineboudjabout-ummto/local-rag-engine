import type { Strategy } from "@/types";

export const STRATEGIES: readonly Strategy[] = ["dense", "bm25", "hybrid", "hybrid_rerank"];

/** Colour means which strategy produced something. The names are in the dictionaries. */
export const STRATEGY: Record<Strategy, { color: string }> = {
  dense: { color: "var(--dense)" },
  bm25: { color: "var(--bm25)" },
  hybrid: { color: "var(--hybrid)" },
  hybrid_rerank: { color: "var(--rerank)" },
};

export type Category = "semantic" | "keyword" | "mixed" | "multi";
