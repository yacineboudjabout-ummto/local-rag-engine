"use client";

import { ChevronLeft, ChevronRight, Download } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { useI18n } from "@/components/providers/i18n";
import { PdfPage } from "@/components/reader/pdf-page";
import { TextPage } from "@/components/reader/text-page";
import type { Zone } from "@/components/reader/types";
import { Button } from "@/components/ui/button";
import { ErrorNotice, Loading, Notice, Progress } from "@/components/ui/feedback";
import { useAction } from "@/hooks/use-action";
import { useResource } from "@/hooks/use-resource";
import { api, ApiError } from "@/lib/api";
import { isConverted } from "@/lib/citations";
import { formatBytes, shortModel } from "@/lib/format";
import { formatDay } from "@/lib/i18n";
import type { ChunkPreview, DocumentInfo, Settings } from "@/types";
import { stageText, working } from "./library";

const MOST = 200;
const WAIT = 300;

interface ShownChunk {
  chunk_index: number;
  page_number: number | null;
  section: string | null;
  text: string;
  token_count: number;
  positions?: Zone["positions"];
}

/** A document as it is and as the search sees it: the original with every chunk drawn on it. */
export function DocumentView({ id }: { id: string }) {
  const { t } = useI18n();
  const load = useCallback((signal: AbortSignal) => api.document(id, signal), [id]);
  const document = useResource(load, working);
  const settings = useResource(api.settings);
  const gone = document.error instanceof ApiError && document.error.status === 404;
  return (
    <div className="px-4 py-6 sm:px-10">
      <Link href="/library" className="inline-flex items-center gap-1 text-sm text-ink-2 hover:text-ink">
        <ChevronLeft className="size-4 rtl:rotate-180" aria-hidden /> {t("doc.back")}
      </Link>
      {gone ? (
        <p className="mt-6">{t("doc.gone")}</p>
      ) : (
        <div className="mt-2">
          <ErrorNotice error={document.error ?? settings.error} />
        </div>
      )}
      {document.loading && <Loading />}
      {document.data && settings.data && (
        <Content
          key={document.data.indexed_at}
          document={document.data}
          settings={settings.data}
          reload={document.reload}
        />
      )}
    </div>
  );
}

