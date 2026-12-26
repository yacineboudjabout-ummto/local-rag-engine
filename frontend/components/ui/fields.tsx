"use client";

import { useId, useState, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes } from "react";
import { useT } from "@/components/providers/i18n";

/** Without a width or height, for controls that size themselves. */
export const controlLook =
  "rounded-md border border-line-strong bg-desk px-2.5 text-ink placeholder:text-ink-2 disabled:opacity-50";
const controlClass = `${controlLook} h-9 w-full text-sm`;

interface FieldProps {
  label: string;
  hint?: ReactNode;
  children: (props: { id: string; "aria-describedby"?: string }) => ReactNode;
}

export function Field({ label, hint, children }: FieldProps) {
  const id = useId();
  const hintId = hint ? `${id}-hint` : undefined;
  return (
    <div className="min-w-0">
      <label htmlFor={id} className="mb-1 block text-sm font-medium">
        {label}
      </label>
      {children({ id, "aria-describedby": hintId })}
      {hint && (
        <p id={hintId} className="mt-1 text-xs text-ink-2">
          {hint}
        </p>
      )}
    </div>
  );
}

interface TextFieldProps extends Omit<InputHTMLAttributes<HTMLInputElement>, "onChange"> {
  label: string;
  hint?: ReactNode;
  onChange: (value: string) => void;
}

export function TextField({ label, hint, onChange, ...rest }: TextFieldProps) {
  return (
    <Field label={label} hint={hint}>
      {(ids) => (
        <input {...ids} className={controlClass} onChange={(event) => onChange(event.target.value)} {...rest} />
      )}
    </Field>
  );
}

interface NumberFieldProps {
  label: string;
  hint?: ReactNode;
  value: number;
  onChange: (value: number) => void;
  min: number;
  max: number;
  step?: number;
}

export function NumberField({ label, hint, value, onChange, min, max, step = 1 }: NumberFieldProps) {
  const t = useT();
  const valid = Number.isFinite(value) && value >= min && value <= max;
  return (
    <Field label={label} hint={valid ? hint : <span className="text-bad">{t("settings.range", { min, max })}</span>}>
      {(ids) => (
        <input
          {...ids}
          type="number"
          className={`${controlClass} ${valid ? "" : "border-bad"}`}
          aria-invalid={!valid}
          value={Number.isFinite(value) ? value : ""}
          min={min}
          max={max}
          step={step}
          onChange={(event) => onChange(event.target.valueAsNumber)}
        />
      )}
    </Field>
  );
}

interface OptionalNumberFieldProps extends Omit<NumberFieldProps, "value" | "onChange"> {
  value: number | null;
  onChange: (value: number | null) => void;
  /** What an empty field means. */
  empty: string;
}

export function OptionalNumberField({ value, onChange, empty, label, hint, min, max, step }: OptionalNumberFieldProps) {
  return (
    <Field label={label} hint={hint}>
      {(ids) => (
        <input
          {...ids}
          type="number"
          className={controlClass}
          placeholder={empty}
          value={value ?? ""}
          min={min}
          max={max}
          step={step}
          onChange={(event) => {
            const number = event.target.valueAsNumber;
            onChange(Number.isFinite(number) ? number : null);
          }}
        />
      )}
    </Field>
  );
}

const parseNumbers = (text: string) =>
  text
    .split(/[,;\s]+/)
    .map((part) => Number.parseInt(part, 10))
    .filter(Number.isFinite);

interface NumberListFieldProps {
  label: string;
  hint?: ReactNode;
  value: number[];
  onChange: (value: number[]) => void;
}

/** Keeps what was typed, such as a trailing comma, for as long as it means the current value. */
export function NumberListField({ value, onChange, ...rest }: NumberListFieldProps) {
  const [text, setText] = useState(value.join(", "));
  const current = parseNumbers(text).join() === value.join();
  return (
    <TextField
      {...rest}
      value={current ? text : value.join(", ")}
      onChange={(next) => {
        setText(next);
        onChange(parseNumbers(next));
      }}
    />
  );
}

interface SelectFieldProps extends Omit<SelectHTMLAttributes<HTMLSelectElement>, "onChange"> {
  label: string;
  hint?: ReactNode;
  options: { value: string; label: string; disabled?: boolean }[];
  onChange: (value: string) => void;
}

export function SelectField({ label, hint, options, onChange, ...rest }: SelectFieldProps) {
  return (
    <Field label={label} hint={hint}>
      {(ids) => (
        <select {...ids} className={controlClass} onChange={(event) => onChange(event.target.value)} {...rest}>
          {options.map((option) => (
            <option key={option.value} value={option.value} disabled={option.disabled}>
              {option.label}
            </option>
          ))}
        </select>
      )}
    </Field>
  );
}

interface CheckFieldProps {
  label: string;
  hint?: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}

export function CheckField({ label, hint, checked, onChange }: CheckFieldProps) {
  return (
    <label className="flex cursor-pointer gap-2.5">
      <input
        type="checkbox"
        className="mt-1 size-4 shrink-0 accent-ink"
        checked={checked}
        onChange={(event) => onChange(event.target.checked)}
      />
      <span>
        <span className="block text-sm font-medium">{label}</span>
        {hint && <span className="block text-xs text-ink-2">{hint}</span>}
      </span>
    </label>
  );
}
