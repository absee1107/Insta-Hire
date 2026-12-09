import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import { formatIstTimestamp } from "../lib/format";

export function RunHistory() {
  const [selectedRunId, setSelectedRunId] = useState<number | null>(null);

  const runsQuery = useQuery({
    queryKey: ["runs"],
    queryFn: api.listRuns,
  });

  const detailQuery = useQuery({
    queryKey: ["run-detail", selectedRunId],
    queryFn: () => api.getRun(selectedRunId!),
    enabled: selectedRunId !== null,
  });

  const handleDownloadReport = (runId: number, md: string) => {
    const blob = new Blob([md], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `jobpilot_run_${runId}_report.md`;
    link.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold tracking-tight">Run History</h2>
        <p className="text-sm text-slate-500">Daily pipeline executions, event logs, and reports.</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="space-y-3">
          {(runsQuery.data ?? []).map((run) => (
            <button
              key={run.id}
              type="button"
              onClick={() => setSelectedRunId(run.id)}
              className={`w-full text-left rounded-xl border p-4 space-y-1 transition-colors ${
                selectedRunId === run.id
                  ? "border-brand-600 bg-brand-50/50 dark:bg-brand-950/30"
                  : "border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900"
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="font-semibold text-sm">Run #{run.id}</span>
                <StatusBadge value={run.status} />
              </div>
              <p className="text-xs text-slate-500">{formatIstTimestamp(run.started_at)}</p>
              <p className="text-xs text-slate-600 dark:text-slate-400">
                Found {run.counts.found ?? 0} • Shortlisted {run.counts.shortlisted ?? 0} • Drafts{" "}
                {run.counts.drafts ?? 0} • Sent {run.counts.sent ?? 0}
              </p>
            </button>
          ))}
        </div>

        <div className="lg:col-span-2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-4">
          {!detailQuery.data ? (
            <p className="text-sm text-slate-500">Select a run to view its report and events.</p>
          ) : (
            <>
              <div className="flex items-center justify-between">
                <h3 className="font-semibold">Run #{detailQuery.data.id} Report</h3>
                <button
                  type="button"
                  onClick={() =>
                    handleDownloadReport(detailQuery.data!.id, detailQuery.data!.report_md)
                  }
                  className="rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-1 text-xs font-medium"
                >
                  Download Report (.md)
                </button>
              </div>
              <pre className="whitespace-pre-wrap font-sans text-xs bg-slate-50 dark:bg-slate-950 p-4 rounded-lg max-h-80 overflow-y-auto">
                {detailQuery.data.report_md || "No report generated."}
              </pre>
              <div>
                <h4 className="text-xs font-semibold uppercase text-slate-500 mb-2">
                  Run Events ({detailQuery.data.events.length})
                </h4>
                <div className="space-y-1 max-h-60 overflow-y-auto text-xs font-mono">
                  {detailQuery.data.events.map((ev) => (
                    <div key={ev.id} className="border-b border-slate-100 dark:border-slate-800 py-1">
                      <span className="text-slate-400">[{ev.phase}]</span>{" "}
                      <span className="font-semibold">{ev.level}</span>: {ev.message}
                    </div>
                  ))}
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
