"use client";

import { useCallback, useEffect, useRef } from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { useResource } from "@/hooks/use-resource";
import { api } from "@/lib/api";
import { hideFrontMatter, linesPlugin, locate } from "@/lib/source-lines";
import type { PageProps } from "./types";

const NAME = "passage";

/** A file without pages as a page: Markdown, or the text of a Word, HTML, text or CSV file. It has no pages of its own, so it is one long sheet that scrolls to
 * the passage. The browser paints the marks; the text is not touched. */
export function TextPage({
  zones,
  activeZone = null,
  onZone,
  documentId,
  width,
  sources,
  active,
  color,
  onReady,
  onFail,
  onPoint,
  onSelect,
}: PageProps) {
  const load = useCallback((signal: AbortSignal) => api.readingText(documentId, signal), [documentId]);
  const { data, error } = useResource(load);
  const sheet = useRef<HTMLDivElement>(null);
  const report = useRef({ onReady, onFail });
  useEffect(() => {
    report.current = { onReady, onFail };
  });
  useEffect(() => {
    if (error) report.current.onFail(error);
  }, [error]);

  const positions = sources.find((source) => source.number === active)?.positions;
  useEffect(() => {
    const page = sheet.current;
    if (!page || data === null) return;
    const ranges =
      positions?.kind === "text"
        ? positions.ranges.map((range) => locate(page, range)).filter((range) => range !== null)
        : [];
    if (typeof Highlight !== "undefined") {
      if (ranges.length) CSS.highlights.set(NAME, new Highlight(...ranges));
      else CSS.highlights.delete(NAME);
    }
    // For the line that leads here, and to know which passage the pointer is on.
    page.querySelectorAll("[data-source-number]").forEach((node) => node.removeAttribute("data-source-number"));
    for (const source of sources) {
      if (source.positions?.kind !== "text") continue;
      for (const range of source.positions.ranges) {
        const element = locate(page, range)?.startContainer.parentElement?.closest("[data-lines]");
        if (element && !element.hasAttribute("data-source-number"))
          element.setAttribute("data-source-number", String(source.number));
      }
    }
    const first = ranges[0]?.getBoundingClientRect();
    if (first)
      page.scrollTo({ top: page.scrollTop + first.top - page.getBoundingClientRect().top - page.clientHeight * 0.22 });
    report.current.onReady(1, 1);
    return () => {
      if (typeof Highlight !== "undefined") CSS.highlights.delete(NAME);
    };
  }, [data, positions, sources, width]);

  // Chunks as alternating bands. Two neighbours that overlap show both tints.
  useEffect(() => {
    const page = sheet.current;
    if (!page || data === null || !zones || typeof Highlight === "undefined") return;
    const names = ["zone-odd", "zone-even", "zone-on"];
    const bands: Range[][] = [[], [], []];
    page.querySelectorAll("[data-zones]").forEach((node) => node.removeAttribute("data-zones"));
    for (const { number, positions: place } of zones) {
      if (place?.kind !== "text") continue;
      for (const range of place.ranges.map((part) => locate(page, part)).filter((part) => part !== null)) {
        bands[number % 2 ? 0 : 1]?.push(range);
        if (number === activeZone) bands[2]?.push(range);
        const element = range.startContainer.parentElement?.closest("[data-lines]");
        element?.setAttribute("data-zones", `${element.getAttribute("data-zones") ?? ""} ${number}`.trim());
      }
    }
    names.forEach((name, i) => CSS.highlights.set(name, new Highlight(...(bands[i] ?? []))));
    const first = bands[2]?.[0]?.getBoundingClientRect();
    const box = page.getBoundingClientRect();
    if (first && (first.top < box.top || first.bottom > box.bottom)) {
      page.scrollTo({ top: page.scrollTop + first.top - box.top - page.clientHeight * 0.2 });
    }
    return () => names.forEach((name) => CSS.highlights.delete(name));
  }, [data, zones, activeZone, width]);

  const numberAt = (target: EventTarget) => {
    const value = (target as Element).closest?.("[data-source-number]")?.getAttribute("data-source-number");
    return value ? Number(value) : null;
  };
  return (
    <div
      ref={sheet}
      dir="auto"
      tabIndex={0}
      data-text-page
      data-ready={data === null ? undefined : "true"}
      style={{ width, "--passage": color } as React.CSSProperties}
      onPointerOver={(event) => onPoint(numberAt(event.target))}
      onPointerLeave={() => onPoint(null)}
      onClick={(event) => {
        const number = numberAt(event.target);
        if (number !== null) onSelect(number);
        const zone = (event.target as Element).closest?.("[data-zones]")?.getAttribute("data-zones");
        if (zone) onZone?.(Number(zone.split(" ")[0]));
      }}
      className="lit-page h-full overflow-y-auto px-[9%] py-[8%] font-read text-[0.95rem] leading-relaxed [&_a]:underline [&_blockquote]:border-s-2 [&_blockquote]:border-page-line [&_blockquote]:ps-4 [&_code]:font-mono [&_code]:text-[0.88em] [&_h1]:mb-3 [&_h1]:text-2xl [&_h1]:leading-tight [&_h1]:font-semibold [&_h2]:mt-6 [&_h2]:mb-2 [&_h2]:text-lg [&_h2]:font-semibold [&_h3]:mt-4 [&_h3]:mb-1 [&_h3]:font-semibold [&_li]:mt-1 [&_ol]:list-decimal [&_ol]:ps-6 [&_p]:mt-2.5 [&_pre]:mt-3 [&_pre]:overflow-x-auto [&_pre]:rounded [&_pre]:border [&_pre]:border-page-line [&_pre]:p-3 [&_table]:mt-3 [&_table]:text-sm [&_td]:border [&_td]:border-page-line [&_td]:px-2.5 [&_td]:py-1 [&_th]:border [&_th]:border-page-line [&_th]:px-2.5 [&_th]:py-1 [&_th]:text-start [&_ul]:list-disc [&_ul]:ps-6"
    >
      {data !== null && (
        <Markdown
          skipHtml
          remarkPlugins={[remarkGfm, linesPlugin]}
          components={{
            // A picture would be loaded from wherever the file says. Its description is text.
            img: ({ alt }) => <span>{alt}</span>,
            a: ({ href, children }) => (
              <a href={href} target="_blank" rel="noopener noreferrer">
                {children}
              </a>
            ),
          }}
        >
          {hideFrontMatter(data)}
        </Markdown>
      )}
    </div>
  );
}
