const BADGE_STYLES: Record<string, string> = {
  SHORTLISTED: "bg-indigo-100 text-indigo-800 dark:bg-indigo-900/40 dark:text-indigo-200",
  DRAFTED: "bg-slate-100 text-slate-800 dark:bg-slate-800 dark:text-slate-200",
  DRAFT: "bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-200",
  APPLIED: "bg-blue-100 text-blue-800 dark:bg-blue-900/40 dark:text-blue-200",
  SENT: "bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-200",
  RESPONDED: "bg-purple-100 text-purple-800 dark:bg-purple-900/40 dark:text-purple-200",
  INTERVIEW: "bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-200",
  OFFER: "bg-green-200 text-green-900 dark:bg-green-900/50 dark:text-green-200",
  REJECTED: "bg-red-100 text-red-800 dark:bg-red-900/40 dark:text-red-200",
  SKIPPED: "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-400",
  HIGH: "bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-200",
  MEDIUM: "bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-200",
  LOW: "bg-orange-100 text-orange-800 dark:bg-orange-900/40 dark:text-orange-200",
  NONE: "bg-red-100 text-red-800 dark:bg-red-900/40 dark:text-red-200",
  COMPLETED: "bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-200",
  FAILED: "bg-red-100 text-red-800 dark:bg-red-900/40 dark:text-red-200",
};

export function StatusBadge({ value }: { value: string | null | undefined }) {
  const label = value || "UNKNOWN";
  const cls =
    BADGE_STYLES[label.toUpperCase()] ??
    "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300";
  return (
    <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ${cls}`}>
      {label}
    </span>
  );
}