function Content({ document, settings, reload }: { document: DocumentInfo; settings: Settings; reload: () => void }) {
  const { t, locale } = useI18n();
  const load = useCallback((signal: AbortSignal) => api.chunks(document.id, 0, MOST, signal), [document.id]);
  const stored = useResource(document.chunk_count > 0 ? load : null);
  const { chunk_size: savedSize, chunk_overlap: savedOverlap } = settings.chunking;
  const [size, setSize] = useState(savedSize);
  const [overlap, setOverlap] = useState(savedOverlap);
  const [preview, setPreview] = useState<{ size: number; overlap: number; data: ChunkPreview } | null>(null);
  const [failure, setFailure] = useState<Error | null>(null);
  const [active, setActive] = useState<number | null>(null);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(document.page_count ?? 1);
  const [ratio, setRatio] = useState(420 / 594);
  const [width, setWidth] = useState(0);
  const [applied, setApplied] = useState(false);
  const stage = useRef<HTMLDivElement>(null);
  const list = useRef<HTMLOListElement>(null);
  const reindex = useAction(api.reindexDocument);
  const apply = useAction(async () => {
    await api.saveSettings({ chunking: { chunk_size: size, chunk_overlap: overlap } });
    await api.rebuildIndex();
    return true;
  });

  useEffect(() => {
    if (!stage.current) return;
    const observer = new ResizeObserver(([entry]) => entry && setWidth(entry.contentRect.width));
    observer.observe(stage.current);
    return () => observer.disconnect();
  }, []);

  const changed = size !== savedSize || overlap !== savedOverlap;
  useEffect(() => {
    if (!changed) return;
    const request = new AbortController();
    const timer = setTimeout(() => {
      api.previewChunks(document.id, { chunk_size: size, chunk_overlap: overlap }, request.signal).then(
        (data) => {
          setFailure(null);
          setPreview({ size, overlap, data });
        },
        (error: Error) => !request.signal.aborted && setFailure(error),
      );
    }, WAIT);
    return () => {
      clearTimeout(timer);
      request.abort();
    };
  }, [changed, size, overlap, document.id]);

  const trying = changed && preview !== null;
  const chunks: ShownChunk[] = trying ? preview.data.chunks : (stored.data?.items ?? []);
  const zones: Zone[] = chunks.map((chunk) => ({
    number: chunk.chunk_index + 1,
    label: t("doc.chunk", { number: chunk.chunk_index + 1 }),
    positions: chunk.positions ?? null,
  }));
  const isPdf = document.file_type === "pdf";
  const unplaced = chunks.length > 0 && chunks.every((chunk) => !chunk.positions);
  const pick = (number: number, from: "page" | "list") => {
    setActive(number);
    const chunk = chunks[number - 1];
    if (from === "list" && chunk?.page_number) setPage(chunk.page_number);
    if (from === "page") list.current?.querySelector(`[data-chunk="${number}"]`)?.scrollIntoView({ block: "nearest" });
  };
  const facts: [string, string][] = [
    [t("library.size"), formatBytes(document.size_bytes)],
    [t("library.pages"), document.page_count ? String(document.page_count) : ""],
    [t("doc.author"), typeof document.metadata.author === "string" ? document.metadata.author : ""],
    [t("doc.model"), document.embedding_model ? shortModel(document.embedding_model) : ""],
    [t("doc.indexed"), document.indexed_at ? formatDay(document.indexed_at, locale) : ""],
  ];
  const shared = { documentId: document.id, page, width: Math.floor(width), sources: [], active: null, color: "", zones, activeZone: active,
    onZone: (number: number) => pick(number, "page"), onPoint: () => {}, onSelect: () => {}, onFail: (error: unknown) => setFailure(error as Error),
    onReady: (count: number, shape: number) => { setPages(count); setRatio(shape); },
  }; // prettier-ignore

  return (
    <>
      <header className="mb-5 flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h1 dir="auto" className="font-read text-title font-semibold break-words">
            {document.title ?? document.filename}
          </h1>
          <p className="text-sm text-ink-2" dir="auto">
            {document.filename}
          </p>
        </div>
        <a
          href={api.originalUrl(document.id, true)}
          className="inline-flex h-9 items-center gap-2 rounded-md border border-line-strong px-3 text-sm font-medium hover:bg-raised"
        >
          <Download className="size-4" aria-hidden /> {t("reader.download")}
        </a>
      </header>
      {working(document) && (
        <div className="mb-4 max-w-sm text-sm">
          <p className="mb-1 text-ink-2">{stageText(document, t)}</p>
          <Progress value={document.progress} label={document.filename} />
        </div>
      )}
      {document.error && (
        <div className="mb-4">
          <Notice tone="bad">{document.error}</Notice>
        </div>
      )}
      <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,24rem)]">
        <div className="min-w-0">
          {isConverted(document.filename) && <p className="mb-2 text-sm text-ink-2">{t("reader.converted")}</p>}
          {isPdf && (
            <div className="mb-2 flex items-center justify-center text-sm">
              <Button
                variant="quiet"
                className="h-8 px-2"
                disabled={page <= 1}
                aria-label={t("reader.previous")}
                icon={<ChevronLeft className="rtl:rotate-180" />}
                onClick={() => setPage(page - 1)}
              />
              <span className="tabular-nums">{t("reader.page", { page, count: pages })}</span>
              <Button
                variant="quiet"
                className="h-8 px-2"
                disabled={page >= pages}
                aria-label={t("reader.next")}
                icon={<ChevronRight className="rtl:rotate-180" />}
                onClick={() => setPage(page + 1)}
              />
            </div>
          )}
          <div
            ref={stage}
            className={isPdf ? "mx-auto max-w-[46rem] ps-7" : "mx-auto h-[calc(100dvh-10rem)] max-w-[46rem]"}
            style={isPdf ? { minHeight: width / ratio } : undefined}
          >
            {width > 0 && (isPdf ? <PdfPage {...shared} /> : <TextPage {...shared} />)}
          </div>
        </div>

        <div className="min-w-0 space-y-6 text-sm lg:sticky lg:top-6 lg:flex lg:max-h-[calc(100dvh-3rem)] lg:flex-col">
          <section>
            <h2 className="text-lg font-bold">{t("doc.chunks")}</h2>
            <p className="mt-0.5 text-ink-2">{t("doc.chunksText")}</p>
            {unplaced && (
              <p className="mt-2 border-s-2 border-line-strong ps-3">
                {t("doc.noPositions")}{" "}
                <button
                  type="button"
                  className="font-medium underline underline-offset-4"
                  disabled={reindex.pending}
                  onClick={async () => {
                    await reindex.run(document.id);
                    reload();
                  }}
                >
                  {t("library.reindex")}
                </button>
              </p>
            )}
            <div className="mt-3 grid grid-cols-2 gap-4">
              {(
                [
                  ["size", t("doc.size"), size, 40, 600, setSize],
                  [
                    "overlap",
                    t("doc.overlap"),
                    Math.min(overlap, Math.floor(size / 2)),
                    0,
                    Math.floor(size / 2),
                    setOverlap,
                  ],
                ] as const
              ).map(([key, label, value, min, max, set]) => (
                <div key={key}>
                  <div className="flex items-baseline justify-between gap-2">
                    <label htmlFor={`doc-${key}`}>{label}</label>
                    <output htmlFor={`doc-${key}`} className="font-bold tabular-nums">
                      {value}
                    </output>
                  </div>
                  <input
                    id={`doc-${key}`}
                    type="range"
                    dir="ltr"
                    min={min}
                    max={Math.max(max, min + 1, value)}
                    step={key === "size" ? 10 : 5}
                    value={value}
                    onChange={(event) => {
                      set(event.target.valueAsNumber);
                      if (key === "size")
                        setOverlap((current) => Math.min(current, Math.floor(event.target.valueAsNumber / 2)));
                      setActive(null);
                      setApplied(false);
                    }}
                    className="mt-1 w-full accent-ink"
                  />
                </div>
              ))}
            </div>
            <div role="status" className="mt-2 min-h-5">
              {applied && <p>{t("doc.used")}</p>}
              {trying && !applied && (
                <>
                  <p>{t("doc.preview", { count: chunks.length, before: document.chunk_count })}</p>
                  {preview.data.chunk_size < preview.size && (
                    <p className="text-ink-2">{t("doc.capped", { size: preview.data.chunk_size })}</p>
                  )}
                </>
              )}
            </div>
            {trying && !applied && (
              <div className="mt-2 flex flex-wrap gap-2">
                <Button pending={apply.pending} onClick={async () => setApplied(Boolean(await apply.run()))}>
                  {t("doc.use")}
                </Button>
                <Button
                  variant="quiet"
                  onClick={() => {
                    setSize(savedSize);
                    setOverlap(savedOverlap);
                  }}
                >
                  {t("bench.reset")}
                </Button>
              </div>
            )}
            <ErrorNotice error={failure ?? stored.error ?? reindex.error ?? apply.error} />
          </section>
          <ol ref={list} className="min-h-0 overflow-y-auto border-t border-line max-lg:max-h-96">
            {chunks.map((chunk) => {
              const number = chunk.chunk_index + 1;
              const on = active === number;
              return (
                <li key={number} data-chunk={number} className="border-b border-line">
                  <button
                    type="button"
                    aria-expanded={on}
                    onClick={() => pick(number, "list")}
                    className={`block w-full rounded px-2 py-2 text-start ${on ? "bg-raised" : "hover:bg-raised/50"}`}
                  >
                    <span className="flex items-baseline justify-between gap-3">
                      <span className="min-w-0 truncate" dir="auto">
                        <span className="font-bold tabular-nums">{number}</span> {chunk.section?.split(" > ").at(-1)}
                      </span>
                      <span className="shrink-0 text-xs text-ink-2 tabular-nums">
                        {t("doc.tokens", { count: chunk.token_count })}
                      </span>
                    </span>
                    <span
                      dir="auto"
                      className={`mt-0.5 font-read leading-snug whitespace-pre-line text-ink-2 ${on ? "block text-ink" : "line-clamp-2"}`}
                    >
                      {chunk.text}
                    </span>
                  </button>
                </li>
              );
            })}
          </ol>
          <details>
            <summary className="font-bold">{t("doc.facts")}</summary>
            <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-5 gap-y-1">
              {facts
                .filter(([, value]) => value)
                .map(([name, value]) => (
                  <div key={name} className="contents">
                    <dt className="text-ink-2">{name}</dt>
                    <dd className="break-words">{value}</dd>
                  </div>
                ))}
            </dl>
          </details>
        </div>
      </div>
    </>
  );
}
