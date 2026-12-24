const CITATION = /\[Source (\d+)(?:, Page \d+)?\]/g;

/** Turns "[Source 2, Page 4]" into a Markdown link the answer view renders as a button. */
export const linkCitations = (text: string): string => text.replace(CITATION, (_, n: string) => `[${n}](#source-${n})`);

export function citedNumber(href: string | undefined): number | null {
  const match = href?.match(/^#source-(\d+)$/);
  return match ? Number(match[1]) : null;
}
