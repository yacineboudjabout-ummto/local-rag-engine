"use client";

import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { Button } from "./button";

interface Props {
  label: ReactNode;
  /** Needed if the label is only a picture. */
  ariaLabel?: string;
  icon?: ReactNode;
  className?: string;
  /** Opens upwards, for controls at the bottom of the window. */
  up?: boolean;
  align?: "start" | "end";
  onOpen?: () => void;
  children: (close: () => void) => ReactNode;
}

/** A small panel that belongs to a button. It closes with Escape, by a click outside, and when the
 * focus leaves it. */
export function Menu({ label, ariaLabel, icon, className = "", up, align = "start", onOpen, children }: Props) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const id = useId();
  const close = () => {
    setOpen(false);
    document.getElementById(id)?.focus();
  };

  useEffect(() => {
    if (!open) return;
    const outside = (event: PointerEvent) => !root.current?.contains(event.target as Node) && setOpen(false);
    document.addEventListener("pointerdown", outside);
    return () => document.removeEventListener("pointerdown", outside);
  }, [open]);

  return (
    <div
      ref={root}
      className="relative"
      onKeyDown={(event) => {
        if (event.key !== "Escape" || !open) return;
        event.stopPropagation();
        close();
      }}
      onBlur={(event) => {
        if (event.relatedTarget && !root.current?.contains(event.relatedTarget)) setOpen(false);
      }}
    >
      <Button
        id={id}
        variant="quiet"
        aria-label={ariaLabel}
        aria-expanded={open}
        icon={icon}
        className={className}
        onClick={() => {
          if (!open) onOpen?.();
          setOpen(!open);
        }}
      >
        {label}
      </Button>
      {open && (
        <div
          className={`absolute z-30 max-h-80 w-max max-w-72 min-w-44 overflow-y-auto rounded-md border border-line-strong bg-field p-1.5 text-sm shadow-lg ${
            up ? "bottom-full mb-1" : "top-full mt-1"
          } ${align === "end" ? "end-0" : "start-0"}`}
        >
          {children(close)}
        </div>
      )}
    </div>
  );
}

export function MenuItem({
  children,
  onClick,
  danger,
}: {
  children: ReactNode;
  onClick: () => void;
  danger?: boolean;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`flex w-full items-center gap-2 rounded px-2 py-1.5 text-start hover:bg-raised ${danger ? "text-bad" : ""}`}
    >
      {children}
    </button>
  );
}
