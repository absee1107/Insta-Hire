import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import {
  ArrowLeft,
  Bookmark,
  BookOpen,
  FileText,
  LayoutGrid,
  Mail,
  MailPlus,
  Mic,
  Plus,
  Table2,
  Trash2,
  X,
} from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import { DataTable } from "../components/DataTable";
import { EmptyState } from "../components/EmptyState";
import { FitScoreBar } from "../components/FitScoreBar";
import { JobCard } from "../components/JobCard";
import { MatchRing } from "../components/MatchRing";
import { StatusBadge } from "../components/StatusBadge";
import { useToast } from "../hooks/useToast";
import type { JobListItem } from "../types/api";

export function Jobs() {
  const [searchParams] = useSearchParams();
  const initialJobId = Number(searchParams.get("jobId"));
  const queryClient = useQueryClient();
  const { pushToast } = useToast();

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [minScore, setMinScore] = useState("");
  const [viewMode, setViewMode] = useState<"cards" | "table">("cards");
  const [selectedJobId, setSelectedJobId] = useState<number | null>(
    Number.isFinite(initialJobId) && initialJobId > 0 ? initialJobId : null
  );
  const [bookmarkedIds, setBookmarkedIds] = useState<number[]>([]);
  const [fabOpen, setFabOpen] = useState(false);
  const [manualEmail, setManualEmail] = useState("");

  useEffect(() => {
    setFabOpen(false);
    setManualEmail("");
  }, [selectedJobId]);

  const draftInOutlookMutation = useMutation({
    mutationFn: () => api.createJobOutlookDraft(selectedJobId!, manualEmail.trim() || undefined),
    onSuccess: (res) => {
      setManualEmail("");
      pushToast(
        res.opened_in_outlook ? "Outlook Draft Opened. Please review and send." : res.message,
        res.opened_in_outlook ? "success" : "info"
      );
      void queryClient.invalidateQueries({ queryKey: ["jobs"] });
      void queryClient.invalidateQueries({ queryKey: ["job-detail", selectedJobId] });
      void queryClient.invalidateQueries({ queryKey: ["applications"] });
    },
    onError: (err: Error) => {
      pushToast(`Error: ${err.message}`, "error");
    },
  });

  const discardDraftMutation = useMutation({
    mutationFn: () => api.discardJobDraft(selectedJobId!),
    onSuccess: () => {
      pushToast("Draft discarded; reset to Ready_For_Draft.", "info");
      void queryClient.invalidateQueries({ queryKey: ["jobs"] });
      void queryClient.invalidateQueries({ queryKey: ["job-detail", selectedJobId] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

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
        accessorKey: "ats_score",
        header: "ATS / Var",
        cell: ({ row }) =>
          row.original.ats_score !== null && row.original.ats_score !== undefined ? (
            <span className="text-xs font-medium">
              {row.original.ats_score} ({row.original.resume_variant ?? "—"})
            </span>
          ) : (
            <span className="text-xs text-slate-400">—</span>
          ),
      },
      {
        accessorKey: "benchmark_p50",
        header: "P50 (LPA)",
        cell: ({ row }) =>
          row.original.benchmark_p50 ? (
            <span className="text-xs font-medium">{row.original.benchmark_p50}</span>
          ) : (
            <span className="text-xs text-slate-400">—</span>
          ),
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
            className="text-left text-[#6C5CE7] hover:underline font-semibold"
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
        cell: ({ row }) => (
          <div className="flex flex-wrap gap-1">
            <StatusBadge value={row.original.status} />
            {row.original.outcome && <StatusBadge value={row.original.outcome} />}
          </div>
        ),
      },
      {
        id: "actions",
        header: "Application",
        cell: ({ row }) =>
          row.original.application_id ? (
            <Link
              to={`/applications/${row.original.application_id}`}
              className="text-xs font-semibold text-[#6C5CE7] hover:underline"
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

  const toggleBookmark = (id: number) => {
    setBookmarkedIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    );
  };

  const jobs = jobsQuery.data?.items ?? [];
  const selectedRow = jobs.find((j) => j.id === selectedJobId);
  const isBookmarked = selectedJobId !== null && bookmarkedIds.includes(selectedJobId);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-2xl font-bold tracking-tight text-[#2D3436] dark:text-white">Jobs</h2>
          <p className="text-sm text-[#636E72]">
            Discovered Indian roles, Match Rings, ATS scores, and interactive JD workspace.
          </p>
        </div>

        <div className="inline-flex rounded-full bg-white dark:bg-[#171525] p-1 border border-[#A29BFE]/30 shadow-soft">
          <button
            type="button"
            onClick={() => setViewMode("cards")}
            className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-semibold transition ${
              viewMode === "cards"
                ? "bg-[#6C5CE7] text-white shadow-purple"
                : "text-[#636E72]"
            }`}
          >
            <LayoutGrid className="h-3.5 w-3.5" />
            <span>Cards</span>
          </button>
          <button
            type="button"
            onClick={() => setViewMode("table")}
            className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-semibold transition ${
              viewMode === "table"
                ? "bg-[#6C5CE7] text-white shadow-purple"
                : "text-[#636E72]"
            }`}
          >
            <Table2 className="h-3.5 w-3.5" />
            <span>Table</span>
          </button>
        </div>
      </div>

      <div className="flex flex-wrap gap-3">
        <input
          type="search"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search company, role, location..."
          aria-label="Search jobs"
          className="rounded-xl border border-[#E2E8F0] dark:border-slate-700 bg-white dark:bg-[#171525] px-3.5 py-2 text-sm min-w-[240px] focus:outline-none focus:border-[#6C5CE7]"
        />
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          aria-label="Filter by status"
          className="rounded-xl border border-[#E2E8F0] dark:border-slate-700 bg-white dark:bg-[#171525] px-3.5 py-2 text-sm focus:outline-none focus:border-[#6C5CE7]"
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
          className="rounded-xl border border-[#E2E8F0] dark:border-slate-700 bg-white dark:bg-[#171525] px-3.5 py-2 text-sm w-32 focus:outline-none focus:border-[#6C5CE7]"
        />
      </div>

      {jobsQuery.isLoading ? (
        <p className="text-sm text-[#636E72]">Loading jobs...</p>
      ) : jobs.length === 0 ? (
        <EmptyState
          variant="searching"
          title="No jobs discovered yet"
          description="Your agent is ready to search. Upload an active resume in Resumes and trigger a pipeline run from the Dashboard."
          action={
            <Link
              to="/"
              className="rounded-full bg-[#6C5CE7] text-white px-5 py-2 text-xs font-semibold shadow-purple"
            >
              Go to Dashboard
            </Link>
          }
        />
      ) : viewMode === "cards" ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {jobs.map((job) => (
            <JobCard key={job.id} job={job} onViewDetails={(id) => setSelectedJobId(id)} />
          ))}
        </div>
      ) : (
        <DataTable
          data={jobs}
          columns={columns}
          emptyMessage="No jobs discovered yet. Upload a resume and run the pipeline."
        />
      )}

      {/* JD Details Drawer + FAB Bottom Sheet */}
      {selectedJobId !== null && (
        <aside
          aria-label="Job Description Drawer"
          className="fixed inset-y-0 right-0 z-40 w-full max-w-xl bg-white dark:bg-[#171525] border-l border-[#A29BFE]/30 shadow-2xl p-6 pb-24 overflow-y-auto space-y-5"
        >
          <div className="flex items-start justify-between gap-3 border-b border-slate-100 dark:border-slate-800 pb-4">
            <div className="flex items-start gap-3">
              <button
                type="button"
                onClick={() => setSelectedJobId(null)}
                aria-label="Back to jobs"
                className="mt-0.5 p-2 rounded-full bg-[#F3F0FF] dark:bg-[#29234A] text-[#6C5CE7]"
              >
                <ArrowLeft className="h-4 w-4" />
              </button>
              <div>
                <h3 className="text-lg font-bold text-[#2D3436] dark:text-white">
                  {detailQuery.data?.title ?? "Loading..."}
                </h3>
                <p className="text-xs text-[#636E72]">
                  {detailQuery.data?.company_name} • {detailQuery.data?.location}
                </p>
                {detailQuery.data?.source_job_url && (
                  <a
                    href={detailQuery.data.source_job_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-block text-[11px] font-semibold text-[#6C5CE7] hover:underline mt-0.5"
                  >
                    Open Original Posting ({detailQuery.data.source_portal}) ↗
                  </a>
                )}
              </div>
            </div>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => toggleBookmark(selectedJobId)}
                aria-label="Bookmark job"
                className={`p-2 rounded-full transition ${
                  isBookmarked
                    ? "bg-[#6C5CE7] text-white"
                    : "hover:bg-[#F3F0FF] text-[#636E72]"
                }`}
              >
                <Bookmark className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={() => setSelectedJobId(null)}
                aria-label="Close JD drawer"
                className="p-2 rounded-full hover:bg-[#F3F0FF] dark:hover:bg-[#29234A]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          </div>

          {detailQuery.data?.score && (
            <div className="rounded-2xl bg-[#F3F0FF]/80 dark:bg-[#221E38] p-4 space-y-3">
              <div className="flex items-center justify-between gap-3">
                <div>
                  <p className="text-xs font-bold text-[#6C5CE7] uppercase">Fit Assessment</p>
                  <p className="text-xs text-[#636E72] dark:text-slate-300 mt-0.5">
                    {detailQuery.data.score.reason}
                  </p>
                </div>
                <MatchRing score={detailQuery.data.score.total} size={52} />
              </div>

              <div className="space-y-1.5">
                <p className="text-[11px] font-semibold uppercase text-[#636E72]">
                  Required &amp; Matched Skills
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {detailQuery.data.score.matched.map((sk) => (
                    <span
                      key={sk}
                      className="px-3 py-1 rounded-full text-xs font-semibold bg-[#55EFC4]/30 text-[#007B5E] dark:text-[#55EFC4]"
                    >
                      ✓ {sk}
                    </span>
                  ))}
                  {detailQuery.data.score.gaps.map((gap) => (
                    <span
                      key={gap}
                      className="px-3 py-1 rounded-full text-xs font-semibold bg-[#FF7675]/20 text-[#C0392B] dark:text-[#FF7675]"
                    >
                      Gap: {gap}
                    </span>
                  ))}
                </div>
              </div>
            </div>
          )}

          <details open className="rounded-2xl border border-slate-200 dark:border-slate-800 p-4 space-y-2">
            <summary className="cursor-pointer text-xs font-bold uppercase text-[#6C5CE7]">
              Full Job Description
            </summary>
            <pre className="whitespace-pre-wrap font-sans text-[15px] leading-[1.65] text-[#2D3436] dark:text-slate-200 pt-2">
              {detailQuery.data?.jd_text}
            </pre>
          </details>

          {/* Task 24 Quick Outlook Draft Guardrail Bar */}
          <div className="rounded-2xl border border-[#A29BFE]/35 bg-[#F3F0FF]/60 dark:bg-[#221E38] p-4 space-y-2.5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold text-[#6C5CE7] uppercase">One-Click Outlook Draft</span>
              {detailQuery.data?.workflow_stage && (
                <StatusBadge value={detailQuery.data.workflow_stage} />
              )}
            </div>
            <p className="text-xs text-[#636E72] dark:text-slate-300">
              Recipient: <strong>{detailQuery.data?.recruiter_email || "Missing (enter manually below)"}</strong>
            </p>
            {detailQuery.data?.recruiter_email && (
              <p className="text-xs text-[#636E72] dark:text-slate-300">
                Email trace:{" "}
                {detailQuery.data.source_email_url ? (
                  <a
                    href={detailQuery.data.source_email_url}
                    target="_blank"
                    rel="noreferrer"
                    className="font-semibold text-[#6C5CE7] hover:underline"
                  >
                    {detailQuery.data.email_source} source ({detailQuery.data.email_confidence})
                  </a>
                ) : (
                  <span>{detailQuery.data.email_source || "Needs_Manual_Email"}</span>
                )}
              </p>
            )}
            <div className="flex flex-wrap gap-2">
              <input
                type="email"
                value={manualEmail}
                onChange={(e) => setManualEmail(e.target.value)}
                placeholder={detailQuery.data?.recruiter_email || "Enter HR email if missing..."}
                className="flex-1 min-w-[200px] rounded-xl bg-white dark:bg-[#171525] border border-[#E2E8F0] dark:border-slate-700 px-3 py-1.5 text-xs"
              />
              <button
                type="button"
                disabled={draftInOutlookMutation.isPending}
                onClick={() => draftInOutlookMutation.mutate()}
                className="inline-flex items-center gap-1.5 rounded-full bg-[#6C5CE7] hover:bg-[#5A4BCC] text-white px-4 py-1.5 text-xs font-semibold shadow-purple"
              >
                <MailPlus className="h-3.5 w-3.5" />
                <span>{draftInOutlookMutation.isPending ? "Generating Draft..." : "Draft in Outlook"}</span>
              </button>
              {detailQuery.data?.workflow_stage === "Draft_Popup_Opened" && (
                <button
                  type="button"
                  onClick={() => discardDraftMutation.mutate()}
                  className="inline-flex items-center gap-1 rounded-full border border-[#FF7675]/50 text-[#C0392B] px-3 py-1.5 text-xs font-semibold"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                  <span>Discard Draft</span>
                </button>
              )}
            </div>
          </div>

          {/* FAB Action Bottom Sheet */}
          {fabOpen && (
            <div className="fixed bottom-20 right-6 z-50 w-72 rounded-2xl bg-white dark:bg-[#1E1B33] border border-[#A29BFE]/40 shadow-purple-lg p-3 space-y-1.5">
              <p className="px-2 py-1 text-[11px] font-bold uppercase text-[#6C5CE7]">
                JobPilot Quick Actions
              </p>
              {selectedRow?.application_id ? (
                <>
                  <Link
                    to={`/applications/${selectedRow.application_id}`}
                    className="flex items-center gap-2.5 rounded-xl px-3 py-2 text-xs font-semibold hover:bg-[#F3F0FF] dark:hover:bg-[#29234A]"
                  >
                    <FileText className="h-4 w-4 text-[#6C5CE7]" />
                    <span>Open Tailored Resume</span>
                  </Link>
                  <Link
                    to={`/applications/${selectedRow.application_id}`}
                    className="flex items-center gap-2.5 rounded-xl px-3 py-2 text-xs font-semibold hover:bg-[#F3F0FF] dark:hover:bg-[#29234A]"
                  >
                    <Mail className="h-4 w-4 text-[#00CEC9]" />
                    <span>View Cover Letter &amp; Draft</span>
                  </Link>
                </>
              ) : (
                <Link
                  to="/applications"
                  className="flex items-center gap-2.5 rounded-xl px-3 py-2 text-xs font-semibold hover:bg-[#F3F0FF] dark:hover:bg-[#29234A]"
                >
                  <FileText className="h-4 w-4 text-[#6C5CE7]" />
                  <span>Open Application Tracker</span>
                </Link>
              )}
              <Link
                to={`/interview-coach?jobId=${selectedJobId}`}
                className="flex items-center gap-2.5 rounded-xl px-3 py-2 text-xs font-semibold hover:bg-[#F3F0FF] dark:hover:bg-[#29234A]"
              >
                <Mic className="h-4 w-4 text-[#FDCB6E]" />
                <span>Start Mock Interview</span>
              </Link>
              <Link
                to={`/learning-hub?tab=study&jobId=${selectedJobId}`}
                className="flex items-center gap-2.5 rounded-xl px-3 py-2 text-xs font-semibold hover:bg-[#F3F0FF] dark:hover:bg-[#29234A]"
              >
                <BookOpen className="h-4 w-4 text-[#55EFC4]" />
                <span>View Study Pack &amp; Cards</span>
              </Link>
            </div>
          )}

          {/* Purple Floating Action Button (FAB) */}
          <button
            type="button"
            onClick={() => setFabOpen((o) => !o)}
            aria-label="Open Job Actions Menu"
            className="fixed bottom-6 right-6 z-50 h-14 w-14 rounded-full bg-[#6C5CE7] hover:bg-[#5A4BCC] text-white flex items-center justify-center shadow-purple-lg transition-transform hover:scale-105"
          >
            {fabOpen ? <X className="h-6 w-6" /> : <Plus className="h-6 w-6" />}
          </button>
        </aside>
      )}
    </div>
  );
}
