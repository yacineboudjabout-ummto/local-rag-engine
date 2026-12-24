"use client";

import { useCallback, useState } from "react";
import { Button } from "@/components/ui/button";
import { ErrorNotice, Loading } from "@/components/ui/feedback";
import { useResource } from "@/hooks/use-resource";
import { api } from "@/lib/api";
import { formatBytes, formatCount, formatDate, shortModel } from "@/lib/format";
import type { DocumentInfo } from "@/types";

const PAGE = 20;

function Chunks({ document }: { document: DocumentInfo }) {
  const [offset, setOffset] = useState(0);
  const load = useCallback(
    (signal: AbortSignal) => api.chunks(document.id, offset, PAGE, signal),
    [document.id, offset],
  );
  const { data, error, loading } = useResource(load);
  return (
    <div className="space-y-3">
      <ErrorNotice error={error} />
      {loading && <Loading />}
      {data?.items.map((chunk) => (
        <article key={chunk.id} className="rounded-md bg-plane p-4">
          <header className="mb-2 flex flex-wrap justify-between gap-x-4 text-xs text-ink-2">
            <span>
              Chunk {chunk.chunk_index + 1}
              {chunk.page_number !== null && `, page ${chunk.page_number}`}
            </span>
            <span className="tabular-nums">{formatCount(chunk.token_count)} tokens</span>
            {chunk.section && <span className="w-full">{chunk.section}</span>}
          </header>
          <p className="text-sm break-words whitespace-pre-wrap">{chunk.text}</p>
        </article>
      ))}
      {data && data.total > PAGE && (
        <div className="flex items-center justify-between text-sm text-ink-2">
          <Button disabled={offset === 0} onClick={() => setOffset(offset - PAGE)}>
            Previous
          </Button>
          <span className="tabular-nums">
            {offset + 1} to {Math.min(offset + PAGE, data.total)} of {data.total}
          </span>
          <Button disabled={offset + PAGE >= data.total} onClick={() => setOffset(offset + PAGE)}>
            Next
          </Button>
        </div>
      )}
    </div>
  );
}

function ExtractedText({ document }: { document: DocumentInfo }) {
  const load = useCallback((signal: AbortSignal) => api.documentText(document.id, signal), [document.id]);
  const { data, error, loading } = useResource(load);
  return (
    <div className="space-y-3 text-sm">
      <ErrorNotice error={error} />
      {loading && <Loading />}
      {data?.sections.map((block, index) => {
        const previous = data.sections[index - 1];
        const newPage = block.page_number !== null && block.page_number !== previous?.page_number;
        const newSection = Boolean(block.section) && block.section !== previous?.section;
        return (
          <div key={index}>
            {newPage && (
              <p className="mt-5 mb-3 border-b border-line pb-1 text-xs text-ink-2">Page {String(block.page_number)}</p>
            )}
            {newSection && <p className="mt-4 mb-1 font-semibold">{String(block.section)}</p>}
            <p className={`break-words whitespace-pre-wrap ${block.kind === "code" ? "font-mono text-xs" : ""}`}>
              {String(block.text)}
            </p>
          </div>
        );
      })}
    </div>
  );
}

export function DocumentDetails({ document }: { document: DocumentInfo }) {
  const [view, setView] = useState<"chunks" | "text">("chunks");
  const facts: [string, string | null][] = [
    ["Title", document.title],
    ["Size", formatBytes(document.size_bytes)],
    ["Pages", document.page_count === null ? null : formatCount(document.page_count)],
    ["Chunks", formatCount(document.chunk_count)],
    ["Tokens", formatCount(document.token_count)],
    ["Author", typeof document.metadata.author === "string" ? document.metadata.author : null],
    ["Embedding model", document.embedding_model && shortModel(document.embedding_model)],
    ["Indexed", document.indexed_at && formatDate(document.indexed_at)],
  ];
  return (
    <>
      <dl className="mb-5 grid grid-cols-[auto_1fr] gap-x-6 gap-y-1 text-sm">
        {facts.map(
          ([name, value]) =>
            value && (
              <div key={name} className="contents">
                <dt className="text-ink-2">{name}</dt>
                <dd className="break-words">{value}</dd>
              </div>
            ),
        )}
      </dl>
      <div role="tablist" aria-label="Document content" className="mb-4 flex w-fit gap-1 rounded-lg bg-plane p-1">
        {(["chunks", "text"] as const).map((name) => (
          <button
            key={name}
            type="button"
            role="tab"
            aria-selected={view === name}
            onClick={() => setView(name)}
            className={`h-8 rounded-md px-3 text-sm ${view === name ? "bg-raised font-medium" : "text-ink-2"}`}
          >
            {name === "chunks" ? "Chunks" : "Extracted text"}
          </button>
        ))}
      </div>
      {view === "chunks" ? <Chunks document={document} /> : <ExtractedText document={document} />}
    </>
  );
}
