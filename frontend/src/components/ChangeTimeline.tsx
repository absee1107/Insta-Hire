import type { ChangeLogItem } from "../types/api";
import { formatIstTimestamp } from "../lib/format";

export function ChangeTimeline({ items }: { items: ChangeLogItem[] }) {
  if (items.length === 0) {
    return <p className="text-sm text-slate-500">No tracked changes yet.</p>;
  }

  return (
    <ol className="relative border-l border-slate-200 dark:border-slate-700 ml-2 space-y-4">
      {items.map((item) => (
        <li key={item.id} className="ml-4">
          <div className="absolute -left-1.5 mt-1.5 h-3 w-3 rounded-full bg-brand-600 border border-white dark:border-slate-900" />
          <p className="text-xs text-slate-500">
            {formatIstTimestamp(item.changed_at)} • {item.changed_by}
          </p>
          <p className="text-sm font-medium">
            {item.field}: <span className="line-through text-slate-400">{item.old_value || "—"}</span>{" "}
            → <span className="text-emerald-600 dark:text-emerald-400">{item.new_value || "—"}</span>
          </p>
          {item.reason && <p className="text-xs text-slate-500">{item.reason}</p>}
        </li>
      ))}
    </ol>
  );
}
