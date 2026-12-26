"use client";

import { useT } from "@/components/providers/i18n";
import { STRATEGIES, STRATEGY } from "@/lib/strategies";
import type { Strategy } from "@/types";

export function StrategyDot({ strategy }: { strategy: Strategy }) {
  return (
    <span
      aria-hidden
      className="inline-block size-2.5 shrink-0 rounded-full"
      style={{ background: STRATEGY[strategy].color }}
    />
  );
}

export function StrategyName({ strategy }: { strategy: Strategy }) {
  const t = useT();
  return (
    <span className="inline-flex items-center gap-2 whitespace-nowrap">
      <StrategyDot strategy={strategy} />
      {t(`strategy.${strategy}`)}
    </span>
  );
}

interface PickerProps<T extends string> {
  value: T;
  onChange: (value: T) => void;
  label: string;
  /** Extra choices after the four strategies, such as "compare". */
  extra?: { value: T; label: string }[];
}

export function StrategyPicker<T extends string = Strategy>({ value, onChange, label, extra = [] }: PickerProps<T>) {
  const t = useT();
  const options = [
    ...STRATEGIES.map((s) => ({ value: s as string as T, label: t(`strategy.${s}`), strategy: s as Strategy | null })),
    ...extra.map((option) => ({ ...option, strategy: null })),
  ];
  return (
    <div role="radiogroup" aria-label={label} className="flex flex-wrap gap-1 rounded-lg bg-desk p-1">
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          role="radio"
          aria-checked={option.value === value}
          onClick={() => onChange(option.value)}
          className={`flex h-8 items-center gap-2 rounded-md px-2.5 text-sm transition-colors ${
            option.value === value ? "bg-raised font-medium text-ink" : "text-ink-2 hover:text-ink"
          }`}
        >
          {option.strategy && <StrategyDot strategy={option.strategy} />}
          {option.label}
        </button>
      ))}
    </div>
  );
}
