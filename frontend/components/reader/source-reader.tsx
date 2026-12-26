"use client";

import { Check, ChevronLeft, ChevronRight, Copy, Download, Minus, Plus } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useT } from "@/components/providers/i18n";
import { Button } from "@/components/ui/button";
import { useAction } from "@/hooks/use-action";
import { api, ApiError } from "@/lib/api";
import { isConverted, placeOf } from "@/lib/citations";
import { placeTabs } from "@/lib/tabs";
import type { Source } from "@/types";
import { PdfPage } from "./pdf-page";
import { TextPage } from "./text-page";
import type { MarkedSource } from "./types";

interface Props {
  sources: Source[];
  cited: number[];
  selected: number;
  /** A source that is only pointed at. It is shown until the pointer leaves. */
  pointed: number | null;
  color: string;
  onSelect: (number: number) => void;
  onPoint: (number: number | null) => void;
}

const ZOOMS = [1, 1.35, 1.8, 2.4];
const TAB_HEIGHT = 32; // pixels
const TAB_COLUMN = 44;
const NO_PAGES = 1;

/** The original beside the answer: the real page with the passage marked. */
export function SourceReader({ sources, cited, selected, pointed, color, onSelect, onPoint }: Props) {
  const t = useT();
  const source = sources.find((candidate) => candidate.number === selected) ?? sources[0];
  if (!source) return null;
  // Another passage starts on its own page again, whatever page was open before.
  return <Reader key={source.hit.document_id} {...{ sources, cited, pointed, color, onSelect, onPoint, source, t }} />;
}

type ReaderProps = Omit<Props, "selected"> & { source: Source; t: ReturnType<typeof useT> };

