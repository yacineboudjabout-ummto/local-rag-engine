"use client";

import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { citedNumber, linkCitations } from "@/lib/citations";
import type { Source } from "@/types";

interface Props {
  text: string;
  sources: Source[];
  onCite: (source: Source) => void;
}

/** Renders the model's Markdown. Raw HTML is ignored by react-markdown, and images are dropped:
 * a document could otherwise make the model emit one that calls a remote server. */
export function Answer({ text, sources, onCite }: Props) {
  return (
    <div className="space-y-3 break-words [&_code]:font-mono [&_code]:text-[0.9em] [&_li]:mt-1 [&_ol]:list-decimal [&_ol]:pl-5 [&_pre]:overflow-x-auto [&_pre]:rounded-md [&_pre]:bg-plane [&_pre]:p-3 [&_td]:border [&_td]:border-line [&_td]:px-2 [&_td]:py-1 [&_th]:border [&_th]:border-line [&_th]:px-2 [&_th]:py-1 [&_ul]:list-disc [&_ul]:pl-5">
      <Markdown
        remarkPlugins={[remarkGfm]}
        disallowedElements={["img"]}
        components={{
          a: ({ href, children }) => {
            const number = citedNumber(href);
            const source = sources.find((candidate) => candidate.number === number);
            if (source) {
              const page = source.hit.page_number === null ? "" : `, page ${source.hit.page_number}`;
              return (
                <button
                  type="button"
                  onClick={() => onCite(source)}
                  title={`${source.hit.filename}${page}`}
                  aria-label={`Source ${source.number}: ${source.hit.filename}${page}`}
                  className="mx-0.5 inline-flex h-5 min-w-5 items-center justify-center rounded bg-raised px-1 align-text-bottom text-xs font-semibold tabular-nums transition-colors hover:bg-ink hover:text-plane"
                >
                  {source.number}
                </button>
              );
            }
            return (
              <a href={href} target="_blank" rel="noopener noreferrer" className="underline underline-offset-4">
                {children}
              </a>
            );
          },
        }}
      >
        {linkCitations(text)}
      </Markdown>
    </div>
  );
}
