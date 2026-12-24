import { FileText } from "lucide-react";
import { formatScore } from "@/lib/format";
import type { SearchHit } from "@/types";

export function PassageOrigin({ hit }: { hit: Pick<SearchHit, "filename" | "page_number" | "section"> }) {
  return (
    <div className="flex min-w-0 items-start gap-1.5 text-sm">
      <FileText className="mt-0.5 size-4 shrink-0 text-ink-2" aria-hidden />
      <p className="min-w-0 break-words">
        <span className="font-medium">{hit.filename}</span>
        {hit.page_number !== null && <span>, page {hit.page_number}</span>}
        {hit.section && <span className="block text-xs text-ink-2">{hit.section}</span>}
      </p>
    </div>
  );
}

/** What each stage thought of the passage. Stages that did not return it are left out. */
export function ScoreList({ hit }: { hit: SearchHit }) {
  const { scores } = hit;
  const rows = [
    { name: "Dense", color: "var(--dense)", rank: scores.dense_rank, score: scores.dense_score, digits: 3 },
    { name: "BM25", color: "var(--bm25)", rank: scores.bm25_rank, score: scores.bm25_score, digits: 2 },
    { name: "Fused", color: "var(--hybrid)", rank: scores.rrf_rank, score: scores.rrf_score, digits: 4 },
    { name: "Reranker", color: "var(--rerank)", rank: null, score: scores.rerank_score, digits: 2 },
  ].filter((row) => typeof row.score === "number");
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-2">
      {rows.map((row) => (
        <li key={row.name} className="flex items-center gap-1.5 tabular-nums">
          <span aria-hidden className="size-2 rounded-full" style={{ background: row.color }} />
          {row.name} <span className="text-ink">{formatScore(row.score as number, row.digits)}</span>
          {row.rank != null && <span>(rank {row.rank})</span>}
        </li>
      ))}
    </ul>
  );
}
