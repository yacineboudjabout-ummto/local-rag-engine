"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useT } from "@/components/providers/i18n";
import { Button } from "@/components/ui/button";
import { ErrorNotice, Loading } from "@/components/ui/feedback";
import { useAction } from "@/hooks/use-action";
import { useResource } from "@/hooks/use-resource";
import { api } from "@/lib/api";
import { compareRankings } from "@/lib/fusion";
import type { LocateResponse, Passage, RetrievalParams, Settings } from "@/types";
import { CompareFigure } from "./compare-figure";
import { PassagePicker, StagesPanel } from "./stages-panel";

const SHOWN = 10;
const WAIT = 250;

interface Slider {
  key: keyof RetrievalParams;
  min: number;
  max: number;
  step?: number;
}
const MAIN: Slider[] = [
  { key: "dense_weight", min: 0, max: 3, step: 0.1 },
  { key: "bm25_weight", min: 0, max: 3, step: 0.1 },
  { key: "rrf_k", min: 1, max: 200 },
  { key: "rerank_candidates", min: 1, max: 60 },
];
const MORE: Slider[] = [
  { key: "final_top_k", min: 1, max: 20 },
  { key: "dense_top_k", min: 1, max: 200 },
  { key: "bm25_top_k", min: 1, max: 200 },
];

interface Found {
  query: string;
  indexSize: number;
  dense: number[];
  bm25: number[];
}

/** Settings of one search under the hands of the user. Fusion happens in the browser at once; only
 * passages the reranker has never seen need a request. */
