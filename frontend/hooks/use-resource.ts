"use client";

import { useCallback, useEffect, useRef, useState } from "react";

export interface Resource<T> {
  data: T | null;
  error: Error | null;
  loading: boolean;
  reload: () => void;
}

/** Loads data and optionally polls. `pollWhile` decides after every load whether to go on, so
 * pages only poll while something is actually running. Pass a stable `load` (useCallback). */
export function useResource<T>(
  load: ((signal: AbortSignal) => Promise<T>) | null,
  pollWhile?: (data: T) => boolean,
  intervalMs = 1000,
): Resource<T> {
  const [state, setState] = useState<{ source: unknown; data: T | null; error: Error | null }>({
    source: null,
    data: null,
    error: null,
  });
  const [version, setVersion] = useState(0);
  const pollRef = useRef(pollWhile);
  useEffect(() => {
    pollRef.current = pollWhile;
  });

  useEffect(() => {
    if (!load) return;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;

    const run = async () => {
      try {
        const data = await load(controller.signal);
        if (controller.signal.aborted) return;
        setState({ source: load, data, error: null });
        if (pollRef.current?.(data)) timer = setTimeout(run, intervalMs);
      } catch (error) {
        if (controller.signal.aborted) return;
        setState((previous) => ({
          source: load,
          data: previous.source === load ? previous.data : null,
          error: error instanceof Error ? error : new Error(String(error)),
        }));
        // Recover by itself when the backend comes back.
        timer = setTimeout(run, 5000);
      }
    };
    void run();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [load, version, intervalMs]);

  const reload = useCallback(() => setVersion((value) => value + 1), []);
  const current = state.source === load;
  return {
    data: current ? state.data : null,
    error: current ? state.error : null,
    loading: load !== null && !current,
    reload,
  };
}
