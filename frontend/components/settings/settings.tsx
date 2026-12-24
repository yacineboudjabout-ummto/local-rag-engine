"use client";

import { useState } from "react";
import { ParamsForm, paramsValid } from "@/components/playground/params-form";
import { Button } from "@/components/ui/button";
import { ErrorNotice, Loading, Notice } from "@/components/ui/feedback";
import { CheckField, NumberField, SelectField, TextField } from "@/components/ui/fields";
import { PageHeader, Panel } from "@/components/ui/layout";
import { StrategyPicker } from "@/components/ui/strategy";
import { useAction } from "@/hooks/use-action";
import { useResource } from "@/hooks/use-resource";
import { api } from "@/lib/api";
import { plural, shortModel } from "@/lib/format";
import type { LlmCheck, RetrievalParams, Settings as SettingsData, SettingsSection, SettingsUpdate } from "@/types";

const SECTIONS: SettingsSection[] = ["embedding", "reranker", "chunking", "retrieval", "llm", "evaluation"];
const DEFAULT_URLS = { none: "", ollama: "http://127.0.0.1:11434", openai: "http://127.0.0.1:8080/v1" };

/** Only the sections that differ, so two open tabs do not overwrite each other's changes. */
export function changedSections(saved: SettingsData, draft: SettingsData, apiKey: string | null): SettingsUpdate {
  const change: SettingsUpdate = {};
  for (const section of SECTIONS) {
    if (JSON.stringify(saved[section]) !== JSON.stringify(draft[section])) {
      Object.assign(change, { [section]: draft[section] });
    }
  }
  if (apiKey !== null) change.llm_api_key = apiKey;
  return change;
}

function CheckResult({ check }: { check: LlmCheck }) {
  if (check.reachable && check.model_available) return <Notice tone="good">Connected. The model is available.</Notice>;
  return (
    <Notice tone={check.reachable ? "warn" : "bad"}>
      {check.message}
      {check.models.length > 0 && <span className="block text-ink-2">Available: {check.models.join(", ")}</span>}
    </Notice>
  );
}

