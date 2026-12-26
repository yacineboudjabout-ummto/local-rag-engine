"use client";

import { useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useT } from "@/components/providers/i18n";
import { api } from "@/lib/api";

export interface Upload {
  id: string;
  file: File;
  status: "waiting" | "sending" | "done" | "failed";
  message: string | null;
  /** The document it became. Its progress continues there. */
  documentId: string | null;
}

interface Uploads {
  items: Upload[];
  add: (files: File[]) => void;
  retry: (id: string) => void;
  remove: (id: string) => void;
  clear: () => void;
  /** Changes whenever a file has arrived, so lists can load again. */
  version: number;
}

const Context = createContext<Uploads | null>(null);
const NOTHING: Uploads = { items: [], add: () => {}, retry: () => {}, remove: () => {}, clear: () => {}, version: 0 };
export const useUploads = (): Uploads => useContext(Context) ?? NOTHING;

/** Files are sent one after the other. The queue belongs to the application and not to a page, so
 * it goes on while the user is somewhere else. */
export function UploadsProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<Upload[]>([]);
  const [version, setVersion] = useState(0);
  const running = useRef(false);

  const change = useCallback(
    (id: string, values: Partial<Upload>) =>
      setItems((all) => all.map((item) => (item.id === id ? { ...item, ...values } : item))),
    [],
  );
  const next = items.find((item) => item.status === "waiting");
  useEffect(() => {
    if (!next || running.current) return;
    running.current = true;
    const send = async () => {
      change(next.id, { status: "sending", message: null });
      try {
        const { accepted, rejected } = await api.upload([next.file]);
        change(next.id, {
          status: accepted[0] ? "done" : "failed",
          documentId: accepted[0]?.id ?? null,
          message: rejected[0]?.message ?? null,
        });
      } catch (error) {
        change(next.id, { status: "failed", message: (error as Error).message });
      }
      running.current = false;
      setVersion((value) => value + 1);
    };
    void send();
  }, [next, change, version]);

  const value = useMemo<Uploads>(
    () => ({
      items,
      version,
      add: (files) =>
        setItems((all) => [
          ...all.filter((item) => item.status !== "done"),
          ...files.map((file): Upload => ({
            id: crypto.randomUUID(),
            file,
            status: "waiting",
            message: null,
            documentId: null,
          })),
        ]),
      retry: (id) => change(id, { status: "waiting", message: null }),
      remove: (id) => setItems((all) => all.filter((item) => item.id !== id)),
      clear: () => setItems((all) => all.filter((item) => item.status === "waiting" || item.status === "sending")),
    }),
    [items, version, change],
  );
  return <Context value={value}>{children}</Context>;
}

/** The whole window takes files, on every page. A browser would otherwise open a dropped file and
 * replace the application with it. */
export function DropTarget() {
  const t = useT();
  const router = useRouter();
  const { add } = useUploads();
  const [over, setOver] = useState(false);
  useEffect(() => {
    const isFile = (event: DragEvent) => event.dataTransfer?.types.includes("Files");
    const onDragOver = (event: DragEvent) => {
      if (!isFile(event)) return;
      event.preventDefault();
      setOver(true);
    };
    const onDragLeave = (event: DragEvent) => {
      if (event.relatedTarget === null) setOver(false);
    };
    const onDrop = (event: DragEvent) => {
      if (!isFile(event)) return;
      event.preventDefault();
      setOver(false);
      const files = [...(event.dataTransfer?.files ?? [])];
      if (files.length === 0) return;
      add(files);
      router.push("/library");
    };
    window.addEventListener("dragover", onDragOver);
    window.addEventListener("dragleave", onDragLeave);
    window.addEventListener("drop", onDrop);
    return () => {
      window.removeEventListener("dragover", onDragOver);
      window.removeEventListener("dragleave", onDragLeave);
      window.removeEventListener("drop", onDrop);
    };
  }, [add, router]);
  if (!over) return null;
  return (
    <div className="pointer-events-none fixed inset-0 z-40 grid place-items-center bg-desk/85 p-6">
      <p className="rounded-md border-2 border-dashed border-ink px-10 py-14 text-center font-read text-title font-semibold">
        {t("library.drop")}
      </p>
    </div>
  );
}
