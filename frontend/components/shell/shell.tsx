"use client";

import { PanelLeft } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState, type ReactNode } from "react";
import { ConversationList } from "@/components/ask/conversations";
import { DropTarget } from "@/components/library/uploads";
import { useT } from "@/components/providers/i18n";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Progress } from "@/components/ui/feedback";
import { useResource } from "@/hooks/use-resource";
import { api } from "@/lib/api";
import type { MessageKey } from "@/lib/i18n";
import { CommandPalette } from "./palette";
import { Preferences } from "./preferences";

const LINKS: { href: string; label: MessageKey }[] = [
  { href: "/", label: "nav.ask" },
  { href: "/library", label: "nav.library" },
  { href: "/lab", label: "nav.lab" },
  { href: "/settings", label: "nav.settings" },
];

/** Two rankings merging into one: what the engine does. */
function Mark() {
  return (
    <svg
      viewBox="0 0 28 28"
      className="size-6.5 shrink-0"
      fill="none"
      strokeWidth="3"
      strokeLinecap="round"
      aria-hidden
    >
      <path d="M4 6c7 0 7 8 14 8" stroke="var(--dense)" />
      <path d="M4 22c7 0 7-8 14-8" stroke="var(--bm25)" />
      <circle cx="21.5" cy="14" r="3.5" fill="var(--rerank)" />
    </svg>
  );
}

/** Shown while lost index files are made again after a start, which can take minutes. */
export function Preparing() {
  const t = useT();
  const { data } = useResource(api.health, (health) => health.preparing !== null, 2000);
  if (!data?.preparing) return null;
  const { done, total } = data.preparing;
  return (
    <div className="mx-auto max-w-2xl px-4 pt-4 text-sm">
      <p className="mb-1.5">{t("nav.preparing", { done, total })}</p>
      <Progress value={done / total} label={t("nav.preparing", { done, total })} />
    </div>
  );
}

export function Shell({ children }: { children: ReactNode }) {
  const t = useT();
  const pathname = usePathname();
  const [listOpen, setListOpen] = useState(false);
  const asking = pathname === "/";

  return (
    <div className="lg:grid lg:grid-cols-[13.75rem_minmax(0,1fr)]">
      <a
        href="#content"
        className="sr-only z-30 rounded-md bg-ink px-3 py-2 text-desk focus:not-sr-only focus:fixed focus:start-3 focus:top-3"
      >
        {t("nav.skip")}
      </a>
      <header className="sticky top-0 z-20 flex items-center gap-3 border-line bg-desk px-3 py-2 max-lg:border-b lg:h-dvh lg:flex-col lg:items-stretch lg:gap-5 lg:border-e lg:px-4 lg:py-5">
        <Link href="/" className="flex items-center gap-2.5 px-1 leading-tight font-bold">
          <Mark />
          <span className="max-lg:sr-only">Local RAG Engine</span>
        </Link>
        <nav aria-label={t("nav.main")} className="min-w-0 max-lg:flex-1">
          <ul className="flex gap-0.5 overflow-x-auto lg:flex-col">
            {LINKS.map(({ href, label }) => {
              const active = href === "/" ? asking : pathname.startsWith(href);
              return (
                <li key={href}>
                  <Link
                    href={href}
                    aria-current={active ? "page" : undefined}
                    className={`block rounded-md px-2 py-1.5 whitespace-nowrap ${
                      active ? "font-bold text-ink" : "text-ink-2 hover:text-ink"
                    }`}
                  >
                    {t(label)}
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>
        {asking && (
          <>
            <div className="min-h-0 flex-1 max-lg:hidden">
              <ConversationList />
            </div>
            <Button
              variant="quiet"
              className="px-2 lg:hidden"
              aria-label={t("talks.open")}
              icon={<PanelLeft />}
              onClick={() => setListOpen(true)}
            />
            <Dialog open={listOpen} onClose={() => setListOpen(false)} title={t("talks.title")} placement="side">
              <ConversationList titled={false} onPick={() => setListOpen(false)} />
            </Dialog>
          </>
        )}
        <div className="lg:mt-auto lg:space-y-3 lg:px-2">
          <CommandPalette />
          <div className="max-lg:hidden">
            <Preferences />
          </div>
        </div>
      </header>
      <DropTarget />
      <main id="content" tabIndex={-1} className="min-w-0 outline-none">
        <Preparing />
        {children}
      </main>
    </div>
  );
}
