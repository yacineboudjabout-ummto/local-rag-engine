"use client";

import { SelectField } from "@/components/ui/fields";
import { Notice, Progress } from "@/components/ui/feedback";
import { formatDate } from "@/lib/format";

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
  const completed = runs.filter((run) => run.status === "completed");
  if (completed.length === 0) return null;
  return (
    <div className="w-72 max-w-full">
      <SelectField
        label="Run"
        value={selected ?? ""}
        onChange={onSelect}
        options={completed.map((run) => ({ value: run.id, label: `${formatDate(run.created_at)}, ${describe(run)}` }))}
      />
    </div>
  );
}

/** Progress of the active run, or why the newest one failed. */
export function RunStatus({ runs, noun }: { runs: RunInfo[]; noun: string }) {
  const newest = runs[0];
  if (!newest) return null;
  if (isActive(newest)) {
    return (
      <div role="status" className="rounded-lg bg-surface p-5">
        <p className="mb-2 flex justify-between text-sm">
          <span className="font-medium">{newest.message ?? "Starting"}</span>
          <span className="text-ink-2 tabular-nums">{Math.round(newest.progress * 100)}%</span>
        </p>
        <Progress value={newest.progress} label={`${noun} progress`} />
      </div>
    );
  }
  if (newest.status === "failed") {
    return (
      <Notice tone="bad">
        The last {noun} did not finish. {newest.error}
      </Notice>
    );
  }
  return null;
}
