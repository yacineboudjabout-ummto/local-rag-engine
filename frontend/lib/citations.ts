import type { Translator } from "@/lib/i18n";
import type { SearchHit, Source } from "@/types";

const CITATION = /\[Source (\d+)(?:, Page \d+)?\]/g;

/** Turns "[Source 2, Page 4]" into a Markdown link the answer view renders as a button. */
export const linkCitations = (text: string): string => text.replace(CITATION, (_, n: string) => `[${n}](#source-${n})`);

export function citedNumber(href: string | undefined): number | null {
  const match = href?.match(/^#source-(\d+)$/);
  return match ? Number(match[1]) : null;
}

/** The answer as it should be read out: no Markdown marks and no citation labels. */
export const plainText = (text: string): string =>
  text
    .replace(/\s*\[Source \d+(?:, Page \d+)?\]/g, "")
    .replace(/[*_`#>|]+/g, "")
    .trim();

/** Files whose own look is not shown, only their text. */
export const isConverted = (filename: string): boolean => /\.(docx|html?|csv|tsv)$/i.test(filename);

/** "manual.pdf, page 4" in the language of the interface. */
export const placeOf = (hit: Pick<SearchHit, "filename" | "page_number">, t: Translator): string =>
  hit.page_number === null ? hit.filename : t("cite.page", { file: hit.filename, page: hit.page_number });

/** The answer with short numbers and the places they stand for, to paste somewhere else. */
export function copyText(answer: { answer: string; cited: number[]; sources: Source[] }, t: Translator): string {
  const text = answer.answer.replace(CITATION, "[$1]");
  const cited = answer.sources.filter((source) => answer.cited.includes(source.number));
  if (cited.length === 0) return text;
  return `${text}\n\n${t("ask.sources")}\n${cited.map((s) => `[${s.number}] ${placeOf(s.hit, t)}`).join("\n")}`;
}
