"use client";

import { ChartColumn, Files, Gauge, LayoutDashboard, MessagesSquare, Moon, Search, Settings, Sun } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useSyncExternalStore } from "react";

const LINKS = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/documents", label: "Documents", icon: Files },
  { href: "/chat", label: "Chat", icon: MessagesSquare },
  { href: "/playground", label: "Playground", icon: Search },
  { href: "/evaluation", label: "Evaluation", icon: Gauge },
  { href: "/benchmarks", label: "Benchmarks", icon: ChartColumn },
  { href: "/settings", label: "Settings", icon: Settings },
];

/** Two rankings merging into one: what the engine does. */
function Mark() {
  return (
    <svg viewBox="0 0 28 28" className="size-7 shrink-0" fill="none" strokeWidth="3" strokeLinecap="round" aria-hidden>
      <path d="M4 6c7 0 7 8 14 8" stroke="var(--dense)" />
      <path d="M4 22c7 0 7-8 14-8" stroke="var(--bm25)" />
      <circle cx="21.5" cy="14" r="3.5" fill="var(--rerank)" />
    </svg>
  );
}

function subscribe(notify: () => void) {
  const observer = new MutationObserver(notify);
  observer.observe(document.documentElement, { attributeFilter: ["data-theme"] });
  return () => observer.disconnect();
}

function ThemeButton() {
  const light = useSyncExternalStore(
    subscribe,
    () => document.documentElement.dataset.theme === "light",
    () => false,
  );
  const toggle = () => {
    const next = light ? "dark" : "light";
    document.documentElement.dataset.theme = next;
    localStorage.setItem("rag.theme", next);
  };
  const Icon = light ? Moon : Sun;
  return (
    <button
      type="button"
      onClick={toggle}
      className="flex h-9 items-center gap-2.5 rounded-md px-2.5 text-sm text-ink-2 transition-colors hover:bg-surface hover:text-ink"
    >
      <Icon className="size-4" aria-hidden />
      <span className="max-lg:sr-only">{light ? "Dark theme" : "Light theme"}</span>
    </button>
  );
}

export function Nav() {
  const pathname = usePathname();
  const list = useRef<HTMLUListElement>(null);
  useEffect(() => {
    // On small screens the links scroll sideways; keep the current one visible.
    list.current?.querySelector("[aria-current]")?.scrollIntoView({ inline: "center", block: "nearest" });
  }, [pathname]);
  return (
    <div className="sticky top-0 z-10 flex items-center gap-2 border-line bg-plane px-3 py-2 max-lg:border-b lg:h-dvh lg:w-56 lg:shrink-0 lg:flex-col lg:items-stretch lg:border-r lg:p-4">
      <Link href="/" className="flex items-center gap-2.5 px-1 leading-tight font-semibold lg:mb-6 lg:px-1.5">
        <Mark />
        <span className="max-lg:sr-only">Local RAG Engine</span>
      </Link>
      <nav aria-label="Main" className="min-w-0 flex-1 overflow-x-auto [scrollbar-width:none]">
        <ul ref={list} className="flex gap-0.5 lg:flex-col">
          {LINKS.map(({ href, label, icon: Icon }) => {
            const active = href === "/" ? pathname === "/" : pathname.startsWith(href);
            return (
              <li key={href}>
                <Link
                  href={href}
                  aria-current={active ? "page" : undefined}
                  className={`flex h-9 items-center gap-2.5 rounded-md px-2.5 text-sm whitespace-nowrap transition-colors ${
                    active ? "bg-raised font-medium text-ink" : "text-ink-2 hover:bg-surface hover:text-ink"
                  }`}
                >
                  <Icon className="size-4 max-lg:hidden" aria-hidden />
                  {label}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>
      <ThemeButton />
    </div>
  );
}
