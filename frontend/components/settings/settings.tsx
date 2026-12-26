"use client";

import Link from "next/link";
import { useState, type ReactNode } from "react";
import { useConversations } from "@/components/ask/conversations";
import { useT } from "@/components/providers/i18n";
import { Preferences } from "@/components/shell/preferences";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { ErrorNotice, Loading, Notice } from "@/components/ui/feedback";
import { CheckField, NumberField, NumberListField, TextField } from "@/components/ui/fields";
import { StrategyPicker } from "@/components/ui/strategy";
import { useAction } from "@/hooks/use-action";
import { useResource } from "@/hooks/use-resource";
import { api } from "@/lib/api";
import { shortModel } from "@/lib/format";
import type { MessageKey } from "@/lib/i18n";
import {
  changesOf,
  LANGUAGES,
  LANGUAGES_NAMES,
  languagesOf,
  type LanguagesName,
  PRESETS,
  PRESET_NAMES,
  presetOf,
} from "@/lib/presets";
import type { RetrievalParams, Settings as SettingsData, SettingsSection, SettingsUpdate, Strategy } from "@/types";
import { LanguageModel } from "./language-model";

const SECTIONS: SettingsSection[] = ["embedding", "reranker", "chunking", "retrieval", "llm", "evaluation"];
const SECTION_NAMES: Record<string, MessageKey> = {
  embedding: "settings.embedding",
  reranker: "settings.reranker",
  chunking: "settings.documents",
  retrieval: "settings.searching",
  llm: "settings.answers",
  evaluation: "settings.measuring",
  privacy: "settings.privacy",
};
const LIMITS: { key: keyof RetrievalParams; min: number; max: number; step?: number }[] = [
  { key: "final_top_k", min: 1, max: 100 },
  { key: "rerank_candidates", min: 1, max: 200 },
  { key: "dense_weight", min: 0, max: 10, step: 0.1 },
  { key: "bm25_weight", min: 0, max: 10, step: 0.1 },
  { key: "rrf_k", min: 1, max: 1000 },
  { key: "dense_top_k", min: 1, max: 500 },
  { key: "bm25_top_k", min: 1, max: 500 },
];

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

function isValid(draft: SettingsData): boolean {
  const { retrieval, chunking, llm, evaluation } = draft;
  return (
    LIMITS.every(({ key, min, max }) => retrieval[key] >= min && retrieval[key] <= max) &&
    retrieval.dense_weight + retrieval.bm25_weight > 0 &&
    chunking.chunk_size >= 40 &&
    chunking.chunk_overlap >= 0 &&
    chunking.chunk_overlap <= chunking.chunk_size / 2 &&
    llm.max_tokens < llm.context_window &&
    evaluation.k_values.length > 0
  );
}

function Section({ title, text, children }: { title: string; text?: string; children: ReactNode }) {
  return (
    <section className="border-t border-line-strong py-7">
      <h2 className="text-lg font-bold">{title}</h2>
      {text && <p className="mt-0.5 max-w-xl text-sm text-ink-2">{text}</p>}
      <div className="mt-4">{children}</div>
    </section>
  );
}

function Advanced({ children }: { children: ReactNode }) {
  const t = useT();
  return (
    <details>
      <summary className="w-fit text-sm font-medium">{t("settings.advanced")}</summary>
      <div className="mt-4 grid gap-4 sm:grid-cols-2">{children}</div>
    </details>
  );
}

