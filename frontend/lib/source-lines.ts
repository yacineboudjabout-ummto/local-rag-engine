import type { Nodes, Parent, Root } from "mdast";
import type { TextRange } from "@/types";

const LINES = "data-lines";

/** Blank lines instead of front matter, so that line numbers stay those of the file. */
export const hideFrontMatter = (source: string): string =>
  source
    .replace(/\r\n?/g, "\n")
    .replace(/^\uFEFF?---\n[\s\S]*?\n---[^\S\n]*(?=\n|$)/, (block) => "\n".repeat(block.split("\n").length - 1));

/** Notes on every rendered block which lines of the file it comes from. */
export function linesPlugin() {
  const mark = (node: Nodes, from: Nodes = node) => {
    if (!from.position) return;
    const { start, end } = from.position;
    node.data = {
      ...node.data,
      hProperties: { ...(node.data as { hProperties?: object })?.hProperties, [LINES]: `${start.line}-${end.line}` },
    } as Nodes["data"];
  };
  const visit = (node: Nodes) => {
    if (["paragraph", "heading", "code", "tableRow"].includes(node.type)) mark(node);
    // The paragraph in a tight list disappears when it is rendered; its item stands for it.
    if (node.type === "listItem" && node.children[0]?.type === "paragraph") mark(node, node.children[0]);
    if ("children" in node) (node as Parent).children.forEach(visit);
  };
  return (tree: Root) => visit(tree);
}

/** Positions of the characters a reader sees, with every run of spaces counted once, which is how
 * the backend counts them. */
function visibleCharacters(element: Element, keepSpaces: boolean): { node: Text; offset: number }[] {
  const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
  const found: { node: Text; offset: number }[] = [];
  let space = true;
  while (walker.nextNode()) {
    const node = walker.currentNode as Text;
    for (let offset = 0; offset < node.data.length; offset++) {
      const blank = /[ \t\f\v\n]/.test(node.data[offset] ?? "");
      if (keepSpaces || !blank || !space) found.push({ node, offset });
      space = blank;
    }
  }
  return found;
}

/** The place of a stored range in the rendered page, or null if it is not there. */
export function locate(page: Element, range: TextRange): Range | null {
  const [first, last] = range.lines;
  let best: { element: Element; from: number; size: number } | null = null;
  for (const element of page.querySelectorAll(`[${LINES}]`)) {
    const [from = 0, to = 0] = (element.getAttribute(LINES) ?? "").split("-").map(Number);
    if (from <= first && to >= last && (!best || to - from <= best.size)) best = { element, from, size: to - from };
  }
  if (!best) return null;

  let { start } = range;
  let { end } = range;
  const code = best.element.tagName === "CODE";
  const characters = visibleCharacters(best.element, code);
  if (code) {
    // Each stored range is one line of code. The fence is the line before the first one.
    const text = characters.map(({ node, offset }) => node.data[offset]).join("");
    const lines = text.split("\n");
    const index = first - best.from - 1;
    const before = lines.slice(0, index).reduce((sum, line) => sum + line.length + 1, 0);
    start += before;
    end = before + (end ?? lines[index]?.length ?? 0);
  }
  const from = characters[start];
  const to = characters[Math.min(end ?? characters.length, characters.length) - 1];
  if (!from || !to) return null;
  const result = document.createRange();
  result.setStart(from.node, from.offset);
  result.setEnd(to.node, to.offset + 1);
  return result;
}
