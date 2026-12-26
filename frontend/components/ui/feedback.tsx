import { CircleCheck, CircleX, TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";
import { useT } from "@/components/providers/i18n";

const TONES = {
  good: { icon: CircleCheck, color: "text-good" },
  warn: { icon: TriangleAlert, color: "text-warn" },
  bad: { icon: CircleX, color: "text-bad" },
};

interface NoticeProps {
  tone: keyof typeof TONES;
  children: ReactNode;
  action?: ReactNode;
}

export function Notice({ tone, children, action }: NoticeProps) {
  const { icon: Icon, color } = TONES[tone];
  return (
    <div
      role={tone === "bad" ? "alert" : "status"}
      className="flex flex-wrap items-center gap-x-3 gap-y-2 rounded-md border border-line-strong bg-field px-3 py-2.5 text-sm"
    >
      <Icon className={`size-4 shrink-0 ${color}`} aria-hidden />
      <div className="min-w-0 flex-1 basis-60 break-words">{children}</div>
      {action}
    </div>
  );
}

export function ErrorNotice({ error }: { error: Error | null }) {
  return error ? <Notice tone="bad">{error.message}</Notice> : null;
}

export function Empty({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="rounded-lg border border-dashed border-line-strong px-6 py-12 text-center">
      <p className="text-lg font-semibold">{title}</p>
      {children && <div className="mx-auto mt-1.5 max-w-md text-sm text-ink-2">{children}</div>}
      {action && <div className="mt-5 flex justify-center">{action}</div>}
    </div>
  );
}

export function Progress({ value, label }: { value: number; label: string }) {
  const percent = Math.round(value * 100);
  return (
    <div
      role="progressbar"
      aria-label={label}
      aria-valuenow={percent}
      aria-valuemin={0}
      aria-valuemax={100}
      className="h-1.5 w-full overflow-hidden rounded-full bg-raised"
    >
      <div className="h-full rounded-full bg-ink transition-[width] duration-300" style={{ width: `${percent}%` }} />
    </div>
  );
}

export function Loading() {
  const t = useT();
  return (
    <p role="status" className="py-10 text-center text-sm text-ink-2">
      {t("common.loading")}
    </p>
  );
}
