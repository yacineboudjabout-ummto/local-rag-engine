import { render } from "@testing-library/react";
import Markdown from "react-markdown";
import { describe, expect, it } from "vitest";
import { claimsPlugin } from "@/lib/claims";
import { flowFromHits, flowFromStages, type Stages } from "@/lib/flow";
import { ar } from "@/lib/i18n/ar";
import { en } from "@/lib/i18n/en";
import { fr } from "@/lib/i18n/fr";
import { translator } from "@/lib/i18n";
import { linkCitations } from "@/lib/citations";
import { hideFrontMatter, linesPlugin, locate } from "@/lib/source-lines";
import { placeTabs } from "@/lib/tabs";
import type { TextRange } from "@/types";
import { makeHit } from "./helpers";

function claims(text: string): [string, string][] {
  const { container } = render(<Markdown rehypePlugins={[claimsPlugin]}>{linkCitations(text)}</Markdown>);
  return [...container.querySelectorAll("[data-sources]")].map((node) => [
    node.getAttribute("data-sources") ?? "",
    (node.textContent ?? "").trim(),
  ]);
}

describe("claims", () => {
  it("joins a citation with the sentence it stands in", () => {
    expect(claims("Stop writes first [Source 2]. Decide **within 20 minutes** [Source 1, Page 2].")).toEqual([
      ["2", "Stop writes first 2."],
      ["1", "Decide within 20 minutes 1."],
    ]);
  });
  it("accepts a citation after the full stop", () => {
    expect(claims("First thing. Second thing. [Source 3] Third.")).toEqual([["3", "Second thing. 3"]]);
  });
  it("keeps several sources of one sentence together", () => {
    expect(claims("Both agree [Source 1][Source 4, Page 2].")).toEqual([["1 4", "Both agree 14."]]);
  });
  it("works in lists and in Arabic, and leaves other text alone", () => {
    expect(claims("- One [Source 1]\n- Two\n\nهل تعمل؟ نعم تعمل [Source 2].")).toEqual([
      ["1", "One 1"],
      ["2", "نعم تعمل 2."],
    ]);
  });
  it("gives the same result every time it is rendered", () => {
    const text = "It takes a while [Source 1]. First, stop the writes [Source 2].";
    const once = claims(text);
    expect(once).toEqual([
      ["1", "It takes a while 1."],
      ["2", "First, stop the writes 2."],
    ]);
    expect(claims(text)).toEqual(once);
  });
  it("keeps the full stop with the citation before it", () => {
    const { container } = render(
      <Markdown rehypePlugins={[claimsPlugin]}>{linkCitations("It takes long [Source 1]. Next one.")}</Markdown>,
    );
    expect(container.querySelector("[data-together]")?.textContent).toBe("1.");
    expect(container.textContent).toBe("It takes long 1. Next one.");
  });
  it("does not end a sentence inside a number or a version", () => {
    expect(claims("Use TLS 1.3 or v2.1 only [Source 1].")).toEqual([["1", "Use TLS 1.3 or v2.1 only 1."]]);
  });
});

describe("rendered Markdown", () => {
  const source = [
    "---", "title: T", "---", "# T", "", "The *first* one", "is here. The second one is `there`.", "",
    "- one item", "- two items", "", "```", "code a", "code b", "```", "", "| a | b |", "|---|---|", "| 1 | 2 |",
  ].join("\n"); // prettier-ignore
  const marked = (range: TextRange) => {
    const { container } = render(<Markdown remarkPlugins={[linesPlugin]}>{hideFrontMatter(source)}</Markdown>);
    return locate(container, range)?.toString();
  };

  it("finds the ranges the backend stored", () => {
    expect(marked({ lines: [6, 7], start: 0, end: 22 })?.replace(/\s+/g, " ")).toBe("The first one is here.");
    expect(marked({ lines: [6, 7], start: 23, end: 47 })?.replace(/\s+/g, " ")).toBe("The second one is there.");
    expect(marked({ lines: [10, 10], start: 0, end: 9 })).toBe("two items");
    expect(marked({ lines: [14, 14], start: 0, end: 6 })).toBe("code b");
    expect(marked({ lines: [4, 4], start: 0, end: null })).toBe("T");
  });
  it("says so if the lines do not exist", () => {
    expect(marked({ lines: [90, 91], start: 0, end: 5 })).toBeUndefined();
  });
  it("keeps line numbers when the front matter is hidden", () => {
    expect(hideFrontMatter(source).split("\n").indexOf("# T")).toBe(3);
    expect(hideFrontMatter(source)).not.toContain("title:");
  });
});

describe("rank flow data", () => {
  const ranking = (...keys: number[]) => keys.map((key) => ({ key, score: 1 }));
  const stages: Stages = {};
  it("shows only what has finished", () => {
    stages.dense = { ranking: ranking(1, 2, 3), ms: 20 };
    const first = flowFromStages(stages, 2);
    expect(first.columns.map((c) => c.length)).toEqual([3, 0, 0, 0]);
    expect(first.paths).toEqual([]);
    stages.bm25 = { ranking: ranking(3, 9), ms: 21 };
    stages.fused = { ranking: ranking(3, 1, 2, 9), ms: 22 };
    expect(flowFromStages(stages, 2).paths.map((p) => p.key)).toEqual([3, 1]);
    stages.reranked = { ranking: ranking(9, 3, 1, 2), ms: 300 };
    const last = flowFromStages(stages, 2);
    expect(last.paths).toEqual([
      { key: 9, dense: null, bm25: 2, fused: 4, final: 1 },
      { key: 3, dense: 3, bm25: 1, fused: 1, final: 2 },
    ]);
    expect([last.compared, last.ms]).toEqual([4, 300]);
  });
  it("draws a stored answer from the ranks of its passages", () => {
    const flow = flowFromHits([makeHit(1), makeHit(2)], true, 311);
    expect(flow.paths[1]).toEqual({ key: 2, dense: 2, bm25: 3, fused: 2, final: 2 });
    expect(flow.compared).toBeNull(); // not stored, so it is not claimed
  });
});

describe("page tabs", () => {
  it("stand at their passage and never cover each other", () => {
    const tabs = placeTabs([0.1, 0.12, null, 0.9], 0.05);
    [0.1, 0.15, 0.95, 0.9].forEach((place, index) => expect(tabs[index]).toBeCloseTo(place));
  });
});

describe("languages", () => {
  it("uses the plural forms of the language", () => {
    expect(translator("en")("ask.passages", { count: 1 })).toBe("1 passage found");
    expect(translator("fr")("ask.passages", { count: 0 })).toBe("0 passage trouvé");
    expect(translator("ar")("ask.passages", { count: 2 })).toBe("عُثر على مقطعين");
    // Invisible marks keep "392 ms" in order inside Arabic text.
    expect(translator("ar")("found.time", { time: "392 ms" })).toBe("خلال \u2068392 ms\u2069");
    expect(translator("ar")("ask.passages", { count: 5 })).toBe("عُثر على 5 مقاطع");
  });
  it("has the same placeholders in every language", () => {
    const names = (message: unknown) =>
      [...new Set(JSON.stringify(message).match(/\{(?!count)\w+\}/g) ?? [])].toSorted().join();
    for (const [key, text] of Object.entries(en)) {
      expect([key, names(fr[key as keyof typeof en])]).toEqual([key, names(text)]);
      expect([key, names(ar[key as keyof typeof en])]).toEqual([key, names(text)]);
    }
  });
});
