"use client";

import { X } from "lucide-react";
import { useEffect, useRef, type ReactNode } from "react";
import { Button } from "./button";

interface Props {
  open: boolean;
  onClose: () => void;
  title: string;
  children: ReactNode;
  /** "side" slides over from the right for reading; "center" asks a short question. */
  placement?: "side" | "center";
}

/** Uses the native dialog element, which handles focus trapping, Escape and inert background. */
export function Dialog({ open, onClose, title, children, placement = "center" }: Props) {
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = ref.current;
    if (open && !dialog?.open) dialog?.showModal();
    if (!open && dialog?.open) dialog.close();
  }, [open]);

  const shape =
    placement === "side"
      ? "mr-0 ml-auto h-dvh max-h-none w-full max-w-2xl sm:rounded-l-xl"
      : "m-auto w-[calc(100%-2rem)] max-w-md rounded-xl";
  return (
    <dialog
      ref={ref}
      aria-label={title}
      onClose={onClose}
      onClick={(event) => event.target === ref.current && onClose()}
      className={`bg-surface p-0 text-ink backdrop:bg-black/60 ${shape}`}
    >
      {open && (
        <div className="flex h-full flex-col">
          <div className="flex items-start justify-between gap-4 px-6 pt-5 pb-3">
            <h2 className="min-w-0 text-lg font-semibold break-words">{title}</h2>
            <Button variant="quiet" className="-mr-2 px-2" aria-label="Close" onClick={onClose} icon={<X />} />
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto px-6 pb-6">{children}</div>
        </div>
      )}
    </dialog>
  );
}
