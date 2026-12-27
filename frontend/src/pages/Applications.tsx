import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { CheckCircle2, ExternalLink, FileSpreadsheet, Kanban, RefreshCw, Table2 } from "lucide-react";
import { Link } from "react-router-dom";
import { api, downloadProtectedFile } from "../api/client";
import { DataTable } from "../components/DataTable";
import { EmptyState } from "../components/EmptyState";
import { FitScoreBar } from "../components/FitScoreBar";
import { MatchRing } from "../components/MatchRing";
import { StatusBadge } from "../components/StatusBadge";
import { useToast } from "../hooks/useToast";
import type { ApplicationListItem } from "../types/api";

const KANBAN_COLUMNS = [
  {
    key: "DRAFTED",
    label: "Drafts Ready",
    accent: "border-t-[#FDCB6E]",
    emptyVariant: "congrats" as const,
    emptyTitle: "Congratulations! Queue Clear",
    emptyDesc: "No pending drafts right now. Trigger a run when ready.",
  },
  {
    key: "APPLIED",
    label: "Applied",
    accent: "border-t-[#00CEC9]",
    emptyVariant: "searching" as const,
    emptyTitle: "No sent applications yet",
    emptyDesc: "Approve a draft from Approval Queue to send or mark Applied.",
  },
  {
    key: "RESPONDED",
    label: "Responded",
    accent: "border-t-[#A29BFE]",
    emptyVariant: "coach" as const,
    emptyTitle: "Awaiting recruiter replies",
    emptyDesc: "Inbox sync automatically moves replies here.",
  },
  {
    key: "INTERVIEW",
    label: "Interviewing",
    accent: "border-t-[#6C5CE7]",
    emptyVariant: "coach" as const,
    emptyTitle: "No interviews scheduled yet",
    emptyDesc: "Practice role questions in Interview Coach while you wait.",
  },
  {
    key: "OUTCOME",
    label: "Offers & Closed",
    accent: "border-t-[#55EFC4]",
    emptyVariant: "congrats" as const,
    emptyTitle: "Offers & Outcomes",
    emptyDesc: "Final offers, rejections, and closed applications appear here.",
  },
];

function columnMatchesStatus(colKey: string, status: string): boolean {
  if (colKey === "OUTCOME") {
    return status === "OFFER" || status === "REJECTED" || status === "CLOSED";
  }
  return status === colKey;
}

