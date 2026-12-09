export function DiffViewer({
  baseText,
  tailoredText,
}: {
  baseText: string;
  tailoredText: string;
}) {
  const baseLines = new Set(baseText.split(/\r?\n/).map((l) => l.trim()).filter(Boolean));
  const tailoredLines = tailoredText.split(/\r?\n/).filter((l) => l.trim().length > 0);

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
      <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-900/60 p-4">
        <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-2">
          Base Resume
        </h4>
        <pre className="whitespace-pre-wrap font-mono text-xs text-slate-700 dark:text-slate-300 max-h-96 overflow-y-auto">
          {baseText || "No base resume text available."}
        </pre>
      </div>
      <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
        <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-2">
          Tailored Resume (highlights modified/rephrased lines)
        </h4>
        <div className="font-mono text-xs space-y-1 max-h-96 overflow-y-auto">
          {tailoredLines.length === 0 && (
            <p className="text-slate-500">No tailored resume generated yet.</p>
          )}
          {tailoredLines.map((line, idx) => {
            const changed = !baseLines.has(line.trim());
            return (
              <div
                key={idx}
                className={
                  changed
                    ? "bg-emerald-50 dark:bg-emerald-950/50 text-emerald-900 dark:text-emerald-200 px-1.5 py-0.5 rounded"
                    : "text-slate-700 dark:text-slate-300 px-1.5"
                }
              >
                {changed ? `+ ${line}` : `  ${line}`}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