function Reader({ sources, cited, source, pointed, color, onSelect, onPoint, t }: ReaderProps) {
  const { hit } = source;
  const isPdf = hit.page_number !== null;
  const home = hit.page_number ?? NO_PAGES;
  const [turned, setTurned] = useState<{ from: number; page: number } | null>(null);
  const [zoom, setZoom] = useState(0);
  const [pages, setPages] = useState<number | null>(null);
  const [ratio, setRatio] = useState(420 / 594);
  const [failure, setFailure] = useState<unknown>(null);
  const [copied, setCopied] = useState(false);
  const [room, setRoom] = useState({ width: 0, height: 0 });
  const stage = useRef<HTMLDivElement>(null);
  const page = turned?.from === source.number ? turned.page : home;

  useEffect(() => {
    const element = stage.current;
    if (!element) return;
    const observer = new ResizeObserver(([entry]) => {
      if (entry) setRoom({ width: entry.contentRect.width, height: entry.contentRect.height });
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  const here = sources.filter((candidate) => candidate.hit.document_id === hit.document_id);
  const marked: MarkedSource[] = here.map((candidate) => ({
    number: candidate.number,
    label: t("cite.label", { number: candidate.number, place: placeOf(candidate.hit, t) }),
    positions: candidate.hit.positions ?? null,
  }));
  // Pointing marks another passage only if its page is open anyway; nothing should jump about.
  const pointedHere = here.find((s) => s.number === pointed && (s.hit.page_number ?? NO_PAGES) === page);
  const active = pointedHere?.number ?? (page === home ? source.number : null);

  const fit = isPdf ? Math.min(room.width, room.height * ratio) : room.width;
  const width = Math.floor(Math.max(0, fit) * (ZOOMS[zoom] ?? 1));
  const gone = failure instanceof ApiError ? failure.status === 404 : /missing|404/i.test(String(failure));
  const copy = async () => {
    await navigator.clipboard.writeText(`${hit.text}\n\n${placeOf(hit, t)}`);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };
  const shared = {
    documentId: hit.document_id, page, width, sources: marked, active, color, onPoint, onSelect, onReady: (count: number, shape: number) => { setPages(count); setRatio(shape); }, onFail: setFailure,
  }; // prettier-ignore

  return (
    <section aria-label={t("reader.label")} className="flex h-full min-h-0 flex-col gap-2.5">
      <header
        className="ms-auto flex w-full flex-wrap items-center gap-x-3 gap-y-1 text-sm"
        style={isPdf && width > 0 && zoom === 0 ? { maxWidth: Math.max(width, 300) + TAB_COLUMN } : undefined}
      >
        <h2 className="min-w-0 truncate font-bold" dir="auto" title={hit.filename}>
          {hit.filename}
        </h2>
        {isPdf && (
          <div className="flex items-center">
            <Button
              variant="quiet"
              className="h-7 px-1.5"
              aria-label={t("reader.previous")}
              disabled={page <= 1}
              icon={<ChevronLeft className="rtl:rotate-180" />}
              onClick={() => setTurned({ from: source.number, page: page - 1 })}
            />
            <span className="px-0.5 whitespace-nowrap text-ink-2 tabular-nums">
              {t("reader.page", { page, count: pages ?? "…" })}
            </span>
            <Button
              variant="quiet"
              className="h-7 px-1.5"
              aria-label={t("reader.next")}
              disabled={pages === null || page >= pages}
              icon={<ChevronRight className="rtl:rotate-180" />}
              onClick={() => setTurned({ from: source.number, page: page + 1 })}
            />
          </div>
        )}
        <div className="ms-auto flex items-center">
          {isPdf && (
            <>
              <Button
                variant="quiet"
                className="h-7 px-1.5"
                aria-label={t("reader.smaller")}
                disabled={zoom === 0}
                icon={<Minus />}
                onClick={() => setZoom(zoom - 1)}
              />
              <Button
                variant="quiet"
                className="h-7 px-1.5"
                aria-label={t("reader.larger")}
                disabled={zoom === ZOOMS.length - 1}
                icon={<Plus />}
                onClick={() => setZoom(zoom + 1)}
              />
            </>
          )}
          <Button
            variant="quiet"
            className="h-7 px-1.5"
            aria-label={t("reader.copy")}
            title={copied ? t("common.copied") : t("reader.copy")}
            icon={copied ? <Check /> : <Copy />}
            onClick={copy}
          />
          <a
            href={api.originalUrl(hit.document_id, true)}
            aria-label={t("reader.download")}
            title={t("reader.download")}
            className="inline-flex h-7 items-center rounded-md px-1.5 text-ink-2 hover:bg-raised hover:text-ink"
          >
            <Download className="size-4" aria-hidden />
          </a>
        </div>
      </header>

      {failure === null && page !== home && (
        <button
          type="button"
          className="self-start text-sm font-medium underline underline-offset-4"
          onClick={() => setTurned(null)}
        >
          {t("reader.back")}
        </button>
      )}
      {failure !== null && <Quote text={hit.text} note={t(gone ? "reader.gone" : "reader.failed")} />}
      {failure === null && isConverted(hit.filename) && <p className="text-sm text-ink-2">{t("reader.converted")}</p>}
      {failure === null && !hit.positions && <Unplaced source={source} />}

      <div className="relative flex min-h-0 flex-1">
        <div
          ref={stage}
          className={`min-h-0 min-w-0 flex-1 ${zoom > 0 ? "overflow-auto" : ""}`}
          data-reader-stage
          data-shows={active ?? ""}
        >
          {failure === null && width > 0 && (
            <div className={zoom > 0 ? "w-fit" : "ms-auto h-full"} style={{ width: isPdf ? width : undefined }}>
              {isPdf ? <PdfPage {...shared} /> : <TextPage {...shared} />}
            </div>
          )}
        </div>
        <Tabs
          {...{ sources, cited, source, page, onSelect, onPoint, t }}
          height={width / ratio}
          stuck={zoom === 0 && failure === null && isPdf}
        />
      </div>
    </section>
  );
}

function Quote({ text, note }: { text: string; note: string }) {
  return (
    <div className="space-y-2 text-sm">
      <p className="text-ink-2">{note}</p>
      <blockquote dir="auto" className="lit-page max-h-64 overflow-y-auto p-4 font-read whitespace-pre-wrap">
        {text}
      </blockquote>
    </div>
  );
}

/** A document from 1.0, or a text that could not be traced. */
function Unplaced({ source }: { source: Source }) {
  const t = useT();
  const { run, pending, error } = useAction(api.reindexDocument);
  const [done, setDone] = useState(false);
  return (
    <div className="space-y-2 border-s-2 border-line-strong ps-3 text-sm">
      <p>
        {done ? t("reader.reindexed") : t("reader.noPosition")}{" "}
        {!done && (
          <button
            type="button"
            disabled={pending}
            className="font-medium underline underline-offset-4"
            onClick={async () => setDone(Boolean(await run(source.hit.document_id)))}
          >
            {t("reader.reindex")}
          </button>
        )}
      </p>
      {error && <p className="text-bad">{error.message}</p>}
      <details>
        <summary className="text-ink-2">{t("reader.unplaced")}</summary>
        <blockquote dir="auto" className="mt-2 font-read whitespace-pre-wrap">
          {source.hit.text}
        </blockquote>
      </details>
    </div>
  );
}

interface TabsProps extends Pick<ReaderProps, "sources" | "cited" | "source" | "onSelect" | "onPoint" | "t"> {
  page: number;
  /** Of the page, in pixels. */
  height: number;
  /** Whether the tabs stand at the edge of the page or in a plain column beside it. */
  stuck: boolean;
}

/** Tabs along the edge of the page, as in a book somebody has worked with. */
function Tabs({ sources, cited, source, page, height, stuck, onSelect, onPoint, t }: TabsProps) {
  const places = sources.map(({ hit }) => {
    if (!stuck || hit.document_id !== source.hit.document_id || hit.page_number !== page) return null;
    return hit.positions?.kind === "pdf" ? (hit.positions.rects[0]?.[1] ?? null) : null;
  });
  const tops = placeTabs(places, TAB_HEIGHT / Math.max(height, 1));
  return (
    <ol aria-label={t("reader.tabs")} className="relative w-11 shrink-0">
      {sources.map(({ number, hit }, index) => {
        const isCited = cited.includes(number);
        const on = number === source.number;
        const away = hit.document_id === source.hit.document_id && hit.page_number !== null && hit.page_number !== page;
        return (
          <li
            key={number}
            className="absolute start-0"
            style={{ top: stuck ? (tops[index] ?? 0) * height : index * 34, marginInlineStart: stuck ? undefined : 6 }}
          >
            <button
              type="button"
              aria-pressed={on}
              aria-label={`${t("cite.label", { number, place: placeOf(hit, t) })}, ${t(isCited ? "reader.cited" : "reader.uncited")}`}
              title={placeOf(hit, t)}
              onClick={() => onSelect(number)}
              onPointerEnter={() => onPoint(number)}
              onPointerLeave={() => onPoint(null)}
              className={`flex h-7 min-w-9 items-center justify-center rounded-e-[5px] border-[1.5px] px-1.5 text-sm tabular-nums ${stuck ? "border-s-0" : "rounded-s-[5px]"} ${
                on
                  ? "border-ink bg-ink font-bold text-desk"
                  : isCited
                    ? "border-ink bg-desk font-bold hover:bg-raised"
                    : "border-line-strong bg-desk text-ink-2 hover:bg-raised"
              }`}
            >
              {number}
              {away && <span className="ms-1 text-xs font-normal">p.{hit.page_number}</span>}
            </button>
          </li>
        );
      })}
    </ol>
  );
}
