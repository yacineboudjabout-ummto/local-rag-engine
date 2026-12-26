"use client";

import { useCallback, useState } from "react";
import { useT } from "@/components/providers/i18n";
import { PassageStrip } from "@/components/reader/passage-strip";
import { controlLook } from "@/components/ui/fields";
import { StrategyDot } from "@/components/ui/strategy";
import { useResource } from "@/hooks/use-resource";
import { api } from "@/lib/api";
import { placeOf } from "@/lib/citations";
import type { Rankings } from "@/lib/fusion";
import type { LocateResponse, RetrievalParams, Strategy } from "@/types";

interface Props {
  located: LocateResponse;
  rankings: Rankings;
  params: RetrievalParams;
  /** Passages that contain a word of the question. */
  matching: number;
}

/** One stage: where the passage stands, where the stage cuts off, and what that means. */
function Stage({
  strategy,
  rank,
  total,
  cut,
  text,
  out,
}: {
  strategy: Strategy;
  rank: number | null;
  total: number;
  cut: number | null;
  text: string;
  out: boolean;
}) {
  const t = useT();
  // On a scale by order of magnitude: rank 3 and rank 30 differ more than rank 300 and 330.
  const place = (value: number) => `${(Math.log(Math.min(value, total)) / Math.log(Math.max(total, 2))) * 100}%`;
  return (
    <li className={`border-t border-line py-2.5 first:border-0 ${out ? "font-bold" : ""}`}>
      <div className="flex items-baseline justify-between gap-3">
        <span className="flex items-baseline gap-2">
          <StrategyDot strategy={strategy} />
          {strategy === "hybrid_rerank" ? t("found.reranked") : t(`strategy.${strategy}`)}
        </span>
        <span className="tabular-nums">{rank ? t("why.rank", { rank, total }) : t("why.missing")}</span>
      </div>
      <div aria-hidden dir="ltr" className="relative my-2 h-1.5 rounded-full bg-raised">
        {cut !== null && cut < total && (
          <i className="absolute -top-1 h-3.5 w-0.5 bg-ink" style={{ left: place(cut) }} />
        )}
        {rank && (
          <i
            className="absolute -top-1 h-3.5 w-1.5 -translate-x-1/2 rounded-full"
            style={{ left: place(rank), background: `var(--${strategy === "hybrid_rerank" ? "rerank" : strategy})` }}
          />
        )}
      </div>
      <p className={`text-sm ${out ? "" : "text-ink-2"}`}>{text}</p>
    </li>
  );
}

/** Why a passage is in the result, or at which stage it was lost. */
export function StagesPanel({ located, rankings, params, matching }: Props) {
  const t = useT();
  const { passage, dense_rank: dense, bm25_rank: bm25, shared_words: shared, index_size: size } = located;
  const at = (ranking: number[]) => ranking.indexOf(passage.key) + 1 || null;
  const fused = at(rankings.hybrid);
  const final = at(rankings.hybrid_rerank);
  const inResult = final !== null && final <= params.final_top_k;
  const candidates = Math.min(params.rerank_candidates, rankings.hybrid.length);
  const words = shared.join(", ");
  // Exactly one stage is the one that lost it.
  const lost = inResult ? null : fused === null ? "start" : fused > candidates ? "fusion" : "rerank";
  return (
    <div>
      <h2 className="text-lg font-bold">{t(inResult ? "why.title" : "why.titleNot")}</h2>
      <p className="mt-1 text-sm">
        <span className="font-bold" dir="auto">
          {passage.section?.split(" > ").at(-1) ?? passage.filename}
        </span>
        <span className="block text-ink-2">{placeOf(passage, t)}</span>
      </p>
      <ol className="mt-3">
        <Stage
          strategy="dense"
          rank={dense}
          total={size}
          cut={params.dense_top_k}
          out={false}
          text={t(dense !== null && dense <= params.dense_top_k ? "why.denseIn" : "why.denseOut", {
            depth: params.dense_top_k,
          })}
        />
        <Stage
          strategy="bm25"
          rank={bm25}
          total={Math.max(matching, bm25 ?? 1)}
          cut={params.bm25_top_k}
          out={false}
          text={
            bm25 === null
              ? t("why.bm25None")
              : t(bm25 <= params.bm25_top_k ? "why.bm25In" : "why.bm25Out", { words, depth: params.bm25_top_k })
          }
        />
        <Stage
          strategy="hybrid"
          rank={fused}
          total={rankings.hybrid.length}
          cut={candidates}
          out={lost === "start" || lost === "fusion"}
          text={t(fused === null ? "why.fusedNone" : fused <= candidates ? "why.fusedIn" : "why.fusedOut", {
            count: candidates,
          })}
        />
        <Stage
          strategy="hybrid_rerank"
          rank={final}
          total={candidates}
          cut={params.final_top_k}
          out={lost === "rerank"}
          text={t(final === null ? "why.finalNone" : inResult ? "why.finalIn" : "why.finalOut", {
            count: params.final_top_k,
          })}
        />
      </ol>
      <h3 className="mt-4 mb-2 text-sm font-bold">{t("why.text")}</h3>
      <PassageStrip key={passage.chunk_id} passage={passage} color="var(--rerank)" />
    </div>
  );
}

/** Any passage of the library, also one that no search has found. */
export function PassagePicker({ onPick }: { onPick: (chunkId: string) => void }) {
  const t = useT();
  const [documentId, setDocumentId] = useState("");
  const documents = useResource(api.documents);
  const load = useCallback((signal: AbortSignal) => api.chunks(documentId, 0, 200, signal), [documentId]);
  const chunks = useResource(documentId ? load : null);
  const look = `${controlLook} h-9 w-full text-sm`;
  return (
    <details className="mt-5 border-t border-line pt-3 text-sm">
      <summary className="font-bold">{t("why.find")}</summary>
      <div className="mt-3 space-y-2">
        <select
          aria-label={t("why.document")}
          value={documentId}
          onChange={(e) => setDocumentId(e.target.value)}
          className={look}
        >
          <option value="">{t("why.document")}…</option>
          {documents.data?.map((document) => (
            <option key={document.id} value={document.id}>
              {document.filename}
            </option>
          ))}
        </select>
        {chunks.data && (
          <select
            aria-label={t("why.passage")}
            defaultValue=""
            onChange={(e) => e.target.value && onPick(e.target.value)}
            className={look}
          >
            <option value="">{t("why.passage")}…</option>
            {chunks.data.items.map((chunk) => (
              <option key={chunk.id} value={chunk.id}>
                {chunk.section?.split(" > ").at(-1) ?? ""}: {chunk.text.slice(0, 60)}
              </option>
            ))}
          </select>
        )}
      </div>
    </details>
  );
}
