"use client";

import { useI18n, useT } from "@/components/providers/i18n";
import { SelectField } from "@/components/ui/fields";
import { Notice, Progress } from "@/components/ui/feedback";
import { formatMoment } from "@/lib/i18n";

interface RunInfo {
  id: string;
  status: string;
  progress: number;
  message: string | null;
  error: string | null;
  created_at: string;
}

export const isActive = (run: RunInfo) => run.status === "running" || run.status === "queued";

interface PickerProps<T extends RunInfo> {
  runs: T[];
  selected: string | null;
  onSelect: (id: string) => void;
  describe: (run: T) => string;
}

export function RunPicker<T extends RunInfo>({ runs, selected, onSelect, describe }: PickerProps<T>) {
  const { t, locale } = useI18n();
  const completed = runs.filter((run) => run.status === "completed");
  if (completed.length === 0) return null;
  return (
    <div className="w-72 max-w-full">
      <SelectField
        label={t("runs.run")}
        value={selected ?? ""}
        onChange={onSelect}
        options={completed.map((run) => ({
          value: run.id,
          label: `${formatMoment(run.created_at, locale)}, ${describe(run)}`,
        }))}
      />
    </div>
  );
}

/** Progress of the active run, or why the newest one failed. */
export function RunStatus({ runs }: { runs: RunInfo[] }) {
  const t = useT();
  const newest = runs[0];
  if (!newest) return null;
  if (isActive(newest)) {
    return (
      <div role="status" className="rounded-lg bg-field p-5">
        <p className="mb-2 flex justify-between text-sm">
          <span className="font-medium">{newest.message ?? t("runs.starting")}</span>
          <span className="text-ink-2 tabular-nums">{Math.round(newest.progress * 100)}%</span>
        </p>
        <Progress value={newest.progress} label={t("runs.progress")} />
      </div>
    );
  }
  if (newest.status === "failed") {
    return <Notice tone="bad">{t("runs.didNotFinish", { reason: newest.error ?? "" })}</Notice>;
  }
  return null;
}
