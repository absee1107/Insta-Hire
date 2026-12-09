import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Play, AlertTriangle } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../api/client";
import { FitScoreBar } from "../components/FitScoreBar";
import { StatusBadge } from "../components/StatusBadge";
import { useToast } from "../hooks/useToast";
import { formatIstTimestamp } from "../lib/format";

export function Dashboard() {
  const queryClient = useQueryClient();
  const { pushToast } = useToast();

  const statsQuery = useQuery({
    queryKey: ["dashboard-stats"],
    queryFn: api.dashboardStats,
  });

  const runMutation = useMutation({
    mutationFn: () => api.triggerRun(),
    onSuccess: (run) => {
      pushToast(`Run #${run.id} finished (${run.status})`, "success");
      void queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
      void queryClient.invalidateQueries({ queryKey: ["runs"] });
      void queryClient.invalidateQueries({ queryKey: ["jobs"] });
      void queryClient.invalidateQueries({ queryKey: ["applications"] });
    },
    onError: (err: Error) => {
      pushToast(`Run failed: ${err.message}`, "error");
    },
  });

  if (statsQuery.isLoading) {
    return <p className="text-sm text-slate-500">Loading dashboard metrics...</p>;
  }
  if (statsQuery.isError) {
    return (
      <div className="rounded-lg border border-red-200 bg-red-50 dark:bg-red-950/30 p-4 text-sm text-red-700 dark:text-red-300">
        Could not load dashboard metrics. Ensure backend is running and X-API-Key is set.
      </div>
    );
  }

  const data = statsQuery.data!;
  const kpiCards = [
    { label: "Jobs Found", value: data.kpis.found ?? 0 },
    { label: "Shortlisted", value: data.kpis.shortlisted ?? 0 },
    { label: "Drafts Queued", value: data.kpis.drafts ?? 0 },
    { label: "Emails Sent", value: data.kpis.sent ?? 0 },
    { label: "Unread Replies", value: data.kpis.replies ?? 0 },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold tracking-tight">Dashboard</h2>
          <p className="text-sm text-slate-500">
            {data.latest_run
              ? `Latest run #${data.latest_run.id} (${data.latest_run.status}) • ${formatIstTimestamp(
                  data.latest_run.started_at
                )}`
              : "No runs executed yet."}
          </p>
        </div>
        <button
          type="button"
          onClick={() => runMutation.mutate()}
          disabled={runMutation.isPending}
          className="inline-flex items-center gap-2 rounded-lg bg-brand-600 hover:bg-brand-700 disabled:opacity-60 text-white px-4 py-2 text-sm font-semibold"
        >
          <Play className="h-4 w-4" />
          <span>{runMutation.isPending ? "Running..." : "Run Pipeline Now"}</span>
        </button>
      </div>

      {data.urgent_replies.length > 0 && (
        <div className="rounded-lg border border-amber-300 bg-amber-50 dark:bg-amber-950/40 dark:border-amber-800 p-4 space-y-2">
          <div className="flex items-center gap-2 font-semibold text-amber-900 dark:text-amber-200 text-sm">
            <AlertTriangle className="h-4 w-4" />
            <span>URGENT: {data.urgent_replies.length} recruiter reply(s) need attention</span>
          </div>
          <ul className="space-y-1 text-sm">
            {data.urgent_replies.map((rep) => (
              <li key={rep.id} className="flex items-center justify-between gap-2">
                <span>
                  <strong>{rep.company}</strong> ({rep.title}) — {rep.summary}
                </span>
                <Link
                  to="/replies"
                  className="text-brand-600 dark:text-brand-500 font-medium hover:underline"
                >
                  Review draft
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4">
        {kpiCards.map((card) => (
          <div
            key={card.label}
            className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4"
          >
            <p className="text-xs font-medium text-slate-500 uppercase">{card.label}</p>
            <p className="mt-1 text-2xl font-bold tabular-nums">{card.value}</p>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
          <h3 className="text-sm font-semibold mb-3">Application Funnel</h3>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.funnel}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                <XAxis dataKey="stage" fontSize={12} />
                <YAxis allowDecimals={false} fontSize={12} />
                <Tooltip />
                <Bar dataKey="count" fill="#2563eb" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>

        <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
          <h3 className="text-sm font-semibold mb-3">Fit Score Distribution</h3>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.score_distribution}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                <XAxis dataKey="bucket" fontSize={12} />
                <YAxis allowDecimals={false} fontSize={12} />
                <Tooltip />
                <Bar dataKey="count" fill="#10b981" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>
      </div>

      <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
        <h3 className="text-sm font-semibold mb-3">Top 5 Jobs by Fit Score</h3>
        {data.top_jobs.length === 0 ? (
          <p className="text-sm text-slate-500">No scored jobs yet.</p>
        ) : (
          <div className="divide-y divide-slate-100 dark:divide-slate-800">
            {data.top_jobs.map((job) => (
              <div key={job.id} className="py-3 flex flex-wrap items-center justify-between gap-3">
                <div>
                  <p className="font-medium text-sm">
                    {job.title} — <span className="text-slate-500">{job.company}</span>
                  </p>
                  <p className="text-xs text-slate-500">{job.location}</p>
                </div>
                <div className="flex items-center gap-3">
                  <FitScoreBar score={job.fit_score} />
                  <StatusBadge value={job.status} />
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
