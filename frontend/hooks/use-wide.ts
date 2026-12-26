"use client";

import { useSyncExternalStore } from "react";

const QUERY = "(min-width: 64rem)";

/** Whether the page fits beside the answer. Same limit as `lg:` in the styles. */
export const useWide = (): boolean =>
  useSyncExternalStore(
    (notify) => {
      const media = window.matchMedia(QUERY);
      media.addEventListener("change", notify);
      return () => media.removeEventListener("change", notify);
    },
    () => window.matchMedia(QUERY).matches,
    () => true,
  );
