"use client";

import { Check } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";
import { useT } from "@/components/providers/i18n";
import { ADDRESSES } from "@/components/settings/language-model";
import { Button } from "@/components/ui/button";
import { ErrorNotice } from "@/components/ui/feedback";
import { useAction } from "@/hooks/use-action";
import { useResource } from "@/hooks/use-resource";
import { api } from "@/lib/api";
import type { Settings } from "@/types";

const OFFERED = 4;

function Step({
  number,
  title,
  done,
  children,
}: {
  number: number;
  title: string;
  done: boolean;
  children: ReactNode;
}) {
  return (
    <li className="grid grid-cols-[2rem_1fr] gap-x-3">
      <span
        aria-hidden
        className={`mt-0.5 grid size-7 place-items-center rounded-full border-[1.5px] border-ink text-sm font-bold ${done ? "bg-ink text-desk" : ""}`}
      >
        {done ? <Check className="size-4" /> : number}
      </span>
      <div className="pt-1">
        <h3 className="font-bold">{title}</h3>
        <div className="mt-0.5 text-ink-2">{children}</div>
      </div>
    </li>
  );
}

interface Props {
  settings: Settings;
  /** The settings or the documents have changed. */
  onChange: () => void;
}

/** What is needed before the first question, with what this computer already has. */
export function FirstRun({ settings, onChange }: Props) {
  const t = useT();
  const models = useResource(api.searchModels);
  const { provider, model } = settings.llm;
  const chosen = provider !== "none" && model !== "";
  const found = useResource(chosen ? null : detect);
  const examples = useAction(api.addExamples);
  const save = useAction(api.saveSettings);
  const cached = models.data?.every((item) => item.cached) ?? false;
  const offered = found.data?.models ?? [];
  return (
    <section aria-labelledby="first" className="max-w-2xl">
      <h2 id="first" className="text-lg font-bold">
        {t("first.title")}
      </h2>
      <ol className="mt-4 space-y-5">
        <Step number={1} title={t("first.models")} done={cached}>
          {models.data && t(cached ? "first.modelsReady" : "first.modelsMissing")}
        </Step>
        <Step number={2} title={t("first.llm")} done={chosen}>
          {chosen ? (
            t("first.llmSet", { model })
          ) : offered.length > 0 ? (
            <>
              <p>{t("first.llmFound")}</p>
              <div className="mt-2 flex flex-wrap gap-2">
                {offered.slice(0, OFFERED).map((name) => (
                  <Button
                    key={name}
                    className="text-ink"
                    disabled={save.pending}
                    aria-label={t("first.use", { model: name })}
                    onClick={async () => {
                      const llm = {
                        ...settings.llm,
                        provider: "ollama" as const,
                        model: name,
                        base_url: ADDRESSES.ollama,
                      };
                      if (await save.run({ llm })) onChange();
                    }}
                  >
                    {name}
                  </Button>
                ))}
              </div>
              <ErrorNotice error={save.error} />
            </>
          ) : (
            found.data && t("first.llmNone")
          )}
          {!chosen && (
            <Link href="/settings" className="mt-1 block w-fit text-sm text-ink underline underline-offset-4">
              {t("first.llmSetup")}
            </Link>
          )}
        </Step>
        <Step number={3} title={t("first.documents")} done={false}>
          <p>{t("ask.emptyText")}</p>
          <div className="mt-3 flex flex-wrap gap-2">
            <Link
              href="/library"
              className="inline-flex h-9 items-center rounded-md bg-ink px-4 text-sm font-bold text-desk hover:bg-ink/85"
            >
              {t("ask.addDocuments")}
            </Link>
            <Button
              className="text-ink"
              pending={examples.pending}
              onClick={async () => {
                await examples.run();
                onChange();
              }}
            >
              {t("ask.addExamples")}
            </Button>
          </div>
          <div className="mt-2">
            <ErrorNotice error={examples.error} />
          </div>
        </Step>
      </ol>
    </section>
  );
}

const detect = () => api.tryLlm("ollama", ADDRESSES.ollama);
