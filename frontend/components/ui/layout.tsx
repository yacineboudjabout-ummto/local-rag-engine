import type { ReactNode } from "react";

interface PageHeaderProps {
  /** Left out where a surrounding page already has the title. */
  title?: string;
  description?: ReactNode;
  actions?: ReactNode;
}

export function PageHeader({ title, description, actions }: PageHeaderProps) {
  return (
    <header className="mb-7 flex flex-wrap items-end justify-between gap-x-8 gap-y-4">
      <div className="max-w-2xl">
        {title && <h1 className="mb-1.5 font-read text-title font-semibold">{title}</h1>}
        {description && <p className="text-ink-2">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-end gap-2">{actions}</div>}
    </header>
  );
}

interface PanelProps {
  title?: string;
  description?: ReactNode;
  aside?: ReactNode;
  children: ReactNode;
  className?: string;
}

export function Panel({ title, description, aside, children, className = "" }: PanelProps) {
  return (
    <section className={`min-w-0 rounded-lg bg-field p-5 ${className}`}>
      {title && (
        <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
          <div className="max-w-xl">
            <h2 className="text-lg leading-snug font-semibold">{title}</h2>
            {description && <p className="mt-0.5 text-sm text-ink-2">{description}</p>}
          </div>
          {aside}
        </div>
      )}
      {children}
    </section>
  );
}

/** Figures in one row, separated by space and a rule instead of boxes. */
export function Figures({ items }: { items: { label: string; value: ReactNode; note?: ReactNode }[] }) {
  return (
    <dl className="grid grid-cols-2 gap-y-6 rounded-lg bg-field py-5 sm:grid-cols-[repeat(auto-fit,minmax(9rem,1fr))]">
      {items.map((item) => (
        <div key={item.label} className="border-line px-5 not-first:border-l max-sm:odd:border-l-0">
          <dt className="text-sm text-ink-2">{item.label}</dt>
          <dd className="mt-0.5 text-2xl leading-tight font-semibold break-words">{item.value}</dd>
          {item.note && <dd className="mt-1 text-xs text-ink-2">{item.note}</dd>}
        </div>
      ))}
    </dl>
  );
}
