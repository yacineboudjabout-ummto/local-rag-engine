import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { compareRankings, fuse } from "@/lib/fusion";

const cases: { dense: number[]; bm25: number[]; k: number; weights: [number, number]; expected: number[] }[] =
  JSON.parse(readFileSync("../backend/tests/fixtures/fusion-cases.json", "utf8"));

describe("fusion in the browser", () => {
  it("gives the same order as the backend", () => {
    expect(cases.length).toBeGreaterThan(20);
    for (const { dense, bm25, k, weights, expected } of cases) {
      expect(fuse(dense, bm25, { k, dense: weights[0], bm25: weights[1] })).toEqual(expected);
    }
  });

  it("applies depth, candidates and known scores like a search", () => {
    const rankings = compareRankings(
      { dense: [1, 2, 3, 4], bm25: [4, 9] },
      { 1: 0.1, 2: 0.9, 4: 0.5 },
      {
        dense_top_k: 3,
        bm25_top_k: 30,
        rrf_k: 60,
        dense_weight: 1,
        bm25_weight: 1,
        rerank_candidates: 3,
        final_top_k: 2,
      },
    );
    expect(rankings.dense).toEqual([1, 2, 3]); // the fourth is beyond the depth
    expect(rankings.hybrid).toEqual([1, 4, 2, 9, 3]);
    expect(rankings.hybrid_rerank).toEqual([2, 4, 1]);
    expect(rankings.unscored).toEqual([]);
  });

  it("names the candidates whose score is still missing", () => {
    const params = {
      dense_top_k: 5,
      bm25_top_k: 5,
      rrf_k: 60,
      dense_weight: 1,
      bm25_weight: 0,
      rerank_candidates: 3,
      final_top_k: 2,
    };
    const rankings = compareRankings({ dense: [1, 2, 3], bm25: [] }, { 1: 0.5 }, params);
    expect(rankings.unscored).toEqual([2, 3]);
    expect(rankings.hybrid_rerank).toEqual([1]);
  });
});
