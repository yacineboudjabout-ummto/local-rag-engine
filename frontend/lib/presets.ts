import type { Settings, Strategy } from "@/types";

type Retrieval = Settings["retrieval"];
export type PresetName = "fast" | "balanced" | "thorough";

/** What each preset sets. Weights and depths are left alone. */
export const PRESETS: Record<PresetName, { strategy: Strategy; rerank_candidates: number; final_top_k: number }> = {
  fast: { strategy: "hybrid", rerank_candidates: 20, final_top_k: 5 },
  balanced: { strategy: "hybrid_rerank", rerank_candidates: 20, final_top_k: 5 },
  thorough: { strategy: "hybrid_rerank", rerank_candidates: 40, final_top_k: 8 },
};
export const PRESET_NAMES = Object.keys(PRESETS) as PresetName[];

export interface Change {
  key: keyof (typeof PRESETS)["fast"];
  from: string | number;
  to: string | number;
}

/** The differences a preset would make, so it can say so before it is chosen. */
export function changesOf(name: PresetName, current: Retrieval): Change[] {
  const preset = PRESETS[name];
  return (
    (Object.keys(preset) as Change["key"][])
      .filter((key) => preset[key] !== current[key])
      // Without reranking the number of candidates has no effect.
      .filter((key) => key !== "rerank_candidates" || preset.strategy === "hybrid_rerank")
      .map((key) => ({ key, from: current[key], to: preset[key] }))
  );
}

export const presetOf = (current: Retrieval): PresetName | null =>
  PRESET_NAMES.find((name) => changesOf(name, current).length === 0) ?? null;

export type LanguagesName = "english" | "several";

/** The two search models that belong together. The numbers behind them are in docs/evaluation.md. */
export const LANGUAGES: Record<LanguagesName, { embedding: string; reranker: string }> = {
  english: { embedding: "BAAI/bge-small-en-v1.5", reranker: "cross-encoder/ms-marco-MiniLM-L6-v2" },
  several: { embedding: "intfloat/multilingual-e5-small", reranker: "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1" },
};
export const LANGUAGES_NAMES = Object.keys(LANGUAGES) as LanguagesName[];

export const languagesOf = (settings: Pick<Settings, "embedding" | "reranker">): LanguagesName | null =>
  LANGUAGES_NAMES.find(
    (name) =>
      LANGUAGES[name].embedding === settings.embedding.model && LANGUAGES[name].reranker === settings.reranker.model,
  ) ?? null;
