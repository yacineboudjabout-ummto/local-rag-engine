"use client";

import { NumberField } from "@/components/ui/fields";
import type { RetrievalParams, Strategy } from "@/types";

type Key = keyof RetrievalParams;

interface Spec {
  key: Key;
  label: string;
  hint: string;
  min: number;
  max: number;
  step?: number;
  used: (strategy: Strategy | "compare") => boolean;
}

const fused = (strategy: string) => strategy !== "dense" && strategy !== "bm25";

export const PARAM_SPECS: Spec[] = [
  { key: "final_top_k", label: "Results", hint: "Passages to return", min: 1, max: 100, used: () => true },
  { key: "dense_top_k", label: "Dense depth", hint: "Passages taken from vector search", min: 1, max: 500, used: (s) => s !== "bm25" },
  { key: "bm25_top_k", label: "BM25 depth", hint: "Passages taken from keyword search", min: 1, max: 500, used: (s) => s !== "dense" },
  { key: "dense_weight", label: "Dense weight", hint: "Influence in the fusion, 0 turns it off", min: 0, max: 10, step: 0.1, used: fused },
  { key: "bm25_weight", label: "BM25 weight", hint: "Influence in the fusion, 0 turns it off", min: 0, max: 10, step: 0.1, used: fused },
  { key: "rrf_k", label: "RRF constant", hint: "Higher values flatten the lead of top ranks", min: 1, max: 1000, used: fused },
  { key: "rerank_candidates", label: "Rerank candidates", hint: "More is slower but misses less", min: 1, max: 200, used: (s) => s === "hybrid_rerank" || s === "compare" },
]; // prettier-ignore

export function paramsValid(params: RetrievalParams): boolean {
  const inRange = PARAM_SPECS.every(({ key, min, max }) => params[key] >= min && params[key] <= max);
  return inRange && params.dense_weight + params.bm25_weight > 0;
}

interface Props {
  params: RetrievalParams;
  onChange: (params: RetrievalParams) => void;
  strategy: Strategy | "compare";
}

export function ParamsForm({ params, onChange, strategy }: Props) {
  return (
    <>
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4">
        {PARAM_SPECS.filter((spec) => spec.used(strategy)).map((spec) => (
          <NumberField
            key={spec.key}
            label={spec.label}
            hint={spec.hint}
            min={spec.min}
            max={spec.max}
            step={spec.step}
            value={params[spec.key]}
            onChange={(value) => onChange({ ...params, [spec.key]: value })}
          />
        ))}
      </div>
      {params.dense_weight + params.bm25_weight === 0 && (
        <p className="mt-3 text-sm text-bad">At least one of the two weights has to be above 0.</p>
      )}
    </>
  );
}
