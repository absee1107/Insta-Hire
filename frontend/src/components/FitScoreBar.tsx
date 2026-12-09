export function FitScoreBar({ score }: { score: number | null | undefined }) {
  if (score === null || score === undefined) {
    return <span className="text-xs text-slate-400">Unscored</span>;
  }
  const clamped = Math.max(0, Math.min(100, score));
  const barColor =
    clamped >= 80
      ? "bg-emerald-500"
      : clamped >= 70
        ? "bg-blue-500"
        : clamped >= 50
          ? "bg-amber-500"
          : "bg-red-500";

  return (
    <div className="flex items-center gap-2 min-w-[110px]">
      <div className="h-2 w-20 rounded-full bg-slate-200 dark:bg-slate-700 overflow-hidden">
        <div
          className={`h-full rounded-full ${barColor}`}
          style={{ width: `${clamped}%` }}
          aria-label={`Fit score ${clamped} out of 100`}
        />
      </div>
      <span className="text-xs font-semibold tabular-nums">{clamped}</span>
    </div>
  );
}
