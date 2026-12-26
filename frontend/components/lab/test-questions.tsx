"use client";

import { Trash2 } from "lucide-react";
import Link from "next/link";
import { useCallback, useState } from "react";
import { useT } from "@/components/providers/i18n";
import { DEFAULT_DATASET } from "@/components/runs/dataset-select";
import { Button } from "@/components/ui/button";
import { ErrorNotice, Loading, Notice } from "@/components/ui/feedback";
import { controlLook } from "@/components/ui/fields";
import { useAction } from "@/hooks/use-action";
import { useResource, type Resource } from "@/hooks/use-resource";
import { api } from "@/lib/api";
import type { MessageKey } from "@/lib/i18n";
import type { DatasetDetail, DatasetInfo, QuestionInput } from "@/types";

const NEW = "";
const KEY = /^[a-z0-9][a-z0-9_-]{0,39}$/;
const KINDS = ["semantic", "keyword", "mixed"] as const;
const MIN_QUOTE = 15;
const FEW = 30;

/** Questions with known answers, made by marking passages in the own library. */
export function TestQuestions() {
  const datasets = useResource(api.datasets);
  const usable = datasets.data?.filter((dataset) => !dataset.problem) ?? [];
  const own = usable.find((dataset) => dataset.editable)?.key ?? NEW;
  return datasets.loading ? <Loading /> : <Questions datasets={datasets} usable={usable} initial={own} />;
}

interface QuestionsProps {
  datasets: Resource<DatasetInfo[]>;
  usable: DatasetInfo[];
  initial: string;
}

function Questions({ datasets, usable, initial }: QuestionsProps) {
  const t = useT();
  const [key, setKey] = useState(initial);
  const [name, setName] = useState("");
  const [changed, setChanged] = useState<DatasetDetail | null>(null);
  const load = useCallback((signal: AbortSignal) => api.dataset(key, signal), [key]);
  const detail = useResource(key !== NEW && changed?.key !== key ? load : null);
  const dataset = key === NEW ? null : changed?.key === key ? changed : detail.data;
  const target = key === NEW ? name.trim() : key;
  const writable = key === NEW ? KEY.test(target) : Boolean(dataset?.editable);

  return (
    <div className="space-y-7">
      <p className="max-w-2xl text-ink-2">{t("questions.intro")}</p>
      <ErrorNotice error={datasets.error ?? detail.error} />
      <div className="flex flex-wrap items-start gap-5">
        <label className="text-sm font-medium">
          {t("questions.set")}
          <select
            value={key}
            onChange={(event) => setKey(event.target.value)}
            className={`${controlLook} mt-1 block h-9 w-64 font-normal`}
          >
            {usable.map((item) => (
              <option key={item.key} value={item.key}>
                {item.name}
              </option>
            ))}
            {changed && !usable.some((item) => item.key === changed.key) && (
              <option value={changed.key}>{changed.name}</option>
            )}
            <option value={NEW}>{t("questions.newSet")}</option>
          </select>
        </label>
        {key === NEW && (
          <label className="text-sm font-medium">
            {t("questions.name")}
            <input
              value={name}
              dir="ltr"
              maxLength={40}
              aria-invalid={name !== "" && !KEY.test(name.trim())}
              onChange={(event) => setName(event.target.value.toLowerCase().replaceAll(" ", "-"))}
              className={`${controlLook} mt-1 block h-9 w-64 font-normal`}
            />
            <span className="mt-1 block max-w-64 text-xs font-normal text-ink-2">{t("questions.nameHint")}</span>
          </label>
        )}
      </div>

      {key !== NEW && dataset && <QuestionList dataset={dataset} onChange={setChanged} />}
      {key === NEW || dataset?.editable ? (
        <QuestionForm
          ready={writable}
          datasetKey={target}
          onSaved={(next) => {
            setChanged(next);
            setKey(next.key);
            datasets.reload();
          }}
        />
      ) : (
        dataset && <p className="text-sm text-ink-2">{t("questions.readOnly")}</p>
      )}
    </div>
  );
}

function QuestionList({ dataset, onChange }: { dataset: DatasetDetail; onChange: (dataset: DatasetDetail) => void }) {
  const t = useT();
  const remove = useAction(api.removeQuestion);
  const { questions } = dataset;
  return (
    <section>
      <ErrorNotice error={remove.error} />
      {questions.length === 0 && <p className="text-sm text-ink-2">{t("questions.none")}</p>}
      <ol className="max-w-4xl">
        {questions.map((question) => (
          <li key={question.id} className="grid grid-cols-[1fr_auto] items-start gap-x-4 border-b border-line py-2.5">
            <div className="min-w-0">
              <p dir="auto" className="font-read text-[1.02rem]">
                {question.question}
              </p>
              {question.evidence.map((evidence) => (
                <p key={evidence.quote} dir="auto" className="mt-0.5 text-sm text-ink-2">
                  “{evidence.quote}” {evidence.document}
                </p>
              ))}
            </div>
            <div className="flex items-center gap-2 text-sm text-ink-2">
              {t(`category.${question.category}`)}
              {dataset.editable && (
                <Button
                  variant="quiet"
                  className="px-2"
                  icon={<Trash2 />}
                  aria-label={t("questions.remove", { question: question.question })}
                  onClick={async () => {
                    const next = await remove.run(dataset.key, question.id);
                    if (next) onChange(next);
                  }}
                />
              )}
            </div>
          </li>
        ))}
      </ol>
      {questions.length > 0 && dataset.key !== DEFAULT_DATASET && (
        <p className="mt-3 text-sm">
          {t("questions.run")}{" "}
          <Link href="/lab/evaluation" className="font-medium underline underline-offset-4">
            {t("lab.evaluation")}
          </Link>
          ,{" "}
          <Link href="/lab/benchmarks" className="font-medium underline underline-offset-4">
            {t("lab.benchmarks")}
          </Link>
          .{questions.length < FEW && <span className="text-ink-2"> {t("questions.few")}</span>}
        </p>
      )}
    </section>
  );
}