function Presets({
  retrieval,
  onChange,
}: {
  retrieval: SettingsData["retrieval"];
  onChange: (values: Partial<SettingsData["retrieval"]>) => void;
}) {
  const t = useT();
  const current = presetOf(retrieval);
  const show = (key: string, value: string | number) =>
    key === "strategy" ? t(`strategy.${value as Strategy}`) : value;
  return (
    <fieldset>
      <legend className="sr-only">{t("settings.searching")}</legend>
      {PRESET_NAMES.map((name) => {
        const changes = changesOf(name, retrieval);
        const list = changes
          .map(
            ({ key, from, to }) =>
              `${t(key === "strategy" ? "runs.strategy" : `bench.${key}`)} ${show(key, from)} › ${show(key, to)}`,
          )
          .join("; ");
        return (
          <label key={name} className="flex cursor-pointer gap-3 py-1.5">
            <input
              type="radio"
              name="preset"
              className="mt-1 size-4 shrink-0 accent-ink"
              checked={current === name}
              onChange={() => onChange(PRESETS[name])}
            />
            <span>
              <span className="block font-medium">{t(`settings.${name}`)}</span>
              <span className="block text-sm text-ink-2">
                {t(`settings.${name}Text`)} {list && <span className="block">{t("settings.changes", { list })}</span>}
              </span>
            </span>
          </label>
        );
      })}
      {current === null && <p className="ms-7 pt-1 text-sm font-medium">{t("settings.custom")}</p>}
    </fieldset>
  );
}

function Languages({ draft, onChange }: { draft: SettingsData; onChange: (name: LanguagesName) => void }) {
  const t = useT();
  const current = languagesOf(draft);
  return (
    <fieldset id="languages">
      <legend className="mb-1 font-medium">{t("settings.languages")}</legend>
      {current !== "several" && draft.unsuited_documents > 0 && (
        <div className="my-2">
          <Notice tone="warn">{t("settings.unsuited", { count: draft.unsuited_documents })}</Notice>
        </div>
      )}
      {LANGUAGES_NAMES.map((name) => (
        <label key={name} className="flex cursor-pointer gap-3 py-1.5">
          <input
            type="radio"
            name="languages"
            className="mt-1 size-4 shrink-0 accent-ink"
            checked={current === name}
            onChange={() => onChange(name)}
          />
          <span>
            <span className="block font-medium">{t(`settings.${name}`)}</span>
            <span className="block text-sm text-ink-2">{t(`settings.${name}Text`)}</span>
          </span>
        </label>
      ))}
      {current === null && <p className="ms-7 pt-1 text-sm font-medium">{t("settings.ownModels")}</p>}
    </fieldset>
  );
}

function Privacy({ initial }: { initial: boolean | null }) {
  const t = useT();
  const { keep, setKeep, reload } = useConversations();
  const save = useAction(api.saveSettings);
  const remove = useAction(api.deleteAllConversations);
  const [asking, setAsking] = useState(false);
  const [deleted, setDeleted] = useState<number | null>(null);
  return (
    <div className="space-y-4">
      <CheckField
        label={t("settings.keep")}
        hint={t("consent.text")}
        checked={keep ?? initial ?? false}
        onChange={async (value) => {
          if (await save.run({ privacy: { store_conversations: value } })) setKeep(value);
        }}
      />
      <Button variant="danger" onClick={() => setAsking(true)}>
        {t("settings.deleteAll")}
      </Button>
      {deleted !== null && <Notice tone="good">{t("settings.deletedAll", { count: deleted })}</Notice>}
      <ErrorNotice error={save.error} />
      <Dialog open={asking} title={t("settings.deleteAllTitle")} onClose={() => setAsking(false)}>
        <p className="text-sm">{t("settings.deleteAllText")}</p>
        <div className="mt-3">
          <ErrorNotice error={remove.error} />
        </div>
        <div className="mt-5 flex justify-end gap-2">
          <Button onClick={() => setAsking(false)}>{t("common.cancel")}</Button>
          <Button
            variant="danger"
            pending={remove.pending}
            onClick={async () => {
              const result = await remove.run();
              if (!result) return;
              setDeleted(result.conversations);
              reload();
              setAsking(false);
            }}
          >
            {t("settings.deleteAll")}
          </Button>
        </div>
      </Dialog>
    </div>
  );
}

