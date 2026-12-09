import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { X } from "lucide-react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { DataTable } from "../components/DataTable";
import { FitScoreBar } from "../components/FitScoreBar";
import { StatusBadge } from "../components/StatusBadge";
import type { JobListItem } from "../types/api";

export function Jobs() {
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [minScore, setMinScore] = useState("");
  const [selectedJobId, setSelectedJobId] = useState<number | null>(null);

  const jobsQuery = useQuery({
    queryKey: ["jobs", search, statusFilter, minScore],
    queryFn: () =>
      api.listJobs({
        q: search,
        status: statusFilter || undefined,
        min_score: minScore ? Number(minScore) : undefined,
        size: 50,
      }),
  });

  const detailQuery = useQuery({
    queryKey: ["job-detail", selectedJobId],
    queryFn: () => api.getJob(selectedJobId!),
    enabled: selectedJobId !== null,
  });

  const columns = useMemo<ColumnDef<JobListItem, unknown>[]>(
    () => [
      {
        accessorKey: "fit_score",
        header: "Fit Score",
        cell: ({ row }) => <FitScoreBar score={row.original.fit_score} />,
      },
      {
        accessorKey: "company_name",
        header: "Company",
        cell: ({ row }) => <span className="font-medium">{row.original.company_name}</span>,
      },
      {
        accessorKey: "title",
        header: "Role",
        cell: ({ row }) => (
          <button
            type="button"
            onClick={() => setSelectedJobId(row.original.id)}
            className="text-left text-brand-600 dark:text-brand-500 hover:underline font-medium"
          >
            {row.original.title}
          </button>
        ),
      },
      { accessorKey: "location", header: "Location" },
      { accessorKey: "source_portal", header: "Source" },
      {
        accessorKey: "status",
        header: "Status",
        cell: ({ row }) => <StatusBadge value={row.original.status} />,
      },
      {
        id: "actions",
        header: "Application",
        cell: ({ row }) =>
          row.original.application_id ? (
            <Link
              to={`/applications/${row.original.application_id}`}
              className="text-xs font-semibold text-brand-600 hover:underline"
            >
              Open Bundle
            </Link>
          ) : (
            <span className="text-xs text-slate-400">—</span>
          ),
      },
    ],
    []
  );

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-2xl font-bold tracking-tight">Jobs</h2>
        <p className="text-sm text-slate-500">Discovered Indian roles, fit scores, and JDs.</p>
      </div>

      <div className="flex flex-wrap gap-3">
        <input
          type="search"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search company, role, location..."
          aria-label="Search jobs"
          className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-sm min-w-[240px]"
        />
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          aria-label="Filter by status"
          className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-sm"
        >
          <option value="">All Statuses</option>
          <option value="SHORTLISTED">SHORTLISTED</option>
          <option value="SKIPPED">SKIPPED</option>
          <option value="NEW">NEW</option>
        </select>
        <input
          type="number"
          min={0}
          max={100}
          value={minScore}
          onChange={(e) => setMinScore(e.target.value)}
          placeholder="Min score"
          aria-label="Minimum fit score"
          className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-sm w-32"
        />
      </div>

      {jobsQuery.isLoading ? (
        <p className="text-sm text-slate-500">Loading jobs...</p>
      ) : (
        <DataTable
          data={jobsQuery.data?.items ?? []}
          columns={columns}
          emptyMessage="No jobs discovered yet. Upload a resume and run the pipeline."
        />
      )}

      {selectedJobId !== null && (
        <aside
          aria-label="Job Description Drawer"
          className="fixed inset-y-0 right-0 z-40 w-full max-w-xl bg-white dark:bg-slate-900 border-l border-slate-200 dark:border-slate-800 shadow-2xl p-6 overflow-y-auto space-y-4"
        >
          <div className="flex items-start justify-between gap-4">
            <div>
              <h3 className="text-lg font-bold">{detailQuery.data?.title ?? "Loading..."}</h3>
              <p className="text-sm text-slate-500">
                {detailQuery.data?.company_name} • {detailQuery.data?.location}
              </p>
            </div>
            <button
              type="button"
              onClick={() => setSelectedJobId(null)}
              aria-label="Close JD drawer"
              className="p-1.5 rounded-md hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              <X className="h-5 w-5" />
            </button>
          </div>

          {detailQuery.data?.score && (
            <div className="rounded-lg bg-slate-50 dark:bg-slate-800/60 p-3 text-xs space-y-1">
              <p className="font-semibold">
                Score: {detailQuery.data.score.total}/100 ({detailQuery.data.score.decision})
              </p>
              <p>Matched: {detailQuery.data.score.matched.join(", ") || "None"}</p>
              <p>Gaps: {detailQuery.data.score.gaps.join(", ") || "None"}</p>
              <p className="text-slate-500">{detailQuery.data.score.reason}</p>
            </div>
          )}

          <div className="space-y-1">
            <h4 className="text-xs font-semibold uppercase text-slate-500">Full Job Description</h4>
            <pre className="whitespace-pre-wrap font-sans text-sm text-slate-700 dark:text-slate-300">
              {detailQuery.data?.jd_text}
            </pre>
          </div>
        </aside>
      )}
    </div>
  );
}
