"use client";

import { useCallback, useState, type ReactNode } from "react";
import { useT } from "@/components/providers/i18n";
import { CheckField, NumberField, OptionalNumberField, SelectField, TextField } from "@/components/ui/fields";
import { useResource } from "@/hooks/use-resource";
import { api } from "@/lib/api";
import type { Settings } from "@/types";

type Llm = Settings["llm"];
export const ADDRESSES = { none: "", ollama: "http://127.0.0.1:11434", openai: "http://127.0.0.1:8080/v1" };

interface Props {
  llm: Llm;
  hasKey: boolean;
  /** Null: unchanged. An empty text removes the saved key. */
  apiKey: string | null;
  onChange: (values: Partial<Llm>) => void;
  onKey: (key: string | null) => void;
  advanced: (children: ReactNode) => ReactNode;
}

const isUrl = (value: string) => /^https?:\/\/[^\s/]+/.test(value);

/** Chosen from what the server really offers. Typing a name stays possible where it lists none. */
function ModelChoice({ llm, onChange }: Pick<Props, "llm" | "onChange">) {
  const t = useT();
  const { provider, base_url: address } = llm;
  const load = useCallback(
    () => (provider === "none" ? Promise.reject(new Error()) : api.tryLlm(provider, address)),
    [provider, address],
  );
  const { data, loading, error, reload } = useResource(isUrl(address) ? load : null);
  const models = data?.models ?? [];
  const again = (
    <button type="button" className="font-medium text-ink underline underline-offset-4" onClick={reload}>
      {t("settings.again")}
    </button>
  );
  if (models.length > 0) {
    const known = models.includes(llm.model) || models.includes(`${llm.model}:latest`);
    return (
      <SelectField
        label={t("settings.model")}
        value={models.includes(`${llm.model}:latest`) ? `${llm.model}:latest` : llm.model}
        hint={t("settings.found", { count: models.length })}
        options={[
          ...(known ? [] : [{ value: llm.model, label: llm.model || t("settings.choose") }]),
          ...models.map((name) => ({ value: name, label: name })),
        ]}
        onChange={(model) => onChange({ model })}
      />
    );
  }
  const help = provider === "ollama" && data && (
    <span className="block space-y-1">
      <span className="block">{t(data.reachable ? "settings.noModels" : "settings.noOllama")}</span>
      <code dir="ltr" className="block w-fit rounded bg-raised px-2 py-1 font-mono text-ink">
        {data.reachable ? "ollama pull llama3.2:3b" : "ollama serve"}
      </code>
      {again}
    </span>
  );
  return (
    <TextField
      label={t("settings.model")}
      value={llm.model}
      dir="ltr"
      hint={
        loading
          ? t("settings.looking")
          : (help ??
            (data && !data.reachable ? (
              <>
                {data.message} {again}
              </>
            ) : (
              error?.message
            )))
      }
      onChange={(model) => onChange({ model })}
    />
  );
}

export function LanguageModel({ llm, hasKey, apiKey, onChange, onKey, advanced }: Props) {
  const t = useT();
  const [typed, setTyped] = useState(llm.base_url);
  const choices = [
    { value: "none", label: t("settings.none"), text: t("settings.noneText") },
    { value: "ollama", label: "Ollama", text: t("settings.ollamaText") },
    { value: "openai", label: t("settings.openai"), text: t("settings.openaiText") },
  ] as const;
  return (
    <div className="space-y-5">
      <fieldset>
        <legend className="mb-2 text-sm font-medium">{t("settings.provider")}</legend>
        <div className="space-y-1">
          {choices.map(({ value, label, text }) => (
            <label key={value} className="flex cursor-pointer gap-3 rounded-md py-1">
              <input
                type="radio"
                name="provider"
                className="mt-1 size-4 shrink-0 accent-ink"
                checked={llm.provider === value}
                onChange={() => {
                  const untouched = Object.values(ADDRESSES).includes(llm.base_url);
                  const base_url = untouched && value !== "none" ? ADDRESSES[value] : llm.base_url;
                  setTyped(base_url);
                  onChange({
                    provider: value,
                    base_url,
                    ...(value !== llm.provider && value !== "none" ? { model: "" } : {}),
                  });
                }}
              />
              <span>
                <span className="block font-medium">{label}</span>
                <span className="block text-sm text-ink-2">{text}</span>
              </span>
            </label>
          ))}
        </div>
      </fieldset>
      {llm.provider !== "none" && (
        <>
          <div className="grid gap-4 sm:grid-cols-2">
            <TextField
              label={t("settings.address")}
              type="url"
              dir="ltr"
              value={typed}
              onChange={setTyped}
              // The server is asked for its models when the address is complete, not at every letter.
              onBlur={() => isUrl(typed) && onChange({ base_url: typed.trim() })}
            />
            <ModelChoice llm={llm} onChange={onChange} />
            {llm.provider === "openai" && (
              <TextField
                label={t("settings.key")}
                type="password"
                autoComplete="off"
                value={apiKey ?? ""}
                placeholder={t(hasKey ? "settings.keySaved" : "settings.keyNone")}
                hint={
                  hasKey ? (
                    <button type="button" className="underline underline-offset-4" onClick={() => onKey("")}>
                      {t(apiKey === "" ? "settings.keyRemoved" : "settings.keyRemove")}
                    </button>
                  ) : (
                    t("settings.keyHint")
                  )
                }
                onChange={(value) => onKey(value || null)}
              />
            )}
          </div>
          <CheckField
            label={t("settings.rewrite")}
            hint={t("settings.rewriteHint")}
            checked={llm.rewrite_follow_ups}
            onChange={(rewrite_follow_ups) => onChange({ rewrite_follow_ups })}
          />
          {advanced(
            <>
              <NumberField
                label={t("settings.temperature")}
                hint={t("settings.temperatureHint")}
                value={llm.temperature}
                min={0}
                max={2}
                step={0.1}
                onChange={(temperature) => onChange({ temperature })}
              />
              <NumberField
                label={t("settings.maxTokens")}
                value={llm.max_tokens}
                min={16}
                max={16384}
                onChange={(max_tokens) => onChange({ max_tokens })}
              />
              <NumberField
                label={t("settings.context")}
                hint={t("settings.contextHint")}
                value={llm.context_window}
                min={512}
                max={1000000}
                onChange={(context_window) => onChange({ context_window })}
              />
              <NumberField
                label={t("settings.timeout")}
                value={llm.timeout_seconds}
                min={5}
                max={3600}
                onChange={(timeout_seconds) => onChange({ timeout_seconds })}
              />
              <OptionalNumberField
                label={t("settings.relevance")}
                hint={t("settings.relevanceHint")}
                empty={t("settings.relevanceEmpty")}
                value={llm.min_relevance}
                min={-100}
                max={100}
                step={0.5}
                onChange={(min_relevance) => onChange({ min_relevance })}
              />
              <CheckField
                label={t("settings.stream")}
                checked={llm.stream}
                onChange={(stream) => onChange({ stream })}
              />
            </>,
          )}
        </>
      )}
    </div>
  );
}
