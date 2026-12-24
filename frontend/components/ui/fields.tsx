"use client";

import { useId, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes } from "react";

/** Without a width or height, for controls that size themselves. */
export const controlLook =
  "rounded-md border border-line-strong bg-plane px-2.5 text-ink placeholder:text-ink-2 disabled:opacity-50";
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
  const valid = Number.isFinite(value) && value >= min && value <= max;
  return (
    <Field
      label={label}
      hint={
        valid ? (
          hint
        ) : (
          <span className="text-bad">
            Enter a number from {min} to {max}.
          </span>
        )
      }
    >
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

interface SelectFieldProps extends Omit<SelectHTMLAttributes<HTMLSelectElement>, "onChange"> {
  label: string;
  hint?: ReactNode;
  options: { value: string; label: string }[];
  onChange: (value: string) => void;
}

export function SelectField({ label, hint, options, onChange, ...rest }: SelectFieldProps) {
  return (
    <Field label={label} hint={hint}>
      {(ids) => (
        <select {...ids} className={controlClass} onChange={(event) => onChange(event.target.value)} {...rest}>
          {options.map((option) => (
            <option key={option.value} value={option.value}>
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
