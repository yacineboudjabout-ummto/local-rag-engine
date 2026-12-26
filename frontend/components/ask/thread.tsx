"use client";

import { useEffect, useRef } from "react";

interface Props {
  /** The answer that is open in the reader. */
  exchangeId: string;
  color: string;
}

const visible = (rect: DOMRect, area: DOMRect) =>
  rect.bottom > area.top + 4 && rect.top < area.bottom - 4 && rect.width > 0;

/** Rectangles of the marked passage, however the page is drawn. */
function markedRects(): DOMRect[] {
  const marks = [...document.querySelectorAll("[data-reader-stage] [data-mark]")];
  if (marks.length) return marks.map((mark) => mark.getBoundingClientRect());
  if (typeof Highlight === "undefined") return [];
  const painted = CSS.highlights.get("passage");
  return painted ? [...painted].flatMap((range) => [...(range as Range).getClientRects()]) : [];
}

/** The line from the sentence to its passage. It is drawn over the page and follows scrolling. It
 * starts at the passage the reader has marked, which is not always the one that is pointed at. */
export function Thread({ exchangeId, color }: Props) {
  const path = useRef<SVGPathElement>(null);

  useEffect(() => {
    let frame = 0;
    const draw = () => {
      frame = 0;
      const line = path.current;
      const answer = document.querySelector(`[data-exchange="${exchangeId}"]`);
      const stage = document.querySelector<HTMLElement>("[data-reader-stage]");
      const cite = answer?.querySelector(`[data-cite="${stage?.dataset.shows || "none"}"]`);
      if (!line) return;
      const hide = () => line.setAttribute("d", "");
      if (!answer || !stage || !cite) return hide();

      const area = stage.getBoundingClientRect();
      const marks = markedRects().filter((rect) => visible(rect, area));
      const from = cite.getBoundingClientRect();
      const composer = document.querySelector("[data-composer]")?.getBoundingClientRect();
      const floor = composer && composer.top > 0 ? composer.top : window.innerHeight;
      if (marks.length === 0 || from.bottom < 0 || from.top > floor) return hide();

      // Everything is computed for left to right; in the other direction x is mirrored.
      const rtl = document.documentElement.dir === "rtl";
      const x = (value: number) => (rtl ? window.innerWidth - value : value);
      const left = (rect: DOMRect) => (rtl ? window.innerWidth - rect.right : rect.left);
      const right = (rect: DOMRect) => (rtl ? window.innerWidth - rect.left : rect.right);

      const y = from.top + from.height / 2;
      const top = Math.min(...marks.map((r) => r.top)) + 2;
      const bottom = Math.max(...marks.map((r) => r.bottom)) - 2;
      const middle = Math.max(area.top + 6, Math.min((top + bottom) / 2, area.bottom - 6));
      // Rendered Markdown has bullets and numbers right beside its text.
      const bracket = Math.min(...marks.map(left)) - (stage.querySelector("[data-text-page]") ? 22 : 8);
      const text = answer.querySelector("[data-answer]")?.getBoundingClientRect() ?? from;
      // A line through the words that follow would look as if they were crossed out.
      const range = document.createRange();
      const words = document.createTreeWalker(answer.querySelector("[data-answer]") ?? answer, NodeFilter.SHOW_TEXT);
      let crowded = false;
      while (!crowded && words.nextNode()) {
        const node = words.currentNode as Text;
        if (!node.data.trim() || node.parentElement?.closest("[role=tooltip]")) continue;
        range.selectNodeContents(node);
        crowded = [...range.getClientRects()].some((r) => r.top < y && r.bottom > y && right(r) > right(from) + 14);
      }
      const start = crowded ? right(text) + 8 : right(from) + 7;
      // Straight along the sentence, down through the gutter, straight to the passage.
      const bend = Math.max(start, left(area) - 40);
      const arrive = Math.max(bend + 22, left(area) + 10);
      const half = (bend + arrive) / 2;
      line.setAttribute(
        "d",
        `M${x(start)} ${y}H${x(bend)}C${x(half)} ${y} ${x(half)} ${middle} ${x(arrive)} ${middle}H${x(bracket)}` +
          `M${x(bracket + 5)} ${top}H${x(bracket)}V${bottom}H${x(bracket + 5)}`,
      );
    };
    const schedule = () => {
      if (!frame) frame = requestAnimationFrame(draw);
    };
    schedule();
    // The page is drawn a moment later, and a growing answer moves everything below it.
    const observer = new MutationObserver(schedule);
    observer.observe(document.getElementById("content") ?? document.body, {
      subtree: true, childList: true, attributes: true, attributeFilter: ["style", "data-ready", "aria-pressed", "data-shows"],
    }); // prettier-ignore
    window.addEventListener("scroll", schedule, { passive: true, capture: true });
    window.addEventListener("resize", schedule);
    return () => {
      cancelAnimationFrame(frame);
      observer.disconnect();
      window.removeEventListener("scroll", schedule, { capture: true });
      window.removeEventListener("resize", schedule);
    };
  }, [exchangeId]);

  return (
    <svg aria-hidden data-thread className="pointer-events-none fixed inset-0 z-10 h-dvh w-screen max-lg:hidden">
      <path ref={path} fill="none" stroke={color} strokeWidth="2" strokeLinecap="round" />
    </svg>
  );
}
