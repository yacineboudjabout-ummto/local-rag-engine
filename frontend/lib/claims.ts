import type { Element, ElementContent, Root, RootContent } from "hast";
import { citedNumber } from "./citations";

const BLOCKS = new Set(["p", "li", "td", "th", "h1", "h2", "h3", "h4", "h5", "h6"]);
/** The end of a sentence: a mark, closing quotes, and then a space or nothing. */
const SENTENCE_END = /[.!?…؟。！？]+["'”’»)\]]*(?=\s|$)/g;

const ENDS = /[.!?…؟。！？]+["'”’»)\]]*$/;

const citation = (node: ElementContent): number | null =>
  node.type === "element" && node.tagName === "a" ? citedNumber(String(node.properties.href)) : null;

/** Cuts a text after every sentence, so that a sentence consists of whole nodes. */
function cut(value: string): string[] {
  const parts: string[] = [];
  let start = 0;
  for (const match of value.matchAll(SENTENCE_END)) {
    const end = match.index + match[0].length;
    parts.push(value.slice(start, end));
    start = end;
  }
  if (start < value.length) parts.push(value.slice(start));
  return parts;
}

function wrapSentences(children: ElementContent[]): ElementContent[] {
  const pieces = children.flatMap((node): ElementContent[] =>
    node.type === "text" ? cut(node.value).map((value) => ({ type: "text", value })) : [node],
  );
  const result: ElementContent[] = [];
  let sentence: ElementContent[] = [];
  let ended = false;

  const flush = () => {
    const sources = sentence.map(citation).filter((n): n is number => n !== null);
    if (sources.length === 0) result.push(...sentence);
    else {
      // The space between two sentences belongs to neither of them.
      const first = sentence[0];
      if (first?.type === "text") {
        const text = first.value.trimStart();
        if (text !== first.value) result.push({ type: "text", value: first.value.slice(0, -text.length || undefined) });
        first.value = text;
      }
      result.push({
        type: "element",
        tagName: "span",
        properties: { dataSources: [...new Set(sources)].join(" ") },
        children: keepTogether(sentence),
      });
    }
    sentence = [];
    ended = false;
  };

  for (const piece of pieces) {
    const blank = piece.type === "text" && !piece.value.trim();
    // A citation right after the full stop still belongs to the sentence before it.
    if (ended && !blank && citation(piece) === null) flush();
    sentence.push(piece);
    if (piece.type === "text") {
      if (ENDS.test(piece.value)) ended = true;
    }
  }
  flush();
  return result;
}

/** A line must not break between a citation and the full stop after it. */
function keepTogether(nodes: ElementContent[]): ElementContent[] {
  const result: ElementContent[] = [];
  for (const node of nodes) {
    const previous = result.at(-1);
    const mark = node.type === "text" ? node.value.match(/^[.,;:!?…؟،؛。]+["'”’»)\]]*/)?.[0] : undefined;
    if (node.type !== "text" || !mark || !previous || citation(previous) === null) {
      result.push(node);
      continue;
    }
    result[result.length - 1] = {
      type: "element",
      tagName: "span",
      properties: { dataTogether: "" },
      children: [previous, { type: "text", value: mark }],
    };
    if (node.value.length > mark.length) result.push({ type: "text", value: node.value.slice(mark.length) });
  }
  return result;
}

/** Wraps every sentence that has citations, so the interface can point at the sentence and not
 * only at the number. */
export function claimsPlugin() {
  const visit = (node: Root | Element) => {
    for (const child of node.children as RootContent[]) if (child.type === "element") visit(child);
    if (node.type === "element" && BLOCKS.has(node.tagName)) node.children = wrapSentences(node.children);
  };
  return visit;
}