interface FormProps {
  datasetKey: string;
  ready: boolean;
  onSaved: (dataset: DatasetDetail) => void;
}

function QuestionForm({ datasetKey, ready, onSaved }: FormProps) {
  const t = useT();
  const documents = useResource(api.documents);
  const [documentId, setDocumentId] = useState("");
  const [mark, setMark] = useState<{ quote: string; page: number | null } | null>(null);
  const [question, setQuestion] = useState("");
  const [kind, setKind] = useState<QuestionInput["category"]>("semantic");
  const [saved, setSaved] = useState(false);
  const save = useAction(api.addQuestion);
  const load = useCallback((signal: AbortSignal) => api.chunks(documentId, 0, 200, signal), [documentId]);
  const chunks = useResource(documentId ? load : null);

  const take = (quote: string, page: number | null) => {
    setSaved(false);
    setMark({ quote: quote.replace(/\s+/g, " ").trim(), page });
  };
  const long = (mark?.quote.length ?? 0) >= MIN_QUOTE;
  const submit = async () => {
    if (!mark || !long || !question.trim() || !ready) return;
    const next = await save.run(datasetKey, {
      question,
      category: kind,
      evidence: [{ document_id: documentId, quote: mark.quote.slice(0, 2000), page: mark.page }],
    });
    if (!next) return;
    onSaved(next);
    setQuestion("");
    setMark(null);
    setSaved(true);
  };
  const heading = (key: MessageKey) => <h3 className="font-bold">{t(key)}</h3>;

  return (
    <form
      className="max-w-4xl space-y-6 border-t border-line pt-5"
      onSubmit={(event) => {
        event.preventDefault();
        void submit();
      }}
    >
      <h2 className="text-lg font-bold">{t("questions.add")}</h2>
      <div className="space-y-1.5">
        {heading("questions.step1")}
        <select
          aria-label={t("why.document")}
          value={documentId}
          onChange={(event) => {
            setDocumentId(event.target.value);
            setMark(null);
          }}
          className={`${controlLook} h-9 w-full max-w-md text-sm`}
        >
          <option value="">{t("why.document")}…</option>
          {documents.data?.map((document) => (
            <option key={document.id} value={document.id}>
              {document.filename}
            </option>
          ))}
        </select>
      </div>
      {documentId && (
        <div className="space-y-1.5">
          {heading("questions.step2")}
          <p className="text-sm text-ink-2">{t("questions.step2Hint")}</p>
          <ErrorNotice error={chunks.error} />
          <div className="lit-page max-h-[26rem] overflow-y-auto px-6 py-4">
            {chunks.data?.items.map((chunk) => (
              <section key={chunk.id} className="group/chunk border-b border-page-line py-3 last:border-0">
                <header className="flex items-baseline justify-between gap-3 font-sans text-xs text-page-ink-2">
                  <span dir="auto">{chunk.section?.split(" > ").at(-1)}</span>
                  <button
                    type="button"
                    className="shrink-0 underline underline-offset-4 opacity-0 group-hover/chunk:opacity-100 focus-visible:opacity-100 max-lg:opacity-100"
                    onClick={() => take(chunk.text, chunk.page_number)}
                  >
                    {t("questions.take")}
                  </button>
                </header>
                <p
                  dir="auto"
                  className="mt-1 font-read leading-relaxed whitespace-pre-wrap selection:bg-page-ink selection:text-page"
                  onMouseUp={() => {
                    const text = window.getSelection()?.toString() ?? "";
                    if (text.trim()) take(text, chunk.page_number);
                  }}
                >
                  {chunk.text}
                </p>
              </section>
            ))}
          </div>
          {mark && (
            <p className="text-sm">
              <span className="font-bold">{t("questions.marked")}:</span> <span dir="auto">“{mark.quote}”</span>
              {!long && <span className="block text-bad">{t("questions.short")}</span>}
            </p>
          )}
        </div>
      )}
      {mark && long && (
        <div className="space-y-1.5">
          {heading("questions.step3")}
          <p className="text-sm text-ink-2">{t("questions.step3Hint")}</p>
          <input
            aria-label={t("ask.question")}
            value={question}
            maxLength={2000}
            dir="auto"
            onChange={(event) => setQuestion(event.target.value)}
            className={`${controlLook} h-11 w-full font-read text-[1.02rem]`}
          />
          <div className="flex flex-wrap items-end gap-4 pt-2">
            <label className="text-sm font-medium">
              {t("questions.category")}
              <select
                value={kind}
                onChange={(event) => setKind(event.target.value as typeof kind)}
                className={`${controlLook} mt-1 block h-9 font-normal`}
              >
                {KINDS.map((name) => (
                  <option key={name} value={name}>
                    {t(`category.${name}`)}
                  </option>
                ))}
              </select>
            </label>
            <Button
              type="submit"
              variant="primary"
              pending={save.pending}
              disabled={!ready || question.trim().length < 3}
            >
              {t("questions.save")}
            </Button>
          </div>
        </div>
      )}
      <ErrorNotice error={save.error} />
      {saved && <Notice tone="good">{t("questions.saved")}</Notice>}
    </form>
  );
}
