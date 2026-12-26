"use client";

import { Check, FolderPlus, Plus, RefreshCw, Tag, Trash2, X } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { useI18n, useT } from "@/components/providers/i18n";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { ErrorNotice, Loading, Notice, Progress } from "@/components/ui/feedback";
import { controlLook } from "@/components/ui/fields";
import { Menu, MenuItem } from "@/components/ui/menu";
import { useAction } from "@/hooks/use-action";
import { useResource } from "@/hooks/use-resource";
import { api } from "@/lib/api";
import { formatBytes } from "@/lib/format";
import { formatDay, type MessageKey, type Translator } from "@/lib/i18n";
import type { Collection, DocumentInfo } from "@/types";
import { useUploads } from "./uploads";

export const working = (document: DocumentInfo) => document.status === "queued" || document.status === "processing";
const UNDO_MS = 8000;
const PAGE = 100;
const FILE_TYPES = ".pdf,.docx,.md,.markdown,.html,.htm,.txt,.csv,.tsv";

type Sort = "added" | "name" | "size";
const SORTS: Record<Sort, (a: DocumentInfo, b: DocumentInfo) => number> = {
  added: (a, b) => b.created_at.localeCompare(a.created_at),
  name: (a, b) => a.filename.localeCompare(b.filename, undefined, { numeric: true }),
  size: (a, b) => b.size_bytes - a.size_bytes,
};
const fold = (text: string) => text.normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase();

export function stageText(document: DocumentInfo, t: Translator): string {
  return t(`stage.${document.stage ?? "queued"}` as MessageKey);
}

/** Deletion waits a few seconds, so that it can be taken back. Leaving the page does not cancel
 * it: the user has asked for it. */
function useDelayedDelete(onDone: () => void) {
  const [hidden, setHidden] = useState<string[]>([]);
  const [error, setError] = useState<Error | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const waiting = useRef<string[]>([]);

  const commit = useCallback(async () => {
    clearTimeout(timer.current);
    const ids = waiting.current;
    waiting.current = [];
    for (const id of ids) await api.deleteDocument(id).catch(setError);
    onDone();
    setHidden((all) => all.filter((id) => !ids.includes(id)));
  }, [onDone]);
  useEffect(() => {
    const leave = () => waiting.current.forEach((id) => void api.deleteDocument(id, true));
    window.addEventListener("pagehide", leave);
    return () => {
      window.removeEventListener("pagehide", leave);
      clearTimeout(timer.current);
      leave();
    };
  }, []);

  return {
    hidden,
    error,
    remove: (ids: string[]) => {
      void commit(); // an earlier deletion is not affected by the undo of this one
      setError(null);
      waiting.current = ids;
      setHidden((all) => [...all, ...ids]);
      timer.current = setTimeout(() => void commit(), UNDO_MS);
    },
    undo: () => {
      clearTimeout(timer.current);
      const ids = waiting.current;
      waiting.current = [];
      setHidden((all) => all.filter((id) => !ids.includes(id)));
    },
  };
}

function Queue({ documents }: { documents: DocumentInfo[] }) {
  const t = useT();
  const { items, retry, remove, clear } = useUploads();
  if (items.length === 0) return null;
  return (
    <section aria-label={t("upload.title")} className="border-y border-line py-3 text-sm">
      <ul className="space-y-1.5">
        {items.map((item) => {
          const document = documents.find((candidate) => candidate.id === item.documentId);
          const busy = document && working(document);
          const failed = item.status === "failed" || document?.status === "failed";
          const text = failed
            ? (item.message ?? document?.error ?? t("library.failed"))
            : busy
              ? stageText(document, t)
              : t(
                  item.status === "waiting"
                    ? "upload.waiting"
                    : item.status === "sending"
                      ? "upload.sending"
                      : "upload.done",
                );
          const value = item.status === "waiting" ? 0 : item.status === "sending" ? 0.02 : (document?.progress ?? 1);
          return (
            <li
              key={item.id}
              className="grid grid-cols-[minmax(0,1fr)_minmax(8rem,16rem)_auto] items-center gap-x-4 max-sm:grid-cols-[1fr_auto]"
            >
              <span dir="auto" className="truncate font-medium">
                {item.file.name}
              </span>
              <span className={`max-sm:col-span-2 max-sm:row-start-2 ${failed ? "text-bad" : "text-ink-2"}`}>
                <span className="block">{text}</span>
                {!failed && (busy || item.status !== "done") && <Progress value={value} label={item.file.name} />}
              </span>
              <span className="flex w-16 justify-end">
                {item.status === "failed" && (
                  <Button
                    variant="quiet"
                    className="h-7 px-1.5"
                    icon={<RefreshCw />}
                    aria-label={t("upload.retry", { name: item.file.name })}
                    onClick={() => retry(item.id)}
                  />
                )}
                {(failed || (item.status === "done" && !busy)) && (
                  <Button
                    variant="quiet"
                    className="h-7 px-1.5"
                    icon={<X />}
                    aria-label={t("upload.dismiss", { name: item.file.name })}
                    onClick={() => remove(item.id)}
                  />
                )}
              </span>
            </li>
          );
        })}
      </ul>
      {items.length > 3 && items.every((item) => item.status === "done" || item.status === "failed") && (
        <button type="button" className="mt-2 underline underline-offset-4" onClick={clear}>
          {t("upload.clear")}
        </button>
      )}
    </section>
  );
}

