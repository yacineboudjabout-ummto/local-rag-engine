"use client";

import { createContext, useContext, useId, type ReactNode } from "react";
import Markdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { useT } from "@/components/providers/i18n";
import { citedNumber, linkCitations, placeOf } from "@/lib/citations";
import { claimsPlugin } from "@/lib/claims";
import type { Source } from "@/types";

interface Links {
  sources: Source[];
  /** The source that is open in the reader, if this answer is the one shown there. */
  active: number | null;
  color: string;
  onSelect: (number: number) => void;
  onPoint: (number: number | null) => void;
}

const Context = createContext<Links | null>(null);
const PREVIEW = 260;

/** The number of a source. Pointing at it or focusing it marks the passage and shows how it
 * begins; choosing it opens the page. */
function Citation({ number }: { number: number }) {
  const t = useT();
  const id = useId();
  const links = useContext(Context);
  const source = links?.sources.find((candidate) => candidate.number === number);
  if (!links || !source) return null; // checked by the backend, so this does not happen
  const place = placeOf(source.hit, t);
  const on = links.active === number;
  return (
    <span className="group/cite relative inline-block">
      <button
        type="button"
        data-cite={number}
        aria-pressed={on}
        aria-label={t("cite.label", { number, place })}
        aria-describedby={id}
        onClick={() => links.onSelect(number)}
        onPointerEnter={() => links.onPoint(number)}
        onPointerLeave={() => links.onPoint(null)}
        onFocus={() => links.onPoint(number)}
        onBlur={() => links.onPoint(null)}
        className={`mx-0.5 inline-flex h-[1.35rem] min-w-[1.35rem] items-center justify-center rounded-[3px] border-[1.5px] border-ink px-1 align-[0.09em] font-sans text-[0.8rem] leading-none font-bold tabular-nums ${
          on ? "bg-ink text-desk" : "hover:bg-raised"
        }`}
      >
        {number}
      </button>
      <span
        id={id}
        role="tooltip"
        className="pointer-events-none invisible absolute whitespace-normal start-0 top-full z-20 mt-1 w-80 rounded-md border border-line-strong bg-field p-3 text-start font-sans text-sm leading-snug font-normal opacity-0 shadow-lg transition-opacity delay-0 duration-100 group-focus-within/cite:visible group-focus-within/cite:opacity-100 group-hover/cite:visible group-hover/cite:opacity-100 group-hover/cite:delay-300 max-lg:hidden"
      >
        <span className="block font-bold break-words">{place}</span>
        <span dir="auto" className="mt-1 block font-read text-ink-2">
          {source.hit.text.length > PREVIEW ? `${source.hit.text.slice(0, PREVIEW)}…` : source.hit.text}
        </span>
      </span>
    </span>
  );
}

function Claim({ sources, children }: { sources: string; children: ReactNode }) {
  const links = useContext(Context);
  const on = links?.active != null && sources.split(" ").includes(String(links.active));
  return (
    <span
      data-claim={sources}
      className="box-decoration-clone bg-no-repeat transition-[background-size] duration-150"
      style={{
        backgroundImage: `linear-gradient(${links?.color}, ${links?.color})`,
        backgroundPosition: "0 100%",
        backgroundSize: on ? "100% 2px" : "0 2px",
      }}
    >
      {children}
    </span>
  );
}

/** Every block chooses its direction by its own text, whatever the language of the interface. */
const COMPONENTS: Components = {
  p: ({ children }) => <p dir="auto">{children}</p>,
  li: ({ children }) => <li dir="auto">{children}</li>,
  span: ({ children, ...rest }) => {
    const sources = (rest as Record<string, unknown>)["data-sources"];
    if (typeof sources === "string") return <Claim sources={sources}>{children}</Claim>;
    return <span className={"data-together" in rest ? "whitespace-nowrap" : undefined}>{children}</span>;
  },
  a: ({ href, children }) => {
    const number = citedNumber(href);
    if (number !== null) return <Citation number={number} />;
    return (
      <a href={href} target="_blank" rel="noopener noreferrer" className="underline underline-offset-4">
        {children}
      </a>
    );
  },
};

/** Renders the model's Markdown. Raw HTML is ignored by react-markdown, and images are dropped:
 * a document could otherwise make the model write one that calls a remote server. */
export function Answer({ text, ...links }: Links & { text: string }) {
  return (
    <Context value={links}>
      <div className="max-w-[36em] font-read text-read break-words [&_code]:font-mono [&_code]:text-[0.86em] [&_li]:mt-1.5 [&_ol]:list-decimal [&_ol]:ps-6 [&_pre]:overflow-x-auto [&_pre]:rounded-md [&_pre]:bg-field [&_pre]:p-3 [&_table]:font-sans [&_table]:text-sm [&_td]:border [&_td]:border-line-strong [&_td]:px-2 [&_td]:py-1 [&_th]:border [&_th]:border-line-strong [&_th]:px-2 [&_th]:py-1 [&_th]:text-start [&_ul]:list-disc [&_ul]:ps-6 [&>*+*]:mt-3.5">
        <Markdown
          remarkPlugins={[remarkGfm]}
          rehypePlugins={[claimsPlugin]}
          disallowedElements={["img"]}
          components={COMPONENTS}
        >
          {linkCitations(text)}
        </Markdown>
      </div>
    </Context>
  );
}