function SettingsForm({ initial }: { initial: SettingsData }) {
  const t = useT();
  const [saved, setSaved] = useState(initial);
  const [draft, setDraft] = useState(initial);
  const [apiKey, setApiKey] = useState<string | null>(null);
  const [notice, setNotice] = useState<MessageKey | null>(null);
  /** Fields that keep what was typed start again after "Discard". */
  const [round, setRound] = useState(0);
  const save = useAction(api.saveSettings);
  const rebuild = useAction(api.rebuildIndex);

  const set = <S extends SettingsSection>(section: S, values: Partial<SettingsData[S]>) => {
    setNotice(null);
    setDraft((current) => ({ ...current, [section]: { ...current[section], ...values } }));
  };
  const change = changedSections(saved, draft, apiKey);
  const dirty = Object.keys(change).length > 0;
  const valid = isValid(draft);
  const submit = async () => {
    const result = await save.run(change);
    if (!result) return;
    setSaved(result);
    setDraft(result);
    setApiKey(null);
    setNotice("settings.saved");
  };

  return (
    <form
      className="pb-24"
      onSubmit={(event) => {
        event.preventDefault();
        if (dirty && valid) void submit();
      }}
    >
      {saved.reset_sections.map((section) => (
        <div key={section} className="mb-4">
          <Notice tone="warn">
            {t("settings.reset", { section: SECTION_NAMES[section] ? t(SECTION_NAMES[section]) : section })}
          </Notice>
        </div>
      ))}
      <Section title={t("settings.answers")} text={t("settings.answersText")}>
        <LanguageModel
          key={round}
          llm={draft.llm}
          hasKey={saved.llm_api_key_set}
          apiKey={apiKey}
          onChange={(values) => set("llm", values)}
          onKey={setApiKey}
          advanced={(children) => <Advanced>{children}</Advanced>}
        />
      </Section>

      <Section title={t("settings.searching")} text={t("settings.searchingText")}>
        <Presets retrieval={draft.retrieval} onChange={(values) => set("retrieval", values)} />
        <div className="mt-4">
          <Advanced>
            <div className="sm:col-span-2">
              <StrategyPicker
                label={t("strategy.label")}
                value={draft.retrieval.strategy}
                onChange={(strategy) => set("retrieval", { strategy })}
              />
            </div>
            {LIMITS.map(({ key, ...limits }) => (
              <NumberField
                key={key}
                label={t(`bench.${key}`)}
                value={draft.retrieval[key]}
                {...limits}
                onChange={(value) => set("retrieval", { [key]: value })}
              />
            ))}
            {draft.retrieval.dense_weight + draft.retrieval.bm25_weight === 0 && (
              <p className="text-sm text-bad">{t("bench.weights")}</p>
            )}
          </Advanced>
        </div>
      </Section>

      <Section title={t("settings.documents")} text={t("settings.documentsText")}>
        <div className="space-y-5">
          {saved.stale_reasons.length > 0 && (
            <Notice
              tone="warn"
              action={
                <Button
                  pending={rebuild.pending}
                  disabled={dirty}
                  title={dirty ? t("settings.saveFirst") : undefined}
                  onClick={async () => {
                    if (await rebuild.run()) setNotice("settings.rebuilding");
                  }}
                >
                  {t("settings.rebuild")}
                </Button>
              }
            >
              {saved.stale_reasons.map((reason) => (
                <p key={reason}>
                  {t(`settings.stale.${reason}`, {
                    count: saved.stale_documents,
                    model: shortModel(saved.index_embedding_model ?? ""),
                  })}
                </p>
              ))}
            </Notice>
          )}
          <ErrorNotice error={rebuild.error} />
          <Languages
            draft={draft}
            onChange={(name) => {
              set("embedding", { model: LANGUAGES[name].embedding });
              set("reranker", { model: LANGUAGES[name].reranker });
            }}
          />
          <div className="grid gap-4 sm:grid-cols-2">
            <NumberField
              label={t("doc.size")}
              value={draft.chunking.chunk_size}
              min={40}
              max={2000}
              onChange={(chunk_size) => set("chunking", { chunk_size })}
            />
            <NumberField
              label={t("doc.overlap")}
              value={draft.chunking.chunk_overlap}
              min={0}
              max={Math.min(500, Math.floor(draft.chunking.chunk_size / 2) || 0)}
              onChange={(chunk_overlap) => set("chunking", { chunk_overlap })}
            />
          </div>
          <p className="text-sm text-ink-2">
            <Link href="/library" className="underline underline-offset-4">
              {t("settings.preview")}
            </Link>
          </p>
          <Advanced>
            <TextField
              label={t("settings.embedding")}
              hint={t("settings.hub")}
              dir="ltr"
              value={draft.embedding.model}
              onChange={(model) => set("embedding", { model })}
            />
            <TextField
              label={t("settings.reranker")}
              dir="ltr"
              value={draft.reranker.model}
              onChange={(model) => set("reranker", { model })}
            />
            <NumberField
              label={t("settings.batchEmbedding")}
              value={draft.embedding.batch_size}
              min={1}
              max={512}
              onChange={(batch_size) => set("embedding", { batch_size })}
            />
            <NumberField
              label={t("settings.batchReranker")}
              value={draft.reranker.batch_size}
              min={1}
              max={256}
              onChange={(batch_size) => set("reranker", { batch_size })}
            />
          </Advanced>
        </div>
      </Section>

      <Section title={t("settings.privacy")}>
        <Privacy initial={saved.privacy.store_conversations} />
      </Section>

      <Section title={t("settings.look")}>
        <div className="max-w-xs">
          <Preferences />
        </div>
      </Section>

      <Section title={t("settings.measuring")}>
        <div className="grid gap-4 sm:grid-cols-2">
          <NumberListField
            label={t("settings.kValues")}
            hint={t("settings.kHint")}
            value={draft.evaluation.k_values}
            onChange={(k_values) => set("evaluation", { k_values })}
          />
          <NumberField
            label={t("settings.passes")}
            hint={t("settings.passesHint")}
            value={draft.evaluation.benchmark_repeats}
            min={1}
            max={50}
            onChange={(benchmark_repeats) => set("evaluation", { benchmark_repeats })}
          />
          <NumberField
            label={t("settings.answersPer")}
            hint={t("settings.answersPerHint")}
            value={draft.evaluation.max_generated_answers}
            min={0}
            max={500}
            onChange={(max_generated_answers) => set("evaluation", { max_generated_answers })}
          />
          <TextField
            label={t("settings.judge")}
            hint={t("settings.judgeHint")}
            dir="ltr"
            value={draft.evaluation.judge_model}
            onChange={(judge_model) => set("evaluation", { judge_model })}
          />
          <CheckField
            label={t("settings.faithfulness")}
            checked={draft.evaluation.faithfulness_enabled}
            onChange={(faithfulness_enabled) => set("evaluation", { faithfulness_enabled })}
          />
        </div>
      </Section>

      <div className="sticky bottom-3 space-y-2">
        <ErrorNotice error={save.error} />
        {notice && !dirty && <Notice tone="good">{t(notice)}</Notice>}
        {dirty && (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border-[1.5px] border-ink bg-field p-3 shadow-lg">
            <span className="text-sm">{t(valid ? "settings.unsaved" : "settings.invalid")}</span>
            <div className="flex gap-2">
              <Button
                onClick={() => {
                  setDraft(saved);
                  setApiKey(null);
                  setRound(round + 1);
                }}
              >
                {t("settings.discard")}
              </Button>
              <Button type="submit" variant="primary" pending={save.pending} disabled={!valid}>
                {t("settings.save")}
              </Button>
            </div>
          </div>
        )}
      </div>
    </form>
  );
}

export function Settings() {
  const t = useT();
  const settings = useResource(api.settings);
  return (
    <div className="max-w-3xl px-4 py-7 sm:px-10">
      <h1 className="mb-6 font-read text-title font-semibold">{t("settings.title")}</h1>
      <ErrorNotice error={settings.error} />
      {settings.loading && <Loading />}
      {settings.data && <SettingsForm initial={settings.data} />}
    </div>
  );
}