function NameDialog({
  title,
  label,
  initial = "",
  open,
  onClose,
  onSubmit,
}: {
  title: string;
  label: string;
  initial?: string;
  open: boolean;
  onClose: () => void;
  onSubmit: (name: string) => Promise<unknown>;
}) {
  const t = useT();
  const [name, setName] = useState(initial);
  const save = useAction(async (value: string) => {
    await onSubmit(value);
    return true;
  });
  return (
    <Dialog open={open} title={title} onClose={onClose}>
      <form
        onSubmit={async (event) => {
          event.preventDefault();
          if (name.trim() && (await save.run(name.trim()))) onClose();
        }}
      >
        <input
          aria-label={label}
          value={name}
          maxLength={80}
          dir="auto"
          data-autofocus
          onChange={(event) => setName(event.target.value)}
          className={`${controlLook} h-10 w-full`}
        />
        <div className="mt-3">
          <ErrorNotice error={save.error} />
        </div>
        <div className="mt-4 flex justify-end gap-2">
          <Button onClick={onClose}>{t("common.cancel")}</Button>
          <Button type="submit" variant="primary" pending={save.pending} disabled={!name.trim()}>
            {t("common.save")}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

type Asking =
  | { kind: "collection"; ids: string[] }
  | { kind: "tag"; ids: string[] }
  | { kind: "rename" }
  | { kind: "remove" }
  | null;

export function Library() {
  const { t, locale } = useI18n();
  const uploads = useUploads();
  const { version } = uploads;
  const load = useCallback(
    (signal: AbortSignal) => (version >= 0 ? api.documents(signal) : Promise.resolve([])),
    [version],
  );
  const documents = useResource(load, (list) => list.some(working));
  const collections = useResource(api.collections);
  const settings = useResource(api.settings);
  const [last, setLast] = useState<DocumentInfo[] | null>(null);
  if (documents.data && documents.data !== last) setLast(documents.data);
  const all = documents.data ?? last;
  const { reload } = documents;
  const deletion = useDelayedDelete(reload);
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<Sort>("added");
  const [filter, setFilter] = useState("");
  const [picked, setPicked] = useState<string[]>([]);
  const [limit, setLimit] = useState(PAGE);
  const [asking, setAsking] = useState<Asking>(null);
  const input = useRef<HTMLInputElement>(null);
  const examples = useAction(api.addExamples);
  const change = useAction(async (work: () => Promise<unknown>) => {
    await work();
    reload();
    collections.reload();
    return true;
  });

  const present = (all ?? []).filter((document) => !deletion.hidden.includes(document.id));
  const words = fold(query).split(/\s+/).filter(Boolean);
  const [kind, value = ""] = filter.split(/:(.*)/s);
  const shown = present
    .filter((d) => {
      if (kind === "collection" && !d.collections.includes(value)) return false;
      if (kind === "tag" && !d.tags.includes(value)) return false;
      if (kind === "problems" && !d.error && d.status !== "failed") return false;
      const text = fold(`${d.filename} ${d.title ?? ""} ${d.tags.join(" ")}`);
      return words.every((word) => text.includes(word));
    })
    .toSorted(SORTS[sort]);
  const selection = picked.filter((id) => shown.some((document) => document.id === id));
  const selected = shown.filter((document) => selection.includes(document.id));
  const tags = [...new Set(present.flatMap((document) => document.tags))].toSorted();
  const current = kind === "collection" ? collections.data?.find((item) => item.id === value) : undefined;
  const nameOf = (id: string) => collections.data?.find((item) => item.id === id)?.name ?? "";
  const chunks = present.reduce((sum, document) => sum + document.chunk_count, 0);
  const add = (files: FileList | null) => uploads.add([...(files ?? [])]);
  const organize = (ids: string[], values: Parameters<typeof api.organize>[1]) =>
    change.run(() => api.organize(ids, values));

  const chooser = (
    <>
      <input
        ref={input}
        type="file"
        multiple
        accept={FILE_TYPES}
        className="sr-only"
        tabIndex={-1}
        aria-label={t("library.files")}
        onChange={(event) => {
          add(event.target.files);
          event.target.value = "";
        }}
      />
      <Button variant="primary" className="px-4 font-bold" icon={<Plus />} onClick={() => input.current?.click()}>
        {t("library.add")}
      </Button>
    </>
  );

  return (
    <div className="px-4 py-7 sm:px-10">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-read text-title font-semibold">{t("library.title")}</h1>
          {present.length > 0 && (
            <p className="mt-0.5 text-sm text-ink-2">
              {t("library.count", { count: present.length })}, {t("library.chunks", { count: chunks })}
            </p>
          )}
        </div>
        {chooser}
      </header>
      <div className="mt-5 space-y-4">
        <Queue documents={present} />
        <ErrorNotice error={documents.error ?? change.error ?? examples.error ?? deletion.error} />
        {deletion.hidden.length > 0 && (
          <Notice
            tone="good"
            action={
              <button type="button" className="font-bold underline underline-offset-4" onClick={deletion.undo}>
                {t("library.undo")}
              </button>
            }
          >
            {t("library.deleted", { count: deletion.hidden.length })}
          </Notice>
        )}
        {settings.data !== null && settings.data.unsuited_documents > 0 && (
          <Notice
            tone="warn"
            action={
              <Link href="/settings#languages" className="font-bold underline underline-offset-4">
                {t("settings.chooseLanguages")}
              </Link>
            }
          >
            {t("settings.unsuited", { count: settings.data.unsuited_documents })}
          </Notice>
        )}
        {!all && !documents.error && <Loading />}
        {all && present.length === 0 && deletion.hidden.length === 0 && (
          <section className="max-w-xl py-8">
            <h2 className="text-lg font-bold">{t("library.empty")}</h2>
            <p className="mt-1 text-ink-2">{t("library.hint")}</p>
            <Button
              className="mt-5"
              pending={examples.pending}
              onClick={async () => {
                await examples.run();
                reload();
              }}
            >
              {t("ask.addExamples")}
            </Button>
          </section>
        )}

        {present.length > 0 && (
          <>
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <input
                type="search"
                aria-label={t("library.search")}
                placeholder={t("library.search")}
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                className={`${controlLook} h-9 min-w-40 flex-1 sm:max-w-xs`}
              />
              <select
                aria-label={t("library.filter")}
                value={filter}
                onChange={(event) => setFilter(event.target.value)}
                className={`${controlLook} h-9 max-w-56`}
              >
                <option value="">{t("library.all")}</option>
                {collections.data && collections.data.length > 0 && (
                  <optgroup label={t("scope.collections")}>
                    {collections.data.map((item) => (
                      <option key={item.id} value={`collection:${item.id}`}>
                        {item.name} ({item.documents})
                      </option>
                    ))}
                  </optgroup>
                )}
                {tags.length > 0 && (
                  <optgroup label={t("scope.tags")}>
                    {tags.map((tag) => (
                      <option key={tag} value={`tag:${tag}`}>
                        {tag}
                      </option>
                    ))}
                  </optgroup>
                )}
                {present.some((d) => d.error || d.status === "failed") && (
                  <option value="problems">{t("library.problems")}</option>
                )}
              </select>
              <select
                aria-label={t("library.sort")}
                value={sort}
                onChange={(event) => setSort(event.target.value as Sort)}
                className={`${controlLook} h-9`}
              >
                {(Object.keys(SORTS) as Sort[]).map((name) => (
                  <option key={name} value={name}>
                    {t(`library.sort.${name}`)}
                  </option>
                ))}
              </select>
              {current && (
                <>
                  <Button variant="quiet" onClick={() => setAsking({ kind: "rename" })}>
                    {t("library.renameCollection")}
                  </Button>
                  <Button variant="quiet" onClick={() => setAsking({ kind: "remove" })}>
                    {t("library.deleteCollection")}
                  </Button>
                </>
              )}
            </div>
            {selection.length > 0 && (
              <SelectionBar
                selected={selected}
                collections={collections.data ?? []}
                onClear={() => setPicked([])}
                onOrganize={(values) => void organize(selection, values)}
                onNew={(what) => setAsking({ kind: what, ids: selection })}
                onReindex={() =>
                  void change.run(() =>
                    Promise.all(selected.filter((d) => !working(d)).map((d) => api.reindexDocument(d.id))),
                  )
                }
                onDelete={() => {
                  deletion.remove(selected.filter((d) => !working(d)).map((d) => d.id));
                  setPicked([]);
                }}
              />
            )}
            {shown.length === 0 && <p className="py-6 text-ink-2">{t("library.noMatch")}</p>}
            {shown.length > 0 && (
              <table className="w-full text-sm">
                <thead className="text-start text-ink-2">
                  <tr className="border-b border-line-strong">
                    <th className="w-8 py-2 text-start">
                      <input
                        type="checkbox"
                        aria-label={t("library.selectAll")}
                        className="size-4 align-middle accent-ink"
                        checked={selection.length === shown.length}
                        onChange={(event) => setPicked(event.target.checked ? shown.map((d) => d.id) : [])}
                      />
                    </th>
                    <th className="py-2 text-start font-medium">{t("library.name")}</th>
                    <th className="px-3 text-end font-medium max-md:hidden">{t("library.pages")}</th>
                    <th className="px-3 text-end font-medium max-md:hidden">{t("library.chunkCount")}</th>
                    <th className="px-3 text-end font-medium max-md:hidden">{t("library.size")}</th>
                    <th className="px-3 text-end font-medium max-lg:hidden">{t("library.added")}</th>
                    <th className="ps-3 text-start font-medium">{t("library.status")}</th>
                  </tr>
                </thead>
                <tbody>
                  {shown.slice(0, limit).map((document) => (
                    <tr
                      key={document.id}
                      className={`border-b border-line align-top ${selection.includes(document.id) ? "bg-raised/60" : ""}`}
                    >
                      <td className="py-2.5">
                        <input
                          type="checkbox"
                          aria-label={t("library.select", { name: document.filename })}
                          className="size-4 align-middle accent-ink"
                          checked={selection.includes(document.id)}
                          onChange={(event) =>
                            setPicked(
                              event.target.checked
                                ? [...selection, document.id]
                                : selection.filter((id) => id !== document.id),
                            )
                          }
                        />
                      </td>
                      <td className="min-w-0 py-2.5">
                        <Link
                          href={`/library/${document.id}`}
                          dir="auto"
                          className="font-medium break-all decoration-1 underline-offset-4 hover:underline"
                        >
                          {document.filename}
                        </Link>
                        {document.title && (
                          <span className="block text-ink-2">
                            <bdi>{document.title}</bdi>
                          </span>
                        )}
                        {(document.collections.length > 0 || document.tags.length > 0) && (
                          <span className="mt-1 flex flex-wrap gap-1 text-xs">
                            {document.collections.map((id) => (
                              <button
                                key={id}
                                type="button"
                                className="rounded border border-line-strong px-1.5 hover:bg-raised"
                                onClick={() => setFilter(`collection:${id}`)}
                              >
                                {nameOf(id)}
                              </button>
                            ))}
                            {document.tags.map((tag) => (
                              <button
                                key={tag}
                                type="button"
                                className="rounded px-1 text-ink-2 hover:bg-raised"
                                onClick={() => setFilter(`tag:${tag}`)}
                              >
                                #{tag}
                              </button>
                            ))}
                          </span>
                        )}
                        {document.error && <span className="mt-1 block text-bad">{document.error}</span>}
                      </td>
                      <td className="px-3 py-2.5 text-end max-md:hidden">{document.page_count ?? ""}</td>
                      <td className="px-3 py-2.5 text-end max-md:hidden">{document.chunk_count}</td>
                      <td className="px-3 py-2.5 text-end whitespace-nowrap max-md:hidden">
                        <bdi>{formatBytes(document.size_bytes)}</bdi>
                      </td>
                      <td className="px-3 py-2.5 text-end whitespace-nowrap max-lg:hidden">
                        {formatDay(document.created_at, locale)}
                      </td>
                      <td className="w-32 py-2.5 ps-3">
                        {working(document) ? (
                          <>
                            <span className="mb-1 block text-ink-2">{stageText(document, t)}</span>
                            <Progress value={document.progress} label={document.filename} />
                          </>
                        ) : (
                          <span className={document.status === "failed" ? "font-bold text-bad" : "text-ink-2"}>
                            {t(document.status === "failed" ? "library.failed" : "library.ready")}
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            {shown.length > limit && (
              <Button onClick={() => setLimit(limit + PAGE)}>
                + {Math.min(PAGE, shown.length - limit)} / {shown.length}
              </Button>
            )}
          </>
        )}
      </div>

      <NameDialog
        key={`new-${asking?.kind}`}
        open={asking?.kind === "collection" || asking?.kind === "tag"}
        title={t(asking?.kind === "tag" ? "library.tag" : "library.newCollection")}
        label={t(asking?.kind === "tag" ? "library.tagName" : "library.collectionName")}
        onClose={() => setAsking(null)}
        onSubmit={async (name) => {
          if (asking?.kind === "tag") await api.organize(asking.ids, { add_tags: [name] });
          if (asking?.kind === "collection") {
            const created = await api.createCollection(name);
            await api.organize(asking.ids, { add_collections: [created.id] });
          }
          reload();
          collections.reload();
        }}
      />
      <NameDialog
        key={`rename-${current?.id}`}
        open={asking?.kind === "rename"}
        title={t("library.renameCollection")}
        label={t("library.collectionName")}
        initial={current?.name}
        onClose={() => setAsking(null)}
        onSubmit={async (name) => {
          if (current) await api.renameCollection(current.id, name);
          collections.reload();
        }}
      />
      <Dialog open={asking?.kind === "remove"} title={t("library.deleteCollection")} onClose={() => setAsking(null)}>
        <p className="text-sm">{t("library.deleteCollectionText", { name: current?.name ?? "" })}</p>
        <div className="mt-5 flex justify-end gap-2">
          <Button onClick={() => setAsking(null)}>{t("common.cancel")}</Button>
          <Button
            variant="danger"
            pending={change.pending}
            onClick={async () => {
              if (current && (await change.run(() => api.deleteCollection(current.id)))) setFilter("");
              setAsking(null);
            }}
          >
            {t("library.deleteCollection")}
          </Button>
        </div>
      </Dialog>
    </div>
  );
}

interface BarProps {
  selected: DocumentInfo[];
  collections: Collection[];
  onClear: () => void;
  onOrganize: (values: Parameters<typeof api.organize>[1]) => void;
  onNew: (what: "collection" | "tag") => void;
  onReindex: () => void;
  onDelete: () => void;
}

/** What can be done with several documents at once. */
function SelectionBar({ selected, collections, onClear, onOrganize, onNew, onReindex, onDelete }: BarProps) {
  const t = useT();
  const tags = [...new Set(selected.flatMap((document) => document.tags))].toSorted();
  const inAll = (id: string) => selected.every((document) => document.collections.includes(id));
  return (
    <div
      role="toolbar"
      aria-label={t("library.selected", { count: selected.length })}
      className="sticky top-12 z-10 flex flex-wrap items-center gap-1 rounded-md bg-raised px-2 py-1.5 text-sm lg:top-2"
    >
      <span className="px-2 font-bold">{t("library.selected", { count: selected.length })}</span>
      <Menu icon={<FolderPlus />} label={t("library.toCollection")} className="h-8 px-2 text-ink">
        {(close) => (
          <>
            {collections.map((item) => (
              <MenuItem
                key={item.id}
                onClick={() => {
                  onOrganize(inAll(item.id) ? { remove_collections: [item.id] } : { add_collections: [item.id] });
                  close();
                }}
              >
                <Check className={`size-4 ${inAll(item.id) ? "" : "invisible"}`} aria-hidden />
                <span dir="auto">{inAll(item.id) ? t("library.fromCollection", { name: item.name }) : item.name}</span>
              </MenuItem>
            ))}
            <MenuItem
              onClick={() => {
                close();
                onNew("collection");
              }}
            >
              <Plus className="size-4" aria-hidden /> {t("library.newCollection")}
            </MenuItem>
          </>
        )}
      </Menu>
      <Menu icon={<Tag />} label={t("scope.tags")} className="h-8 px-2 text-ink">
        {(close) => (
          <>
            {tags.map((tag) => (
              <MenuItem
                key={tag}
                onClick={() => {
                  onOrganize({ remove_tags: [tag] });
                  close();
                }}
              >
                {t("library.untag", { name: tag })}
              </MenuItem>
            ))}
            <MenuItem
              onClick={() => {
                close();
                onNew("tag");
              }}
            >
              <Plus className="size-4" aria-hidden /> {t("library.tag")}
            </MenuItem>
          </>
        )}
      </Menu>
      <Button variant="quiet" className="h-8 px-2 text-ink" icon={<RefreshCw />} onClick={onReindex}>
        {t("library.reindex")}
      </Button>
      <Button variant="quiet" className="h-8 px-2 text-bad" icon={<Trash2 />} onClick={onDelete}>
        {t("common.delete")}
      </Button>
      <Button
        variant="quiet"
        className="ms-auto h-8 px-2"
        icon={<X />}
        aria-label={t("common.cancel")}
        onClick={onClear}
      />
    </div>
  );
}
