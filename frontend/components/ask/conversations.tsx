"use client";

import { Ellipsis } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { createContext, Suspense, useCallback, useContext, useMemo, useState, type ReactNode } from "react";
import { useI18n, useT } from "@/components/providers/i18n";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { ErrorNotice } from "@/components/ui/feedback";
import { controlLook } from "@/components/ui/fields";
import { Menu, MenuItem } from "@/components/ui/menu";
import { useAction } from "@/hooks/use-action";
import { useResource } from "@/hooks/use-resource";
import { api } from "@/lib/api";
import { formatDay } from "@/lib/i18n";
import type { ConversationSummary } from "@/types";

interface Conversations {
  /** Null until the user has chosen, and while that is not known. */
  keep: boolean | null;
  /** The settings have arrived, so `keep` being null means "not chosen". */
  known: boolean;
  setKeep: (keep: boolean) => void;
  isPrivate: boolean;
  setPrivate: (value: boolean) => void;
  /** Changes whenever the list may have changed. */
  version: number;
  reload: () => void;
  /** Changes when a new question is started on the empty page. */
  fresh: number;
  startNew: () => void;
}

const Context = createContext<Conversations | null>(null);

export function ConversationsProvider({ children }: { children: ReactNode }) {
  const settings = useResource(api.settings);
  const [chosen, setChosen] = useState<boolean | null>(null);
  const [isPrivate, setPrivate] = useState(false);
  const [version, setVersion] = useState(0);
  const [fresh, setFresh] = useState(0);
  const router = useRouter();
  const reload = useCallback(() => setVersion((value) => value + 1), []);
  const startNew = useCallback(() => {
    // On a private conversation the address does not change, so the page is reset by hand.
    if (!new URLSearchParams(window.location.search).has("c")) setFresh((value) => value + 1);
    router.push("/");
  }, [router]);
  const known = settings.data !== null;
  const keep = chosen ?? settings.data?.privacy.store_conversations ?? null;
  const value = useMemo(
    () => ({ keep, known, setKeep: setChosen, isPrivate, setPrivate, version, reload, fresh, startNew }),
    [keep, known, isPrivate, version, reload, fresh, startNew],
  );
  return <Context value={value}>{children}</Context>;
}

const NOTHING: Conversations = {
  keep: null, known: false, setKeep: () => {}, isPrivate: false, setPrivate: () => {}, version: 0, reload: () => {}, fresh: 0, startNew: () => {},
}; // prettier-ignore
export const useConversations = (): Conversations => useContext(Context) ?? NOTHING;

/** Asked once, before anything is stored. Questions can be asked without answering it. */
export function Consent() {
  const t = useT();
  const { keep, known, setKeep } = useConversations();
  const save = useAction(api.saveSettings);
  if (!known || keep !== null) return null;
  const choose = async (value: boolean) => {
    if (await save.run({ privacy: { store_conversations: value } })) setKeep(value);
  };
  return (
    <section aria-labelledby="consent" className="max-w-2xl border-s-2 border-ink ps-4">
      <h2 id="consent" className="font-bold">
        {t("consent.title")}
      </h2>
      <p className="mt-1 text-sm text-ink-2">{t("consent.text")}</p>
      <div className="mt-3 flex flex-wrap gap-2">
        <Button pending={save.pending} onClick={() => void choose(true)}>
          {t("consent.yes")}
        </Button>
        <Button disabled={save.pending} onClick={() => void choose(false)}>
          {t("consent.no")}
        </Button>
      </div>
      <div className="mt-2">
        <ErrorNotice error={save.error} />
      </div>
    </section>
  );
}

interface ListProps {
  titled?: boolean;
  onPick?: () => void;
}

export function ConversationList(props: ListProps) {
  return (
    <Suspense>
      <List {...props} />
    </Suspense>
  );
}