function SettingsForm({ initial }: { initial: SettingsData }) {
  const [saved, setSaved] = useState(initial);
  const [draft, setDraft] = useState(initial);
  const [apiKey, setApiKey] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [check, setCheck] = useState<LlmCheck | null>(null);
  const save = useAction(api.saveSettings);
  const test = useAction(api.checkLlm);
  const rebuild = useAction(api.rebuildIndex);

  const set = <S extends SettingsSection>(section: S, values: Partial<SettingsData[S]>) => {
    setNotice(null);
    setDraft((current) => ({ ...current, [section]: { ...current[section], ...values } }));
  };
  const change = changedSections(saved, draft, apiKey);
  const dirty = Object.keys(change).length > 0;
  const { strategy, ...params } = draft.retrieval;
  const valid = paramsValid(params) && draft.chunking.chunk_overlap <= draft.chunking.chunk_size / 2;

  const submit = async (): Promise<boolean> => {
    const result = await save.run(change);
    if (!result) return false;
    setSaved(result);
    setDraft(result);
    setApiKey(null);
    setNotice("Settings saved.");
    return true;
  };
  const testConnection = async () => {
    setCheck(null);
    if (dirty && !(await submit())) return;
    setCheck((await test.run()) ?? null);
  };
  const usesLlm = draft.llm.provider !== "none";
  const chunkingChanged = JSON.stringify(saved.chunking) !== JSON.stringify(initial.chunking);

  return (
    <form
      className="space-y-4"
      onSubmit={(event) => {
        event.preventDefault();
        void submit();
      }}
    >
      <Panel
        title="Language model"
        description="Writes the answers in chat and judges them in evaluations. Search works without one."
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <SelectField
            label="Provider"
            value={draft.llm.provider}
            options={[
              { value: "none", label: "None" },
              { value: "ollama", label: "Ollama" },
              { value: "openai", label: "OpenAI-compatible server" },
            ]}
            onChange={(value) => {
              const provider = value as SettingsData["llm"]["provider"];
              const untouched = Object.values(DEFAULT_URLS).includes(draft.llm.base_url);
              set("llm", {
                provider,
                ...(untouched && provider !== "none" ? { base_url: DEFAULT_URLS[provider] } : {}),
              });
            }}
          />
          {usesLlm && (
            <>
              <TextField
                label="Model"
                value={draft.llm.model}
                placeholder={
                  draft.llm.provider === "ollama" ? "for example llama3.2:3b" : "Name as the server lists it"
                }
                onChange={(model) => set("llm", { model })}
              />
              <TextField
                label="Address"
                type="url"
                value={draft.llm.base_url}
                hint={
                  draft.llm.provider === "openai"
                    ? "Usually ends in /v1. Questions and passages are sent there."
                    : "Where Ollama is running"
                }
                onChange={(base_url) => set("llm", { base_url })}
              />
              {draft.llm.provider === "openai" && (
                <TextField
                  label="API key"
                  type="password"
                  autoComplete="off"
                  value={apiKey ?? ""}
                  placeholder={saved.llm_api_key_set ? "A key is saved" : "Not needed for most local servers"}
                  hint={
                    saved.llm_api_key_set ? (
                      <button type="button" className="underline underline-offset-4" onClick={() => setApiKey("")}>
                        {apiKey === "" ? "The saved key will be removed" : "Remove the saved key"}
                      </button>
                    ) : (
                      "Stored on this computer and never shown again"
                    )
                  }
                  onChange={(value) => setApiKey(value || null)}
                />
              )}
              <NumberField
                label="Temperature"
                hint="Low values stay closer to the sources"
                value={draft.llm.temperature}
                min={0}
                max={2}
                step={0.1}
                onChange={(temperature) => set("llm", { temperature })}
              />
              <NumberField
                label="Longest answer"
                hint="In tokens"
                value={draft.llm.max_tokens}
                min={16}
                max={16384}
                onChange={(max_tokens) => set("llm", { max_tokens })}
              />
              <NumberField
                label="Context window"
                hint="In tokens. Limits how many passages fit into the prompt"
                value={draft.llm.context_window}
                min={512}
                max={1000000}
                onChange={(context_window) => set("llm", { context_window })}
              />
              <NumberField
                label="Timeout"
                hint="In seconds"
                value={draft.llm.timeout_seconds}
                min={5}
                max={3600}
                onChange={(timeout_seconds) => set("llm", { timeout_seconds })}
              />
              <NumberField
                label="Relevance limit"
                hint="With reranking, questions whose best passage scores lower are declined without asking the model"
                value={draft.llm.min_relevance}
                min={-100}
                max={100}
                step={0.5}
                onChange={(min_relevance) => set("llm", { min_relevance })}
              />
              <CheckField
                label="Stream answers"
                hint="Show text while it is being written"
                checked={draft.llm.stream}
                onChange={(stream) => set("llm", { stream })}
              />
            </>
          )}
        </div>
        {usesLlm && (
          <div className="mt-5 space-y-3">
            <Button pending={test.pending} onClick={testConnection}>
              {dirty ? "Save and test connection" : "Test connection"}
            </Button>
            <ErrorNotice error={test.error} />
            {check && <CheckResult check={check} />}
          </div>
        )}
      </Panel>

      <Panel title="Retrieval" description="Defaults for chat, the playground and evaluations.">
        <div className="mb-5">
          <StrategyPicker
            label="Default strategy"
            value={strategy}
            onChange={(value) => set("retrieval", { strategy: value })}
          />
        </div>
        <ParamsForm params={params} strategy="compare" onChange={(next: RetrievalParams) => set("retrieval", next)} />
      </Panel>

      <Panel
        title="Models for search"
        description="Names from the Hugging Face Hub. A new model is downloaded once and then runs on this computer."
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField
            label="Embedding model"
            value={draft.embedding.model}
            hint="Takes effect when the library is rebuilt"
            onChange={(model) => set("embedding", { model })}
          />
          <TextField
            label="Reranker"
            value={draft.reranker.model}
            hint="Takes effect immediately"
            onChange={(model) => set("reranker", { model })}
          />
          <NumberField
            label="Embedding batch size"
            value={draft.embedding.batch_size}
            min={1}
            max={512}
            onChange={(batch_size) => set("embedding", { batch_size })}
          />
          <NumberField
            label="Reranking batch size"
            value={draft.reranker.batch_size}
            min={1}
            max={256}
            onChange={(batch_size) => set("reranker", { batch_size })}
          />
        </div>
      </Panel>

      <Panel
        title="Chunking"
        description="How documents are split. Existing documents keep their chunks until they are reindexed."
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <NumberField
            label="Chunk size"
            hint="In tokens. Lowered automatically if the embedding model reads less"
            value={draft.chunking.chunk_size}
            min={40}
            max={2000}
            onChange={(chunk_size) => set("chunking", { chunk_size })}
          />
          <NumberField
            label="Overlap"
            hint="In tokens, at most half of the chunk size"
            value={draft.chunking.chunk_overlap}
            min={0}
            max={Math.min(500, Math.floor(draft.chunking.chunk_size / 2) || 0)}
            onChange={(chunk_overlap) => set("chunking", { chunk_overlap })}
          />
        </div>
        <div className="mt-5 space-y-3">
          {(saved.index_stale || chunkingChanged) && (
            <Notice tone="warn">
              {saved.index_stale
                ? `The library was built with ${shortModel(saved.index_embedding_model ?? "")} and keeps using it until it is rebuilt.`
                : "Rebuild the library to apply the new chunking to existing documents."}
            </Notice>
          )}
          <Button
            pending={rebuild.pending}
            disabled={dirty}
            title={dirty ? "Save your changes first" : undefined}
            onClick={async () => {
              const result = await rebuild.run();
              if (result)
                setNotice(`Rebuilding ${plural(result.documents, "document")}. Progress is shown under Documents.`);
            }}
          >
            Rebuild library
          </Button>
          <ErrorNotice error={rebuild.error} />
        </div>
      </Panel>

      <Panel title="Evaluation">
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField
            label="K values"
            hint="Separated by commas, for example 1, 3, 5, 10"
            defaultValue={draft.evaluation.k_values.join(", ")}
            onChange={(text) =>
              set("evaluation", {
                k_values: text
                  .split(",")
                  .map((part) => Number.parseInt(part, 10))
                  .filter(Number.isFinite),
              })
            }
          />
          <NumberField
            label="Benchmark passes"
            hint="More passes give steadier latency"
            value={draft.evaluation.benchmark_repeats}
            min={1}
            max={50}
            onChange={(benchmark_repeats) => set("evaluation", { benchmark_repeats })}
          />
          <NumberField
            label="Answers per evaluation"
            hint="Each one needs two calls to the language model"
            value={draft.evaluation.max_generated_answers}
            min={0}
            max={500}
            onChange={(max_generated_answers) => set("evaluation", { max_generated_answers })}
          />
          <TextField
            label="Judge model"
            hint="On the same server. Empty uses the chat model. Small models are poor judges"
            value={draft.evaluation.judge_model}
            onChange={(judge_model) => set("evaluation", { judge_model })}
          />
          <CheckField
            label="Judge faithfulness"
            hint="Generate answers and check them against the passages"
            checked={draft.evaluation.faithfulness_enabled}
            onChange={(faithfulness_enabled) => set("evaluation", { faithfulness_enabled })}
          />
        </div>
      </Panel>

      <div className="sticky bottom-4 space-y-2">
        <ErrorNotice error={save.error} />
        {notice && !dirty && <Notice tone="good">{notice}</Notice>}
        {dirty && (
          <div className="flex items-center justify-between gap-3 rounded-lg border border-line-strong bg-surface p-3 shadow-lg">
            <span className="text-sm">{valid ? "You have unsaved changes." : "Some values are not valid."}</span>
            <div className="flex gap-2">
              <Button
                onClick={() => {
                  setDraft(saved);
                  setApiKey(null);
                }}
              >
                Discard
              </Button>
              <Button type="submit" variant="primary" pending={save.pending} disabled={!valid}>
                Save settings
              </Button>
            </div>
          </div>
        )}
      </div>
    </form>
  );
}

export function Settings() {
  const settings = useResource(api.settings);
  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader title="Settings" />
      <ErrorNotice error={settings.error} />
      {settings.loading && <Loading />}
      {settings.data && <SettingsForm initial={settings.data} />}
    </div>
  );
}
