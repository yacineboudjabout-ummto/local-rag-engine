"use client";

import { Search } from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { useConversations } from "@/components/ask/conversations";
import { useI18n, useSetLocale } from "@/components/providers/i18n";
import { useTheme } from "@/components/providers/theme";
import { Dialog } from "@/components/ui/dialog";
import { useResource } from "@/hooks/use-resource";
import { api } from "@/lib/api";
import { LOCALE_NAMES, LOCALES, type MessageKey } from "@/lib/i18n";

interface Item {
  id: string;
  label: string;
  group: string;
  run: () => void;
}

const PAGES: { href: string; label: MessageKey; key?: string }[] = [
  { href: "/", label: "nav.ask", key: "a" },
  { href: "/library", label: "nav.library", key: "l" },
  { href: "/lab", label: "nav.lab", key: "t" },
  { href: "/lab/evaluation", label: "lab.evaluation" },
  { href: "/lab/benchmarks", label: "lab.benchmarks" },
  { href: "/lab/questions", label: "lab.questions" },
  { href: "/settings", label: "nav.settings", key: "s" },
];
const MOST = 8;
const fold = (text: string) => text.normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase();

const typing = (target: EventTarget | null) =>
  target instanceof HTMLElement && (target.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName));

/** The letter on the key. On an Arabic layout the same key is found by its position. */
const keyOf = (event: KeyboardEvent) =>
  /^Key[A-Z]$/.test(event.code) && !/^[a-z]$/i.test(event.key) ? event.code.slice(3).toLowerCase() : event.key;

/** Everything by keyboard. Ctrl+K or Cmd+K opens the list, "?" the overview of the shortcuts, and
 * "g" followed by a letter goes to a page. */
export function CommandPalette() {
  const { t } = useI18n();
  const router = useRouter();
  const { startNew } = useConversations();
  const [open, setOpen] = useState<"palette" | "help" | null>(null);
  const prefix = useRef(0);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const key = keyOf(event);
      if ((event.ctrlKey || event.metaKey) && key.toLowerCase() === "k") {
        event.preventDefault();
        setOpen((current) => (current === "palette" ? null : "palette"));
        return;
      }
      if (
        event.ctrlKey ||
        event.metaKey ||
        event.altKey ||
        typing(event.target) ||
        document.querySelector("dialog[open]")
      )
        return;
      const page = Date.now() - prefix.current < 1200 && PAGES.find((item) => item.key === key);
      prefix.current = 0;
      if (page) router.push(page.href);
      else if (key === "g") prefix.current = Date.now();
      else if (key === "?" || key === "؟") setOpen("help");
      else if (key === "n") startNew();
      else if (key === "/") {
        const field = [
          ...document.querySelectorAll<HTMLElement>("[data-composer] textarea, main input[type=search]"),
        ].at(-1);
        if (!field) return;
        event.preventDefault();
        field.focus();
      } else if (/^[1-9]$/.test(event.key)) {
        const answers = document.querySelectorAll("[data-exchange]");
        answers[answers.length - 1]?.querySelector<HTMLElement>(`[data-cite="${event.key}"]`)?.click();
      } else return;
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [router, startNew]);

  const close = useCallback(() => setOpen(null), []);
  return (
    <>
      <button
        type="button"
        onClick={() => setOpen("palette")}
        aria-label={t("palette.button")}
        aria-keyshortcuts="Control+K Meta+K"
        className="flex w-full items-center gap-2 rounded-md text-sm text-ink-2 hover:text-ink max-lg:p-2 lg:justify-between"
      >
        <Search className="size-4 lg:hidden" aria-hidden />
        <span className="max-lg:hidden">{t("palette.button")}</span>
        <kbd dir="ltr" className="font-mono text-xs max-lg:hidden">
          Ctrl K
        </kbd>
      </button>
      <Dialog open={open === "palette"} title={t("palette.title")} onClose={close}>
        <Palette onClose={close} onHelp={() => setOpen("help")} />
      </Dialog>
      <Dialog open={open === "help"} title={t("palette.shortcuts")} onClose={close}>
        <Shortcuts />
      </Dialog>
    </>
  );
}

function Shortcuts() {
  const { t } = useI18n();
  const rows: [string[], string][] = [
    [["Ctrl", "K"], t("palette.open")],
    [["/"], t("palette.focus")],
    [["n"], t("palette.newQuestion")],
    [["1", "…", "9"], t("palette.sources")],
    ...PAGES.filter((page) => page.key).map((page): [string[], string] => [
      ["g", page.key ?? ""],
      t("palette.goTo", { page: t(page.label) }),
    ]),
    [["?"], t("palette.help")],
  ];
  return (
    <dl className="grid grid-cols-[auto_1fr] items-baseline gap-x-5 gap-y-2 text-sm">
      {rows.map(([keys, text]) => (
        <div key={text} className="contents">
          <dt dir="ltr" className="flex gap-1">
            {keys.map((key) => (
              <kbd
                key={key}
                className="min-w-6 rounded border border-line-strong px-1.5 text-center font-mono text-xs leading-5"
              >
                {key}
              </kbd>
            ))}
          </dt>
          <dd>{text}</dd>
        </div>
      ))}
    </dl>
  );
}

