"use client";

import { useCallback, useEffect, useRef } from "react";

/** Distance in pixels within which the reader counts as being at the end. */
const NEAR = 120;

/** Keeps the end of a growing text in view, until the reader scrolls up. Scrolling back down to
 * the end, or calling `follow`, takes it up again. */
export function useFollow(content: unknown) {
  const end = useRef<HTMLDivElement>(null);
  const following = useRef(false);
  const lastY = useRef(0);

  useEffect(() => {
    const onScroll = () => {
      const y = window.scrollY;
      // Only the reader scrolls up; following and a growing page move down or not at all.
      if (y < lastY.current - 2) following.current = false;
      else if (end.current && end.current.getBoundingClientRect().top <= window.innerHeight + NEAR && y > lastY.current)
        following.current = true;
      lastY.current = y;
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  useEffect(() => {
    // The scroll event comes a frame later than the scrolling. Text that arrives in between must not
    // take the reader back.
    if (window.scrollY < lastY.current - 2) following.current = false;
    if (!following.current) return;
    end.current?.scrollIntoView({ block: "end" });
    lastY.current = window.scrollY;
  }, [content]);

  return {
    end,
    follow: useCallback(() => {
      following.current = true;
    }, []),
  };
}
