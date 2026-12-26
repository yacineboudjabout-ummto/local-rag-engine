"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { useT } from "@/components/providers/i18n";
import type { MessageKey } from "@/lib/i18n";

const TABS: { href: string; label: MessageKey }[] = [
  { href: "/lab", label: "lab.search" },
  { href: "/lab/evaluation", label: "lab.evaluation" },
  { href: "/lab/benchmarks", label: "lab.benchmarks" },
  { href: "/lab/questions", label: "lab.questions" },
];

/** Everything for understanding and measuring in one place. */
export function LabPage({ children }: { children: ReactNode }) {
  const t = useT();
  const pathname = usePathname();
  return (
    <div className="px-4 py-7 sm:px-10">
      <h1 className="font-read text-title font-semibold">{t("lab.title")}</h1>
      <p className="mt-0.5 text-sm text-ink-2">{t("lab.intro")}</p>
      <nav aria-label={t("lab.title")} className="mt-4 mb-6 overflow-x-auto border-b border-line">
        <ul className="flex gap-6">
          {TABS.map(({ href, label }) => (
            <li key={href}>
              <Link
                href={href}
                aria-current={pathname === href ? "page" : undefined}
                className={`block py-2 whitespace-nowrap ${
                  pathname === href ? "font-bold shadow-[inset_0_-2.5px_0_var(--ink)]" : "text-ink-2 hover:text-ink"
                }`}
              >
                {t(label)}
              </Link>
            </li>
          ))}
        </ul>
      </nav>
      {children}
    </div>
  );
}