export function Applications() {
  const queryClient = useQueryClient();
  const { pushToast } = useToast();
  const [statusFilter, setStatusFilter] = useState("");
  const [viewMode, setViewMode] = useState<"kanban" | "table">("kanban");
  const [mobileColumn, setMobileColumn] = useState("DRAFTED");

  const appsQuery = useQuery({
    queryKey: ["applications", statusFilter],
    queryFn: () => api.listApplications({ status: statusFilter || undefined, size: 50 }),
  });

  const syncSentMutation = useMutation({
    mutationFn: api.syncOutlookSent,
    onSuccess: (res) => {
      pushToast(`Synced ${res.matched_sent} sent draft(s) from Outlook Sent Items.`, "success");
      void queryClient.invalidateQueries({ queryKey: ["applications"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const openOutlookMutation = useMutation({
    mutationFn: (id: number) => api.openOutlookDraft(id),
    onSuccess: (res) => {
      pushToast(
        res.opened ? "Opened draft in Outlook." : res.error || "Outlook draft opened/unavailable.",
        res.opened ? "success" : "info"
      );
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const markSentMutation = useMutation({
    mutationFn: (id: number) => api.markApplicationSent(id),
    onSuccess: () => {
      pushToast("Application marked Sent & synced to Master Excel.", "success");
      void queryClient.invalidateQueries({ queryKey: ["applications"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const columns = useMemo<ColumnDef<ApplicationListItem, unknown>[]>(
    () => [
      {
        accessorKey: "company_name",
        header: "Company",
        cell: ({ row }) => (
          <Link
            to={`/applications/${row.original.id}`}
            className="font-semibold text-[#6C5CE7] hover:underline"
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
        accessorKey: "workflow_stage",
        header: "Workflow",
        cell: ({ row }) => (
          <StatusBadge value={row.original.workflow_stage || row.original.email_status || "Discovered"} />
        ),
      },
      {
        accessorKey: "status",
        header: "App Status",
        cell: ({ row }) => <StatusBadge value={row.original.status} />,
      },
    ],
    []
  );

  const items = appsQuery.data?.items ?? [];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-2xl font-bold tracking-tight text-[#2D3436] dark:text-white">
            Application Tracker
          </h2>
          <p className="text-sm text-[#636E72]">
            Visual Kanban stages, tailored bundles, and contact statuses.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() =>
              void downloadProtectedFile("/exports/tracker.xlsx", "Tracker.xlsx")
                .then(() => pushToast("Downloaded Tracker.xlsx", "success"))
                .catch(() => pushToast("Excel export failed. Check API key in Settings.", "error"))
            }
            className="inline-flex items-center gap-1.5 rounded-full bg-[#00B894] hover:bg-[#00A383] text-white px-3 py-1.5 text-xs font-semibold shadow-soft transition"
          >
            <FileSpreadsheet className="h-3.5 w-3.5" />
            <span>Download Excel</span>
          </button>
          <button
            type="button"
            onClick={() =>
              void downloadProtectedFile("/exports/master-tracker.xlsx", "Job_Master_Tracker.xlsx")
                .then(() => pushToast("Synced & downloaded Job_Master_Tracker.xlsx", "success"))
                .catch(() => pushToast("Master Excel sync failed. Check API key in Settings.", "error"))
            }
            className="inline-flex items-center gap-1.5 rounded-full border border-[#00B894]/50 text-[#007B5E] dark:text-[#55EFC4] px-3 py-1.5 text-xs font-semibold hover:bg-[#55EFC4]/15 transition"
          >
            <FileSpreadsheet className="h-3.5 w-3.5" />
            <span>Master Excel Log</span>
          </button>
          <button
            type="button"
            onClick={() => syncSentMutation.mutate()}
            disabled={syncSentMutation.isPending}
            className="inline-flex items-center gap-1.5 rounded-full border border-[#6C5CE7]/40 text-[#6C5CE7] px-3 py-1.5 text-xs font-semibold hover:bg-[#F3F0FF]"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            <span>Sync Outlook Sent</span>
          </button>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            aria-label="Filter application status"
            className="rounded-xl border border-[#E2E8F0] dark:border-slate-700 bg-white dark:bg-[#171525] px-3 py-2 text-xs font-medium"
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

          <div className="inline-flex rounded-full bg-white dark:bg-[#171525] p-1 border border-[#A29BFE]/30 shadow-soft">
            <button
              type="button"
              onClick={() => setViewMode("kanban")}
              className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-semibold transition ${
                viewMode === "kanban" ? "bg-[#6C5CE7] text-white shadow-purple" : "text-[#636E72]"
              }`}
            >
              <Kanban className="h-3.5 w-3.5" />
              <span>Board</span>
            </button>
            <button
              type="button"
              onClick={() => setViewMode("table")}
              className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-semibold transition ${
                viewMode === "table" ? "bg-[#6C5CE7] text-white shadow-purple" : "text-[#636E72]"
              }`}
            >
              <Table2 className="h-3.5 w-3.5" />
              <span>Table</span>
            </button>
          </div>
        </div>
      </div>

      {appsQuery.isLoading ? (
        <p className="text-sm text-[#636E72]">Loading applications...</p>
      ) : viewMode === "table" ? (
        <DataTable
          data={items}
          columns={columns}
          emptyMessage="No applications prepared yet."
        />
      ) : (
        <>
          {/* Mobile Swipeable Column Tabs */}
          <div className="flex lg:hidden gap-2 overflow-x-auto pb-1">
            {KANBAN_COLUMNS.map((col) => {
              const count = items.filter((a) => columnMatchesStatus(col.key, a.status)).length;
              return (
                <button
                  key={col.key}
                  type="button"
                  onClick={() => setMobileColumn(col.key)}
                  className={`shrink-0 rounded-full px-3.5 py-1.5 text-xs font-semibold transition ${
                    mobileColumn === col.key
                      ? "bg-[#6C5CE7] text-white shadow-purple"
                      : "bg-white dark:bg-[#171525] text-[#636E72] border border-[#A29BFE]/25"
                  }`}
                >
                  {col.label} ({count})
                </button>
              );
            })}
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-5 gap-4 items-start">
            {KANBAN_COLUMNS.map((col) => {
              const colItems = items.filter((a) => columnMatchesStatus(col.key, a.status));
              const hiddenOnMobile = mobileColumn !== col.key ? "hidden lg:flex" : "flex";
              return (
                <section
                  key={col.key}
                  className={`${hiddenOnMobile} flex-col gap-3 jobspot-card border-t-4 ${col.accent} p-3.5 lg:max-h-[calc(100vh-210px)]`}
                >
                  <div className="flex items-center justify-between shrink-0 pb-1 border-b border-slate-100 dark:border-slate-800">
                    <h3 className="text-xs font-bold uppercase tracking-wide text-[#2D3436] dark:text-white">
                      {col.label}
                    </h3>
                    <span className="h-5 min-w-[20px] px-1.5 rounded-full bg-[#F3F0FF] dark:bg-[#29234A] text-[#40189D] dark:text-[#A29BFE] text-[11px] font-bold flex items-center justify-center">
                      {colItems.length}
                    </span>
                  </div>

                  {colItems.length === 0 ? (
                    <EmptyState
                      compact
                      variant={col.emptyVariant}
                      title={col.emptyTitle}
                      description={col.emptyDesc}
                    />
                  ) : (
                    <div className="space-y-2.5 overflow-y-auto pr-1 min-h-0 flex-1">
                      {colItems.map((app) => (
                        <div
                          key={app.id}
                          className="rounded-xl border border-[#A29BFE]/25 bg-[#F3F0FF]/40 dark:bg-[#221E38] p-3 hover:shadow-purple transition space-y-2"
                        >
                          <Link to={`/applications/${app.id}`} className="block space-y-2">
                            <div className="flex items-start justify-between gap-2">
                              <div className="min-w-0">
                                <p className="font-semibold text-xs text-[#2D3436] dark:text-white truncate">
                                  {app.company_name}
                                </p>
                                <p className="text-[11px] text-[#636E72] dark:text-slate-400 truncate">
                                  {app.job_title}
                                </p>
                              </div>
                              <MatchRing score={app.fit_score} size={36} />
                            </div>
                            <div className="flex flex-wrap items-center justify-between gap-1">
                              <StatusBadge value={app.workflow_stage || app.status} />
                            </div>
                          </Link>
                          {app.email_status !== "SENT" && (
                            <div className="flex items-center gap-1.5 pt-1 border-t border-[#A29BFE]/15">
                              <button
                                type="button"
                                onClick={() => openOutlookMutation.mutate(app.id)}
                                className="flex-1 inline-flex items-center justify-center gap-1 rounded-full border border-[#6C5CE7]/40 text-[#6C5CE7] px-2 py-1 text-[10px] font-semibold hover:bg-white dark:hover:bg-[#171525]"
                              >
                                <ExternalLink className="h-3 w-3" />
                                <span>Open Draft</span>
                              </button>
                              <button
                                type="button"
                                onClick={() => markSentMutation.mutate(app.id)}
                                className="inline-flex items-center justify-center gap-1 rounded-full bg-[#00B894]/15 text-[#007B5E] dark:text-[#55EFC4] px-2 py-1 text-[10px] font-semibold"
                              >
                                <CheckCircle2 className="h-3 w-3" />
                                <span>Sent</span>
                              </button>
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </section>
              );
            })}
          </div>
        </>
      )}
    </div>
  );
}
