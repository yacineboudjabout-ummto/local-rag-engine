import type { ReactNode } from "react";

export interface RowBar {
  key: string;
  label: ReactNode;
  value: number;
  display: string;
  color?: string;
  title?: string;
}

/** Horizontal bars on one linear scale with the value beside each bar. */
export function RowBars({ rows, label }: { rows: RowBar[]; label: string }) {
  const max = Math.max(...rows.map((row) => row.value), Number.MIN_VALUE);
  return (
    <table className="w-full text-sm" aria-label={label}>
      <tbody>
        {rows.map((row) => (
          <tr key={row.key} title={row.title}>
            <th scope="row" className="w-px py-1.5 pe-4 text-start font-normal whitespace-nowrap">
              {row.label}
            </th>
            <td className="py-1.5">
              <div className="flex items-center gap-2">
                <div
                  className="h-3.5 min-w-0.5 rounded-e-[4px]"
                  style={{ width: `calc((100% - 5rem) * ${row.value / max})`, background: row.color ?? "var(--ink-2)" }}
                />
                <span className="whitespace-nowrap">{row.display}</span>
              </div>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
