"use client";

import { Search } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { ErrorNotice, Loading } from "@/components/ui/feedback";
import { controlLook } from "@/components/ui/fields";
import { PageHeader } from "@/components/ui/layout";
import { StrategyPicker } from "@/components/ui/strategy";
import { useAction } from "@/hooks/use-action";
import { useResource } from "@/hooks/use-resource";
import { api } from "@/lib/api";
import { STRATEGY } from "@/lib/strategies";
import type { CompareResponse, RetrievalParams, SearchResponse, Settings, Strategy } from "@/types";
import { ParamsForm, paramsValid } from "./params-form";
import { CompareResults, SearchResults } from "./results";

type Mode = Strategy | "compare";
type Result = { kind: "single"; data: SearchResponse } | { kind: "compare"; data: CompareResponse };

async function execute(query: string, mode: Mode, params: RetrievalParams): Promise<Result> {
  return mode === "compare"
    ? { kind: "compare", data: await api.compare(query, params) }
    : { kind: "single", data: await api.search(query, mode, params) };
}

function PlaygroundForm({ settings }: { settings: Settings }) {
  const { strategy: savedStrategy, ...savedParams } = settings.retrieval;
  const [query, setQuery] = useState("");
  const [mode, setMode] = useState<Mode>(savedStrategy);
  const [params, setParams] = useState<RetrievalParams>(savedParams);
  const [result, setResult] = useState<Result | null>(null);
  const { run, pending, error } = useAction(execute);

  const submit = async (nextMode: Mode) => {
    if (!query.trim() || !paramsValid(params)) return;
    const outcome = await run(query, nextMode, params);
    if (outcome) setResult(outcome);
  };

  return (
    <div className="space-y-6">
      <form
        className="space-y-4 rounded-lg bg-surface p-5"
        onSubmit={(event) => {
          event.preventDefault();
          void submit(mode);
        }}
      >
        <div className="flex gap-2">
          <input
            type="search"
            aria-label="Query"
            placeholder="Ask something or enter an exact term, such as an error code"
            className={`${controlLook} h-11 w-full min-w-0 text-base`}
            value={query}
            maxLength={2000}
            onChange={(event) => setQuery(event.target.value)}
          />
          <Button
            type="submit"
            variant="primary"
            className="h-11 px-5"
            pending={pending}
            disabled={!query.trim() || !paramsValid(params)}
            icon={<Search />}
          >
            Search
          </Button>
        </div>
        <StrategyPicker<Mode>
          label="Retrieval strategy"
          value={mode}
          extra={[{ value: "compare", label: "Compare all" }]}
          onChange={(next) => {
            setMode(next);
            if (result) void submit(next);
          }}
        />
        <p className="text-sm text-ink-2">
          {mode === "compare" ? "Runs the same query through all four strategies." : STRATEGY[mode].description}
        </p>
        <details>
          <summary className="w-fit text-sm font-medium">Retrieval parameters</summary>
          <div className="mt-4">
            <ParamsForm params={params} onChange={setParams} strategy={mode} />
          </div>
        </details>
      </form>
      <ErrorNotice error={error} />
      {result?.kind === "single" && <SearchResults response={result.data} />}
      {result?.kind === "compare" && <CompareResults response={result.data} />}
    </div>
  );
}

export function Playground() {
  const settings = useResource(api.settings);
  return (
    <>
      <PageHeader
        title="Retrieval playground"
        description="Search the library without generating an answer, and see why each passage was ranked where it is."
      />
      <ErrorNotice error={settings.error} />
      {settings.loading && <Loading />}
      {settings.data && <PlaygroundForm settings={settings.data} />}
    </>
  );
}
