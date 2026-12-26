"use client";

import { useT } from "@/components/providers/i18n";
import { useState } from "react";
import { controlLook } from "@/components/ui/fields";
import { formatMs, formatScore } from "@/lib/format";
import type { Category } from "@/lib/strategies";
import type { EvaluatedQuestion } from "@/types";

const PAGE = 15;

function firstRelevantRank(question: EvaluatedQuestion): number | null {
  const index = question.retrieved_chunks.findIndex((id) => question.relevant_chunks.includes(id));
  return index < 0 ? null : index + 1;
}

function AnswerDetails({ question }: { question: EvaluatedQuestion }) {
  const t = useT();
  return (
    <div className="mt-2 space-y-2 rounded-md bg-desk p-3 text-sm">
      {question.answer && <p className="whitespace-pre-wrap">{question.answer}</p>}
      {question.answer_error && <p className="text-bad">{question.answer_error}</p>}
      {question.expected_answer && (
        <p className="text-ink-2">{t("eval.expected", { text: question.expected_answer })}</p>
      )}
      {question.statements?.map((item, index) => (
        <p key={index} className="flex gap-3 text-xs">
          <span className={`w-24 shrink-0 ${item.supported ? "text-good" : "text-bad"}`}>
            {t(item.supported ? "eval.supported" : "eval.unsupported")}
          </span>
          {item.statement}
        </p>
      ))}
      {question.judge_problem && <p className="text-xs text-ink-2">{question.judge_problem}</p>}
    </div>
  );
}

/** Individual questions, worst first by default, because failures are what one can learn from. */
export function QuestionTable({ questions }: { questions: EvaluatedQuestion[] }) {
  const t = useT();
  const [filter, setFilter] = useState("all");
  const [showAll, setShowAll] = useState(false);
  const categories = [...new Set(questions.map((question) => question.category))];
  const rows = questions
    .filter((question) => filter === "all" || question.category === filter)
    .toSorted((a, b) => (a.metrics.mrr ?? 0) - (b.metrics.mrr ?? 0));
  const visible = showAll ? rows : rows.slice(0, PAGE);
  return (
    <>
      <select
        aria-label={t("eval.kind")}
        className={`${controlLook} mb-3 h-9 text-sm`}
        value={filter}
        onChange={(event) => setFilter(event.target.value)}
      >
        <option value="all">{t("eval.allKinds")}</option>
        {categories.map((category) => (
          <option key={category} value={category}>
            {t(`category.${category as Category}`)}
          </option>
        ))}
      </select>
      <div className="relative overflow-x-auto">
        <table className="w-full min-w-[40rem] text-sm">
          <thead className="text-ink-2">
            <tr className="border-b border-line">
              <th className="py-2 text-start font-medium">{t("ask.question")}</th>
              <th className="px-3 py-2 text-end font-medium">{t("eval.firstHit")}</th>
              <th className="px-3 py-2 text-end font-medium">{t("eval.contextRecall")}</th>
              <th className="px-3 py-2 text-end font-medium">{t("eval.faithfulness")}</th>
              <th className="py-2 ps-3 text-end font-medium">{t("eval.retrieval")}</th>
            </tr>
          </thead>
          <tbody>
            {visible.map((question) => {
              const rank = firstRelevantRank(question);
              const answered = question.answer ?? question.answer_error;
              return (
                <tr key={question.id} className="border-b border-line align-top last:border-0">
                  <td className="py-2.5 pe-3">
                    {answered ? (
                      <details>
                        <summary>{question.question}</summary>
                        <AnswerDetails question={question} />
                      </details>
                    ) : (
                      question.question
                    )}
                    <span className="block text-xs text-ink-2">{t(`category.${question.category as Category}`)}</span>
                  </td>
                  <td className="px-3 py-2.5 text-end">
                    {rank ?? <span className="text-bad">{t("runs.missed")}</span>}
                  </td>
                  <td className="px-3 py-2.5 text-end">{formatScore(question.metrics.context_recall ?? 0, 2)}</td>
                  <td className="px-3 py-2.5 text-end">
                    {typeof question.faithfulness === "number" ? (
                      formatScore(question.faithfulness, 2)
                    ) : (
                      <span className="text-ink-2">{t("eval.notJudged")}</span>
                    )}
                  </td>
                  <td className="py-2.5 ps-3 text-end whitespace-nowrap">{formatMs(question.retrieval_ms)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {rows.length > PAGE && (
        <button
          type="button"
          className="mt-3 text-sm font-medium underline underline-offset-4"
          onClick={() => setShowAll(!showAll)}
        >
          {showAll ? t("eval.fewer") : t("eval.more", { count: rows.length })}
        </button>
      )}
    </>
  );
}