function Workbench({ settings }: { settings: Settings }) {
  const t = useT();
  const { strategy, ...initial } = settings.retrieval;
  const [saved, setSaved] = useState<RetrievalParams>(initial);
  const [params, setParams] = useState<RetrievalParams>(initial);
  const [query, setQuery] = useState("");
  const [found, setFound] = useState<Found | null>(null);
  const [scores, setScores] = useState<Record<number, number>>({});
  const [passages, setPassages] = useState<Map<number, Passage>>(new Map());
  const [active, setActive] = useState<number | null>(null);
  const [located, setLocated] = useState<LocateResponse | null>(null);
  const [failure, setFailure] = useState<Error | null>(null);
  const [notice, setNotice] = useState(false);
  const search = useAction(api.rankings);
  const save = useAction(api.saveSettings);
  const asked = useRef<string | null>(null);

  const now = useMemo(() => (found ? compareRankings(found, scores, params) : null), [found, scores, params]);
  const before = useMemo(() => (found ? compareRankings(found, scores, saved) : null), [found, scores, saved]);
  const remember = (list: Passage[]) =>
    setPassages((known) => new Map([...known, ...list.map((p) => [p.key, p] as const)]));

  const submit = async (text: string) => {
    const result = await search.run(text);
    if (!result) return;
    asked.current = result.query;
    setScores({});
    setLocated(null);
    setActive(null);
    setFailure(null);
    setFound({
      query: result.query,
      indexSize: result.index_size,
      dense: result.dense.map((item) => item.key),
      bm25: result.bm25.map((item) => item.key),
    });
  };

  // Scores are fetched for the current and for the saved settings, so both can be compared.
  const unscored = [...new Set([...(now?.unscored ?? []), ...(before?.unscored ?? [])])];
  const missing = unscored.join();
  useEffect(() => {
    if (!missing || !found) return;
    const timer = setTimeout(() => {
      api
        .rerank(found.query, missing.split(",").map(Number))
        .then(
          (result) => asked.current === found.query && setScores((known) => ({ ...known, ...result.scores })),
          setFailure,
        );
    }, WAIT);
    return () => clearTimeout(timer);
  }, [missing, found]);

  const keys = now ? [...new Set([...now.hybrid_rerank.slice(0, SHOWN), ...(active !== null ? [active] : [])])] : [];
  const unnamed = keys.filter((key) => !passages.has(key)).join();
  useEffect(() => {
    if (!unnamed) return;
    let current = true;
    api.passages(unnamed.split(",").map(Number)).then((list) => current && remember(list), setFailure);
    return () => {
      current = false;
    };
  }, [unnamed]);

  const locate = async (chunkId: string) => {
    if (!found) return;
    try {
      const result = await api.locate(found.query, chunkId);
      if (asked.current !== found.query) return;
      remember([result.passage]);
      setLocated(result);
      setActive(result.passage.key);
    } catch (error) {
      setFailure(error as Error);
    }
  };
  const select = (key: number) => {
    setActive(key);
    const passage = passages.get(key);
    if (passage) void locate(passage.chunk_id);
  };
  // The best passage is explained without a click.
  const first = now?.hybrid_rerank[0];
  const firstId = first !== undefined ? passages.get(first)?.chunk_id : undefined;
  const wanted = useRef<string | null>(null);
  useEffect(() => {
    if (!found || active !== null || !firstId || wanted.current === `${found.query} ${firstId}`) return;
    wanted.current = `${found.query} ${firstId}`;
    let current = true;
    api.locate(found.query, firstId).then((result) => {
      if (!current) return;
      setLocated(result);
      setActive(result.passage.key);
    }, setFailure);
    return () => {
      current = false;
    };
  }, [found, active, firstId]);

  const changed = JSON.stringify(params) !== JSON.stringify(saved);
  const noWeight = params.dense_weight + params.bm25_weight === 0;
  const total = Math.min(params.final_top_k, now?.hybrid_rerank.length ?? 0);
  const different =
    now && before ? now.hybrid_rerank.slice(0, total).filter((key, i) => before.hybrid_rerank[i] !== key).length : 0;
  const slider = ({ key, min, max, step = 1 }: Slider) => (
    <div key={key}>
      <div className="flex items-baseline justify-between gap-2 text-sm">
        <label htmlFor={`bench-${key}`}>{t(`bench.${key}`)}</label>
        <output htmlFor={`bench-${key}`} className="font-bold tabular-nums">
          {params[key]}
        </output>
      </div>
      <input
        id={`bench-${key}`}
        type="range"
        dir="ltr"
        min={min}
        // A saved value beyond the slider stays reachable.
        max={Math.max(max, saved[key])}
        step={step}
        value={params[key]}
        onChange={(event) => {
          setNotice(false);
          setParams({ ...params, [key]: event.target.valueAsNumber });
        }}
        className="mt-1 w-full accent-ink"
      />
    </div>
  );

  return (
    <div>
      <form
        className="flex max-w-[52rem] gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          if (query.trim()) void submit(query.trim());
        }}
      >
        <input
          type="search"
          aria-label={t("bench.query")}
          placeholder={t("bench.query")}
          value={query}
          maxLength={2000}
          dir="auto"
          onChange={(event) => setQuery(event.target.value)}
          className="h-11 min-w-0 flex-1 rounded-md border-[1.5px] border-line-strong bg-field px-3 font-read text-[1.0625rem] placeholder:text-ink-2"
        />
        <Button
          type="submit"
          variant="primary"
          className="h-11 px-5 font-bold"
          pending={search.pending}
          disabled={!query.trim()}
        >
          {t("ask.search")}
        </Button>
      </form>
      <div className="mt-3 max-w-[52rem] empty:hidden">
        <ErrorNotice error={search.error ?? failure} />
      </div>
      {!found && <p className="mt-6 max-w-xl text-ink-2">{t("bench.start")}</p>}
      {found && found.dense.length === 0 && found.bm25.length === 0 && <p className="mt-6">{t("ask.noPassages")}</p>}

      {found && now && before && (found.dense.length > 0 || found.bm25.length > 0) && (
        <div className="mt-7 grid gap-x-10 gap-y-8 xl:grid-cols-[minmax(0,1fr)_21rem]">
          <div className="min-w-0">
            <h2 className="text-lg font-bold">{t("bench.figure")}</h2>
            <p className="mb-4 max-w-2xl text-sm text-ink-2">{t("bench.figureText")}</p>
            {noWeight ? (
              <p className="text-bad">{t("bench.weights")}</p>
            ) : (
              <CompareFigure
                rankings={now}
                before={before.unscored.length ? now.hybrid_rerank : before.hybrid_rerank}
                keys={keys}
                passages={passages}
                active={active}
                onSelect={select}
              />
            )}
            <section aria-labelledby="tune" className="mt-4 max-w-[52rem] border-t border-line pt-4">
              <h2 id="tune" className="text-lg font-bold">
                {t("bench.tune")}
              </h2>
              <p className="text-sm text-ink-2">{t("bench.tuneText")}</p>
              <div className="mt-4 grid grid-cols-2 gap-x-7 gap-y-4 md:grid-cols-4">{MAIN.map(slider)}</div>
              <details className="mt-3 text-sm">
                <summary className="w-fit text-ink-2">{t("bench.more")}</summary>
                <div className="mt-3 grid grid-cols-2 gap-x-7 gap-y-4 md:grid-cols-4">{MORE.map(slider)}</div>
              </details>
              <div className="mt-3 flex min-h-9 flex-wrap items-center gap-x-4 gap-y-2 text-sm">
                <p role="status" className="min-w-0 flex-1 basis-64 text-ink-2">
                  {now.unscored.length > 0
                    ? t("bench.scoring", { count: now.unscored.length })
                    : notice
                      ? t("bench.saved")
                      : changed && t("bench.changed", { count: different, total })}
                </p>
                {changed && (
                  <>
                    <Button onClick={() => setParams(saved)}>{t("bench.reset")}</Button>
                    <Button
                      pending={save.pending}
                      disabled={noWeight}
                      onClick={async () => {
                        if (!(await save.run({ retrieval: { ...params, strategy } }))) return;
                        setSaved(params);
                        setNotice(true);
                      }}
                    >
                      {t("bench.save")}
                    </Button>
                  </>
                )}
              </div>
              <ErrorNotice error={save.error} />
            </section>
          </div>
          <aside className="min-w-0 xl:border-s xl:border-line xl:ps-7">
            {located && located.passage.key === active ? (
              <StagesPanel located={located} rankings={now} params={params} matching={found.bm25.length} />
            ) : (
              <p className="text-sm text-ink-2">{t("why.pick")}</p>
            )}
            <PassagePicker onPick={(id) => void locate(id)} />
          </aside>
        </div>
      )}
    </div>
  );
}

export function Bench() {
  const settings = useResource(api.settings);
  if (settings.error && !settings.data) return <ErrorNotice error={settings.error} />;
  return settings.data ? <Workbench settings={settings.data} /> : <Loading />;
}
