"use client";

import type { PDFDocumentProxy } from "pdfjs-dist";
import { useEffect, useRef, useState } from "react";
import { loadPdfjs, openPdf } from "@/lib/pdf";
import type { PageProps } from "./types";

/** The original page as a picture, its text on top, and the marks between them. */
export function PdfPage({
  zones = [],
  activeZone = null,
  onZone,
  documentId,
  page,
  width,
  sources,
  active,
  color,
  onReady,
  onFail,
  onPoint,
  onSelect,
}: PageProps) {
  const [pdf, setPdf] = useState<{ id: string; file: PDFDocumentProxy } | null>(null);
  const [ratio, setRatio] = useState(420 / 595);
  const canvas = useRef<HTMLCanvasElement>(null);
  const text = useRef<HTMLDivElement>(null);
  const report = useRef({ onReady, onFail });
  useEffect(() => {
    report.current = { onReady, onFail };
  });

  useEffect(() => {
    let current = true;
    openPdf(documentId).then(
      (file) => current && setPdf({ id: documentId, file }),
      (error: unknown) => current && report.current.onFail(error),
    );
    return () => {
      current = false;
    };
  }, [documentId]);

  const file = pdf?.id === documentId ? pdf.file : null;
  useEffect(() => {
    if (!file || width === 0) return;
    let stop = () => {};
    let current = true;
    const draw = async () => {
      const [{ TextLayer }, sheet] = [await loadPdfjs(), await file.getPage(Math.min(page, file.numPages))];
      const natural = sheet.getViewport({ scale: 1 });
      const scale = width / natural.width;
      const viewport = sheet.getViewport({ scale });
      const sharp = Math.min(window.devicePixelRatio || 1, 2);
      // Drawn aside and then swapped in, so changing the page does not flash white.
      const picture = document.createElement("canvas");
      picture.width = Math.floor(viewport.width * sharp);
      picture.height = Math.floor(viewport.height * sharp);
      const task = sheet.render({
        canvas: picture,
        viewport,
        transform: sharp === 1 ? undefined : [sharp, 0, 0, sharp, 0, 0],
      });
      stop = () => task.cancel();
      await task.promise;
      const target = canvas.current;
      const words = text.current;
      if (!current || !target || !words) return;
      setRatio(natural.width / natural.height);
      target.width = picture.width;
      target.height = picture.height;
      target.getContext("2d")?.drawImage(picture, 0, 0);
      words.replaceChildren();
      words.style.setProperty("--total-scale-factor", String(scale));
      const layer = new TextLayer({ textContentSource: sheet.streamTextContent(), container: words, viewport });
      stop = () => layer.cancel();
      await layer.render();
      if (current) report.current.onReady(file.numPages, natural.width / natural.height);
    };
    draw().catch((error: unknown) => {
      const cancelled = error instanceof Error && /cancel|abort/i.test(`${error.name} ${error.message}`);
      if (current && !cancelled) report.current.onFail(error);
    });
    return () => {
      current = false;
      stop();
    };
  }, [file, page, width]);

  const marked = sources.filter(({ positions }) => positions?.kind === "pdf" && positions.page === page);
  return (
    <div className="lit-page relative" style={{ width, aspectRatio: ratio }} data-ready={file ? "true" : undefined}>
      <canvas ref={canvas} className="block size-full" aria-hidden />
      <div className="mark-layer pointer-events-none absolute inset-0" aria-hidden>
        {marked.map(({ number, positions }) =>
          positions?.kind === "pdf" && number === active
            ? positions.rects.map(([left, top, right, bottom], index) => (
                <i
                  key={`${number}-${index}`}
                  data-mark={number}
                  className="absolute"
                  style={{
                    insetInlineStart: undefined,
                    left: `${left * 100}%`,
                    top: `${top * 100}%`,
                    width: `${(right - left) * 100}%`,
                    height: `${(bottom - top) * 100}%`,
                    background: color,
                  }}
                />
              ))
            : null,
        )}
      </div>
      <div ref={text} className="textLayer" dir="ltr" />
      {zones.map(({ number, label, positions }) => {
        if (positions?.kind !== "pdf" || positions.page !== page) return null;
        const [left, top, right, bottom] = [0, 1, 2, 3].map((side) =>
          (side < 2 ? Math.min : Math.max)(...positions.rects.map((rect) => rect[side] ?? 0)),
        ) as [number, number, number, number];
        const on = number === activeZone;
        return (
          <button
            key={`zone-${number}`}
            type="button"
            data-zone={number}
            aria-label={label}
            aria-pressed={on}
            onClick={() => onZone?.(number)}
            className={`absolute rounded-[2px] text-start mix-blend-multiply ${
              on ? "outline-2 outline-page-ink" : "hover:outline-1 hover:outline-page-ink/60"
            } ${number % 2 ? "bg-[#14191d]/8" : "bg-[#14191d]/17"}`}
            style={{
              left: `${left * 100 - 1}%`,
              top: `${top * 100 - 0.2}%`,
              width: `${(right - left) * 100 + 2}%`,
              height: `${(bottom - top) * 100 + 0.4}%`,
            }}
          >
            <span className="absolute -start-7 top-0 w-6 text-end text-xs font-bold text-page-ink-2">{number}</span>
          </button>
        );
      })}
      {/* Pointing at a passage finds its citations. These areas lie at the margin, beside the text,
          so the text itself stays selectable. */}
      {marked.map(({ number, positions, label }) => {
        if (positions?.kind !== "pdf" || number === active) return null; // the active one has its bracket
        const top = Math.min(...positions.rects.map((r) => r[1]));
        const bottom = Math.max(...positions.rects.map((r) => r[3]));
        const left = Math.min(...positions.rects.map((r) => r[0]));
        return (
          <button
            key={number}
            type="button"
            tabIndex={-1}
            aria-label={label}
            className="absolute border-s-2 border-page-ink/25 hover:border-page-ink/70"
            style={{
              left: `${Math.max(0, left * 100 - 4)}%`,
              width: "3%",
              top: `${top * 100}%`,
              height: `${(bottom - top) * 100}%`,
            }}
            onPointerEnter={() => onPoint(number)}
            onPointerLeave={() => onPoint(null)}
            onClick={() => onSelect(number)}
          />
        );
      })}
    </div>
  );
}