function List({ titled = true, onPick }: ListProps) {
  const t = useT();
  const { keep, version, startNew } = useConversations();
  const [query, setQuery] = useState("");
  const load = useCallback(
    // The version is not used, but a new function makes the list load again.
    (signal: AbortSignal) => (version >= 0 ? api.conversations(query.trim(), signal) : Promise.resolve([])),
    [query, version],
  );
  const { data } = useResource(load);
  const [last, setLast] = useState<ConversationSummary[]>([]);
  if (data && data !== last) setLast(data); // keeps the old list on screen while the new one loads
  const items = data ?? last;
  const current = useSearchParams().get("c");

  return (
    <div className="flex h-full min-h-0 flex-col gap-2 text-sm">
      <button
        type="button"
        className="rounded-md px-2 py-1.5 text-start font-medium hover:bg-raised"
        onClick={() => {
          startNew();
          onPick?.();
        }}
      >
        {t("ask.new")}
      </button>
      {titled && <h2 className="px-2 pt-1 font-bold">{t("talks.title")}</h2>}
      {(items.length > 7 || query) && (
        <input
          type="search"
          aria-label={t("talks.search")}
          placeholder={t("talks.search")}
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          className={`${controlLook} mx-2 h-8 text-sm`}
        />
      )}
      {items.length === 0 && (
        <p className="px-2 text-ink-2">{t(query ? "talks.noMatch" : keep === false ? "talks.off" : "talks.none")}</p>
      )}
      <ul className="-mx-1 min-h-0 flex-1 overflow-y-auto px-1 pb-16">
        {items.map((item) => (
          <Item key={item.id} item={item} current={item.id === current} onPick={onPick} />
        ))}
      </ul>
    </div>
  );
}

function Item({ item, current, onPick }: { item: ConversationSummary; current: boolean; onPick?: () => void }) {
  const { t, locale } = useI18n();
  const { reload, startNew } = useConversations();
  const [mode, setMode] = useState<"rename" | "delete" | null>(null);
  const [title, setTitle] = useState(item.title);
  const rename = useAction(api.renameConversation);
  const remove = useAction(async (id: string) => {
    await api.deleteConversation(id);
    return true;
  });
  const done = () => {
    setMode(null);
    reload();
  };
  return (
    <li className={`group/item flex items-center rounded-md ${current ? "bg-raised" : "hover:bg-raised/60"}`}>
      <Link
        href={`/?c=${item.id}`}
        aria-current={current ? "page" : undefined}
        dir="auto"
        title={`${item.title}\n${formatDay(item.updated_at, locale)}`}
        onClick={onPick}
        className={`min-w-0 flex-1 truncate px-2 py-1.5 ${current ? "text-ink" : "text-ink-2 hover:text-ink"}`}
      >
        {item.title}
      </Link>
      <div className="opacity-0 group-hover/item:opacity-100 focus-within:opacity-100 max-lg:opacity-100 has-[[aria-expanded=true]]:opacity-100">
        <Menu
          align="end"
          label={null}
          ariaLabel={t("talks.actions", { title: item.title })}
          icon={<Ellipsis />}
          className="h-7 px-1.5"
        >
          {(close) => (
            <>
              <MenuItem
                onClick={() => {
                  close();
                  setTitle(item.title);
                  setMode("rename");
                }}
              >
                {t("talks.rename")}
              </MenuItem>
              <a
                href={api.conversationExportUrl(item.id)}
                download
                onClick={close}
                className="block rounded px-2 py-1.5 hover:bg-raised"
              >
                {t("talks.export")}
              </a>
              <MenuItem
                danger
                onClick={() => {
                  close();
                  setMode("delete");
                }}
              >
                {t("talks.delete")}
              </MenuItem>
            </>
          )}
        </Menu>
      </div>

      <Dialog open={mode === "rename"} title={t("talks.rename")} onClose={() => setMode(null)}>
        <form
          onSubmit={async (event) => {
            event.preventDefault();
            if (title.trim() && (await rename.run(item.id, title))) done();
          }}
        >
          <input
            aria-label={t("talks.name")}
            value={title}
            maxLength={200}
            dir="auto"
            data-autofocus
            onChange={(event) => setTitle(event.target.value)}
            className={`${controlLook} h-10 w-full`}
          />
          <div className="mt-3">
            <ErrorNotice error={rename.error} />
          </div>
          <div className="mt-4 flex justify-end gap-2">
            <Button onClick={() => setMode(null)}>{t("common.cancel")}</Button>
            <Button type="submit" variant="primary" pending={rename.pending} disabled={!title.trim()}>
              {t("common.save")}
            </Button>
          </div>
        </form>
      </Dialog>
      <Dialog open={mode === "delete"} title={t("talks.deleteTitle")} onClose={() => setMode(null)}>
        <p className="text-sm break-words">{t("talks.deleteText", { title: item.title })}</p>
        <div className="mt-3">
          <ErrorNotice error={remove.error} />
        </div>
        <div className="mt-5 flex justify-end gap-2">
          <Button onClick={() => setMode(null)}>{t("common.cancel")}</Button>
          <Button
            variant="danger"
            pending={remove.pending}
            onClick={async () => {
              if (!(await remove.run(item.id))) return;
              done();
              if (current) startNew();
            }}
          >
            {t("common.delete")}
          </Button>
        </div>
      </Dialog>
    </li>
  );
}
