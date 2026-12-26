"use client";

import { FolderSearch } from "lucide-react";
import { useT } from "@/components/providers/i18n";
import { Menu } from "@/components/ui/menu";
import { useResource } from "@/hooks/use-resource";
import { api } from "@/lib/api";
import type { Scope } from "@/types";

type Kind = "collections" | "tags" | "documents";

const sizeOf = (scope?: Scope) =>
  (scope?.collections?.length ?? 0) + (scope?.tags?.length ?? 0) + (scope?.documents?.length ?? 0);

function Choices({ scope, onChange }: { scope?: Scope; onChange: (scope?: Scope) => void }) {
  const t = useT();
  const collections = useResource(api.collections);
  const documents = useResource(api.documents);
  const tags = [...new Set(documents.data?.flatMap((document) => document.tags))].toSorted();
  const toggle = (kind: Kind, value: string) => {
    const current = scope?.[kind] ?? [];
    const next = {
      ...scope,
      [kind]: current.includes(value) ? current.filter((item) => item !== value) : [...current, value],
    };
    onChange(sizeOf(next) ? next : undefined);
  };
  const group = (kind: Kind, title: string, items: { value: string; label: string }[]) =>
    items.length > 0 && (
      <fieldset className="pt-1">
        <legend className="px-2 pt-1 font-bold">{title}</legend>
        {items.map(({ value, label }) => (
          <label key={value} className="flex cursor-pointer items-start gap-2 rounded px-2 py-1 hover:bg-raised">
            <input
              type="checkbox"
              className="mt-1 size-3.5 shrink-0 accent-ink"
              checked={scope?.[kind]?.includes(value) ?? false}
              onChange={() => toggle(kind, value)}
            />
            <span className="min-w-0 break-words" dir="auto">
              {label}
            </span>
          </label>
        ))}
      </fieldset>
    );
  return (
    <div className="w-64">
      {group(
        "collections",
        t("scope.collections"),
        (collections.data ?? []).map((c) => ({ value: c.id, label: c.name })),
      )}
      {collections.data?.length === 0 && <p className="px-2 py-1 text-ink-2">{t("scope.none")}</p>}
      {group(
        "tags",
        t("scope.tags"),
        tags.map((tag) => ({ value: tag, label: tag })),
      )}
      {group(
        "documents",
        t("scope.documents"),
        (documents.data ?? []).map((d) => ({ value: d.id, label: d.filename })),
      )}
      {sizeOf(scope) > 0 && (
        <button
          type="button"
          className="mt-1 w-full rounded px-2 py-1.5 text-start font-medium hover:bg-raised"
          onClick={() => onChange(undefined)}
        >
          {t("scope.clear")}
        </button>
      )}
    </div>
  );
}

export function ScopeMenu({ scope, onChange }: { scope?: Scope; onChange: (scope?: Scope) => void }) {
  const t = useT();
  const size = sizeOf(scope);
  const value = size ? t("scope.some", { count: size }) : t("scope.all");
  return (
    <Menu
      up
      icon={<FolderSearch />}
      ariaLabel={`${t("scope.label")}: ${value}`}
      label={<span className={size ? "font-bold text-ink" : ""}>{value}</span>}
      className="h-8 px-2 font-normal"
    >
      {() => <Choices scope={scope} onChange={onChange} />}
    </Menu>
  );
}
