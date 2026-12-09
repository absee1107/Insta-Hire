import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { DataTable } from "../components/DataTable";
import { FitScoreBar } from "../components/FitScoreBar";
import { StatusBadge } from "../components/StatusBadge";
import type { ApplicationListItem } from "../types/api";

export function Applications() {
  const [statusFilter, setStatusFilter] = useState("");
  const appsQuery = useQuery({
    queryKey: ["applications", statusFilter],
    queryFn: () => api.listApplications({ status: statusFilter || undefined, size: 50 }),
  });

  const columns = useMemo<ColumnDef<ApplicationListItem, unknown>[]>(
    () => [
      {
        accessorKey: "company_name",
        header: "Company",
        cell: ({ row }) => (
          <Link
            to={`/applications/${row.original.id}`}
            className="font-semibold text-brand-600 dark:text-brand-500 hover:underline"
          >
            {row.original.company_name}
          </Link>
        ),
      },
      { accessorKey: "job_title", header: "Role" },
      {
        accessorKey: "fit_score",
        header: "Score",
        cell: ({ row }) => <FitScoreBar score={row.original.fit_score} />,
      },
      {
        accessorKey: "contact_email",
        header: "Contact",
        cell: ({ row }) => (
          <div className="space-y-1">
            <p className="text-xs">{row.original.contact_email || "Portal apply only"}</p>
            {row.original.contact_confidence && (
              <StatusBadge value={row.original.contact_confidence} />
            )}
          </div>
        ),
      },
      {
        accessorKey: "email_status",
        header: "Email",
        cell: ({ row }) => <StatusBadge value={row.original.email_status ?? "NONE"} />,
      },
      {
        accessorKey: "status",
        header: "App Status",
        cell: ({ row }) => <StatusBadge value={row.original.status} />,
      },
    ],
    []
  );

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-2xl font-bold tracking-tight">Applications</h2>
          <p className="text-sm text-slate-500">All shortlisted roles, bundles, and statuses.</p>
        </div>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          aria-label="Filter application status"
          className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-sm"
        >
          <option value="">All Statuses</option>
          {["DRAFTED", "APPLIED", "RESPONDED", "INTERVIEW", "REJECTED", "OFFER", "CLOSED"].map(
            (s) => (
              <option key={s} value={s}>
                {s}
              </option>
            )
          )}
        </select>
      </div>

      {appsQuery.isLoading ? (
        <p className="text-sm text-slate-500">Loading applications...</p>
      ) : (
        <DataTable
          data={appsQuery.data?.items ?? []}
          columns={columns}
          emptyMessage="No applications prepared yet."
        />
      )}
    </div>
  );
}