function Palette({ onClose, onHelp }: { onClose: () => void; onHelp: () => void }) {
  const { t } = useI18n();
  const router = useRouter();
  const setLocale = useSetLocale();
  const { setTheme } = useTheme();
  const { startNew } = useConversations();
  const documents = useResource(api.documents);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const text = query.trim();
  const load = useCallback((signal: AbortSignal) => api.conversations(text, signal), [text]);
  const talks = useResource(load);
  const list = useRef<HTMLUListElement>(null);

  const go = (href: string) => () => router.push(href);
  const pages = PAGES.map(({ href, label }): Item => ({
    id: href,
    label: t(label),
    group: t("palette.pages"),
    run: go(href),
  }));
  const actions: Item[] = [
    { id: "new", label: t("ask.new"), run: startNew },
    { id: "light", label: `${t("theme.label")}: ${t("theme.light")}`, run: () => setTheme("light") },
    { id: "dark", label: `${t("theme.label")}: ${t("theme.dark")}`, run: () => setTheme("dark") },
    { id: "system", label: `${t("theme.label")}: ${t("theme.system")}`, run: () => setTheme(null) },
    ...LOCALES.map((name) => ({
      id: name,
      label: `${t("language.label")}: ${LOCALE_NAMES[name]}`,
      run: () => setLocale(name),
    })),
    { id: "help", label: t("palette.shortcuts"), run: onHelp },
  ].map((item) => ({ ...item, group: t("palette.actions") }));
  const files = (documents.data ?? []).map((document): Item => ({
    id: document.id,
    label: document.title ? `${document.filename}, ${document.title}` : document.filename,
    group: t("scope.documents"),
    run: go(`/library/${document.id}`),
  }));
  const words = fold(text).split(/\s+/).filter(Boolean);
  const matching = (items: Item[]) =>
    items.filter((item) => words.every((word) => fold(item.label).includes(word))).slice(0, MOST);
  const items = [
    ...matching(pages),
    ...matching(actions),
    ...(text ? matching(files) : []),
    // The backend also looks into questions and answers, so these are not filtered again.
    ...(talks.data ?? []).slice(0, text ? MOST : 4).map((talk): Item => ({
      id: talk.id,
      label: talk.title,
      group: t("talks.title"),
      run: go(`/?c=${talk.id}`),
    })),
  ];
  const index = Math.min(active, items.length - 1);
  const run = (item: Item | undefined) => {
    if (!item) return;
    if (item.id !== "help") onClose();
    item.run();
  };
  const move = (step: number) => {
    const next = (index + step + items.length) % Math.max(items.length, 1);
    setActive(next);
    list.current?.querySelector(`[data-index="${next}"]`)?.scrollIntoView({ block: "nearest" });
  };

  return (
    <div>
      <input
        role="combobox"
        aria-expanded
        aria-controls="palette-list"
        aria-activedescendant={items[index] ? `palette-${index}` : undefined}
        aria-label={t("palette.placeholder")}
        placeholder={t("palette.placeholder")}
        data-autofocus
        dir="auto"
        value={query}
        onChange={(event) => {
          setQuery(event.target.value);
          setActive(0);
        }}
        onKeyDown={(event) => {
          if (event.key === "ArrowDown" || event.key === "ArrowUp") {
            event.preventDefault();
            move(event.key === "ArrowDown" ? 1 : -1);
          } else if (event.key === "Enter") {
            event.preventDefault();
            run(items[index]);
          }
        }}
        className="h-11 w-full rounded-md border-[1.5px] border-ink bg-desk px-3 outline-none placeholder:text-ink-2"
      />
      <ul
        ref={list}
        id="palette-list"
        role="listbox"
        aria-label={t("palette.title")}
        className="mt-3 max-h-[50dvh] overflow-y-auto text-sm"
      >
        {items.map((item, position) => (
          <li key={`${item.group}-${item.id}`} role="presentation">
            {item.group !== items[position - 1]?.group && <p className="px-2 pt-2 pb-1 font-bold">{item.group}</p>}
            <button
              type="button"
              id={`palette-${position}`}
              role="option"
              aria-selected={position === index}
              data-index={position}
              tabIndex={-1}
              dir="auto"
              onPointerMove={() => setActive(position)}
              onClick={() => run(item)}
              className={`block w-full truncate rounded px-2 py-1.5 text-start ${position === index ? "bg-ink text-desk" : ""}`}
            >
              {item.label}
            </button>
          </li>
        ))}
        {items.length === 0 && <li className="px-2 py-3 text-ink-2">{t("palette.none")}</li>}
      </ul>
    </div>
  );
}
