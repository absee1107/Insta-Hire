import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import {
  ArrowLeft,
  Bookmark,
  BookOpen,
  Briefcase,
  FileText,
  LayoutGrid,
  Mail,
  MailPlus,
  MapPin,
  Mic,
  Plus,
  Search,
  Table2,
  Trash2,
  X,
} from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import { api, downloadProtectedFile } from "../api/client";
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

  const [search, setSearch] = useState(() => searchParams.get("q") || "");
  const [locationFilter, setLocationFilter] = useState(() => searchParams.get("location") || "");
  const [expFilter, setExpFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [minScore, setMinScore] = useState("");
  const [salaryMin, setSalaryMin] = useState("");
  const [salaryMax, setSalaryMax] = useState("");
  const [selectedModes, setSelectedModes] = useState<string[]>([]);
  const [selectedSources, setSelectedSources] = useState<string[]>([]);
  const [bookmarkedOnly, setBookmarkedOnly] = useState(false);
  const [sortBy, setSortBy] = useState<"score" | "newest" | "salary" | "company">("score");
  const [appliedSearch, setAppliedSearch] = useState(() => searchParams.get("q") || "");
  const [viewMode, setViewMode] = useState<"cards" | "table">("cards");
  const [selectedJobId, setSelectedJobId] = useState<number | null>(
    Number.isFinite(initialJobId) && initialJobId > 0 ? initialJobId : null
  );
  const [bookmarkedIds, setBookmarkedIds] = useState<number[]>(() => {
    try {
      const raw = localStorage.getItem("jobpilot_bookmarks");
      return raw ? (JSON.parse(raw) as number[]) : [];
    } catch {
      return [];
    }
  });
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
      if (!res.opened_in_outlook && res.eml_path) {
        void downloadProtectedFile(
          `/files?path=${encodeURIComponent(res.eml_path)}`,
          `Draft_Job_${selectedJobId}.eml`
        ).catch((err: Error) => pushToast(err.message || "Failed to download .eml draft.", "error"));
      }
      pushToast(
        res.opened_in_outlook ? "Outlook Draft Opened. Please review and send." : res.message,
        res.opened_in_outlook || res.eml_path ? "success" : "info"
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
    queryKey: ["jobs", appliedSearch],
    queryFn: () =>
      api.listJobs({
        q: appliedSearch || undefined,
        size: 100,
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
    setBookmarkedIds((prev) => {
      const next = prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id];
      try {
        localStorage.setItem("jobpilot_bookmarks", JSON.stringify(next));
      } catch {
        // ignore storage errors
      }
      return next;
    });
  };

  const toggleInList = (list: string[], value: string, setter: (next: string[]) => void) => {
    setter(list.includes(value) ? list.filter((x) => x !== value) : [...list, value]);
  };

  const clearAllFilters = () => {
    setSearch("");
    setAppliedSearch("");
    setLocationFilter("");
    setExpFilter("");
    setStatusFilter("");
    setMinScore("");
    setSalaryMin("");
    setSalaryMax("");
    setSelectedModes([]);
    setSelectedSources([]);
    setBookmarkedOnly(false);
  };

  const rawJobs = useMemo(() => jobsQuery.data?.items ?? [], [jobsQuery.data?.items]);

  const facetCounts = useMemo(() => {
    const status: Record<string, number> = {};
    const modes: Record<string, number> = { Remote: 0, Hybrid: 0, "On-Site": 0 };
    const sources: Record<string, number> = {};
    for (const j of rawJobs) {
      status[j.status] = (status[j.status] || 0) + 1;
      const modeText = `${j.work_mode || ""} ${j.location || ""}`.toLowerCase();
      if (modeText.includes("remote")) modes.Remote += 1;
      else if (modeText.includes("hybrid")) modes.Hybrid += 1;
      else modes["On-Site"] += 1;
      sources[j.source_portal] = (sources[j.source_portal] || 0) + 1;
    }
    return { status, modes, sources };
  }, [rawJobs]);

  const jobs = useMemo(() => {
    const qLower = search.trim().toLowerCase();
    const locLower = locationFilter.trim().toLowerCase();
    const expNum = expFilter ? Number(expFilter) : null;
    const minSc = minScore ? Number(minScore) : null;
    const sMin = salaryMin ? Number(salaryMin) : null;
    const sMax = salaryMax ? Number(salaryMax) : null;

    const filtered = rawJobs.filter((j) => {
      if (qLower) {
        const hay = `${j.title} ${j.company_name} ${j.location} ${j.source_portal}`.toLowerCase();
        if (!hay.includes(qLower)) return false;
      }
      if (locLower && !`${j.location}`.toLowerCase().includes(locLower)) return false;
      if (statusFilter && j.status !== statusFilter) return false;
      if (minSc !== null && (j.fit_score ?? 0) < minSc) return false;
      if (expNum !== null && Number.isFinite(expNum)) {
        if (j.exp_min !== null && expNum < j.exp_min) return false;
        if (j.exp_max !== null && expNum > j.exp_max) return false;
      }
      if (sMin !== null && (j.benchmark_p50 === null || j.benchmark_p50 === undefined || j.benchmark_p50 < sMin)) {
        return false;
      }
      if (sMax !== null && j.benchmark_p50 !== null && j.benchmark_p50 !== undefined && j.benchmark_p50 > sMax) {
        return false;
      }
      if (selectedModes.length > 0) {
        const modeText = `${j.work_mode || ""} ${j.location || ""}`.toLowerCase();
        const normMode = modeText.includes("remote")
          ? "Remote"
          : modeText.includes("hybrid")
            ? "Hybrid"
            : "On-Site";
        if (!selectedModes.includes(normMode)) return false;
      }
      if (selectedSources.length > 0 && !selectedSources.includes(j.source_portal)) return false;
      if (bookmarkedOnly && !bookmarkedIds.includes(j.id)) return false;
      return true;
    });

    const sorted = [...filtered];
    if (sortBy === "score") sorted.sort((a, b) => (b.fit_score ?? -1) - (a.fit_score ?? -1));
    else if (sortBy === "newest")
      sorted.sort((a, b) => (b.created_at || "").localeCompare(a.created_at || ""));
    else if (sortBy === "salary")
      sorted.sort((a, b) => (b.benchmark_p50 ?? -1) - (a.benchmark_p50 ?? -1));
    else if (sortBy === "company")
      sorted.sort((a, b) => (a.company_name || "").localeCompare(b.company_name || ""));
    return sorted;
  }, [
    rawJobs,
    search,
    locationFilter,
    expFilter,
    statusFilter,
    minScore,
    salaryMin,
    salaryMax,
    selectedModes,
    selectedSources,
    bookmarkedOnly,
    bookmarkedIds,
    sortBy,
  ]);

  const selectedRow = jobs.find((j) => j.id === selectedJobId) ?? rawJobs.find((j) => j.id === selectedJobId);
  const isBookmarked = selectedJobId !== null && bookmarkedIds.includes(selectedJobId);

  return (
    <div className="space-y-6">
      {/* Header matching Layout B */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-3xl font-extrabold tracking-tight text-[#1F1B2E] dark:text-white">
            Job Search
          </h2>
          <p className="text-sm text-[#6B647A] dark:text-slate-400 mt-0.5">
            Search for your desired job matching your skills
          </p>
        </div>

        <div className="inline-flex rounded-lg bg-[#F6F2FC] dark:bg-[#171525] p-1 border border-[#EDE5FA]">
          <button
            type="button"
            onClick={() => setViewMode("cards")}
            className={`inline-flex items-center gap-1.5 rounded-md px-3.5 py-1.5 text-xs font-semibold transition ${
              viewMode === "cards"
                ? "bg-[#6A00D4] text-white shadow-purple"
                : "text-[#6B647A]"
            }`}
          >
            <LayoutGrid className="h-3.5 w-3.5" />
            <span>Cards</span>
          </button>
          <button
            type="button"
            onClick={() => setViewMode("table")}
            className={`inline-flex items-center gap-1.5 rounded-md px-3.5 py-1.5 text-xs font-semibold transition ${
              viewMode === "table"
                ? "bg-[#6A00D4] text-white shadow-purple"
                : "text-[#6B647A]"
            }`}
          >
            <Table2 className="h-3.5 w-3.5" />
            <span>Table</span>
          </button>
        </div>
      </div>

      {/* Reference 3-Input Search Bar */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          setAppliedSearch(search.trim());
        }}
        className="rounded-xl bg-[#F6F2FC] dark:bg-[#171525] border border-[#EDE5FA] dark:border-[#2A2442] p-2 flex flex-col md:flex-row items-stretch md:items-center gap-2 shadow-soft"
      >
        <label className="flex-1 flex items-center gap-2 bg-white dark:bg-[#0F0E17] rounded-lg px-3 py-2.5 border border-transparent focus-within:border-[#6A00D4]">
          <Search className="h-4 w-4 text-[#6B647A] shrink-0" />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Enter Job title"
            aria-label="Enter Job title"
            className="w-full bg-transparent text-sm focus:outline-none"
          />
        </label>
        <label className="flex-1 flex items-center gap-2 bg-white dark:bg-[#0F0E17] rounded-lg px-3 py-2.5 border border-transparent focus-within:border-[#6A00D4]">
          <MapPin className="h-4 w-4 text-[#6B647A] shrink-0" />
          <input
            type="text"
            value={locationFilter}
            onChange={(e) => setLocationFilter(e.target.value)}
            placeholder="Enter location"
            aria-label="Enter location"
            className="w-full bg-transparent text-sm focus:outline-none"
          />
        </label>
        <label className="md:w-52 flex items-center gap-2 bg-white dark:bg-[#0F0E17] rounded-lg px-3 py-2.5 border border-transparent focus-within:border-[#6A00D4]">
          <Briefcase className="h-4 w-4 text-[#6B647A] shrink-0" />
          <input
            type="number"
            min={0}
            max={40}
            value={expFilter}
            onChange={(e) => setExpFilter(e.target.value)}
            placeholder="Years of experience"
            aria-label="Years of experience"
            className="w-full bg-transparent text-sm focus:outline-none"
          />
        </label>
        <button
          type="submit"
          className="rounded-lg bg-[#6A00D4] hover:bg-[#5500AA] text-white px-7 py-2.5 text-sm font-semibold shadow-purple transition shrink-0"
        >
          Search
        </button>
      </form>

      {/* Main Split: Left Filter Sidebar + Right Results Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-[260px_1fr] gap-6 items-start">
        {/* Left Filter Sidebar */}
        <aside className="rounded-xl bg-[#FAF7FF] dark:bg-[#171525] border border-[#EDE5FA] dark:border-[#2A2442] p-5 space-y-5 shadow-soft">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-[#1F1B2E] dark:text-white">Filter</h3>
            <button
              type="button"
              onClick={clearAllFilters}
              className="text-xs font-semibold text-[#6A00D4] hover:underline"
            >
              Clear all
            </button>
          </div>

          {/* Salary Range */}
          <div className="space-y-2 pt-3 border-t border-[#EDE5FA] dark:border-slate-800">
            <p className="text-xs font-bold text-[#1F1B2E] dark:text-white">Salary Range (LPA)</p>
            <div className="grid grid-cols-2 gap-2">
              <input
                type="number"
                min={0}
                value={salaryMin}
                onChange={(e) => setSalaryMin(e.target.value)}
                placeholder="Min"
                aria-label="Minimum salary LPA"
                className="rounded-md border border-[#E6DBF7] dark:border-slate-700 bg-white dark:bg-[#0F0E17] px-2.5 py-1.5 text-xs focus:outline-none focus:border-[#6A00D4]"
              />
              <input
                type="number"
                min={0}
                value={salaryMax}
                onChange={(e) => setSalaryMax(e.target.value)}
                placeholder="Max"
                aria-label="Maximum salary LPA"
                className="rounded-md border border-[#E6DBF7] dark:border-slate-700 bg-white dark:bg-[#0F0E17] px-2.5 py-1.5 text-xs focus:outline-none focus:border-[#6A00D4]"
              />
            </div>
          </div>

          {/* Job Status / Type */}
          <div className="space-y-2 pt-3 border-t border-[#EDE5FA] dark:border-slate-800">
            <p className="text-xs font-bold text-[#1F1B2E] dark:text-white">Job Status</p>
            <div className="space-y-1.5 text-xs">
              {[
                { key: "", label: `All (${rawJobs.length})` },
                { key: "SHORTLISTED", label: `Shortlisted (${facetCounts.status.SHORTLISTED || 0})` },
                { key: "NEW", label: `New (${facetCounts.status.NEW || 0})` },
                { key: "SKIPPED", label: `Skipped (${facetCounts.status.SKIPPED || 0})` },
              ].map((opt) => (
                <label key={opt.key || "all"} className="flex items-center gap-2 cursor-pointer text-[#4B445C] dark:text-slate-300">
                  <input
                    type="radio"
                    name="statusFilter"
                    checked={statusFilter === opt.key}
                    onChange={() => setStatusFilter(opt.key)}
                    className="accent-[#6A00D4]"
                  />
                  <span>{opt.label}</span>
                </label>
              ))}
            </div>
          </div>

          {/* Work Mode */}
          <div className="space-y-2 pt-3 border-t border-[#EDE5FA] dark:border-slate-800">
            <p className="text-xs font-bold text-[#1F1B2E] dark:text-white">Work Mode</p>
            <div className="space-y-1.5 text-xs">
              {(["On-Site", "Remote", "Hybrid"] as const).map((mode) => (
                <label key={mode} className="flex items-center gap-2 cursor-pointer text-[#4B445C] dark:text-slate-300">
                  <input
                    type="checkbox"
                    checked={selectedModes.includes(mode)}
                    onChange={() => toggleInList(selectedModes, mode, setSelectedModes)}
                    className="accent-[#6A00D4] rounded"
                  />
                  <span>
                    {mode} ({facetCounts.modes[mode] || 0})
                  </span>
                </label>
              ))}
            </div>
          </div>

          {/* Match Score */}
          <div className="space-y-2 pt-3 border-t border-[#EDE5FA] dark:border-slate-800">
            <p className="text-xs font-bold text-[#1F1B2E] dark:text-white">Minimum Match Score</p>
            <div className="flex flex-wrap gap-1.5">
              {[
                { val: "", label: "Any" },
                { val: "50", label: "50+" },
                { val: "70", label: "70+" },
                { val: "80", label: "80+" },
              ].map((opt) => (
                <button
                  key={opt.val || "any"}
                  type="button"
                  onClick={() => setMinScore(opt.val)}
                  className={`rounded-md px-2.5 py-1 text-xs font-semibold transition ${
                    minScore === opt.val
                      ? "bg-[#6A00D4] text-white"
                      : "bg-white dark:bg-[#0F0E17] border border-[#E6DBF7] text-[#4B445C] hover:border-[#6A00D4]"
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>

          {/* Sources */}
          {Object.keys(facetCounts.sources).length > 0 && (
            <div className="space-y-2 pt-3 border-t border-[#EDE5FA] dark:border-slate-800">
              <p className="text-xs font-bold text-[#1F1B2E] dark:text-white">Sources</p>
              <div className="space-y-1.5 text-xs max-h-40 overflow-y-auto">
                {Object.entries(facetCounts.sources)
                  .sort((a, b) => b[1] - a[1])
                  .map(([src, cnt]) => (
                    <label key={src} className="flex items-center gap-2 cursor-pointer text-[#4B445C] dark:text-slate-300">
                      <input
                        type="checkbox"
                        checked={selectedSources.includes(src)}
                        onChange={() => toggleInList(selectedSources, src, setSelectedSources)}
                        className="accent-[#6A00D4] rounded"
                      />
                      <span className="truncate">
                        {src} ({cnt})
                      </span>
                    </label>
                  ))}
              </div>
            </div>
          )}

          {/* Bookmarked Only */}
          <label className="flex items-center gap-2 pt-3 border-t border-[#EDE5FA] dark:border-slate-800 text-xs font-semibold cursor-pointer text-[#1F1B2E] dark:text-white">
            <input
              type="checkbox"
              checked={bookmarkedOnly}
              onChange={(e) => setBookmarkedOnly(e.target.checked)}
              className="accent-[#6A00D4] rounded"
            />
            <span>Saved / Bookmarked ({bookmarkedIds.length})</span>
          </label>
        </aside>

        {/* Right Results Column */}
        <div className="space-y-4 min-w-0">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-3">
              <h3 className="text-base font-bold text-[#1F1B2E] dark:text-white">
                All Jobs ({jobs.length})
              </h3>
              <button
                type="button"
                onClick={clearAllFilters}
                className="text-xs font-semibold text-[#6A00D4] hover:underline"
              >
                Clear all
              </button>
            </div>
            <select
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value as typeof sortBy)}
              aria-label="Sort jobs"
              className="rounded-lg border border-[#E6DBF7] dark:border-slate-700 bg-white dark:bg-[#171525] px-3 py-1.5 text-xs font-medium focus:outline-none focus:border-[#6A00D4]"
            >
              <option value="score">Match Score (High→Low)</option>
              <option value="newest">Newest First</option>
              <option value="salary">Salary P50 (High→Low)</option>
              <option value="company">Company (A–Z)</option>
            </select>
          </div>

          {jobsQuery.isLoading ? (
            <p className="text-sm text-[#6B647A]">Loading jobs...</p>
          ) : jobs.length === 0 ? (
            <EmptyState
              variant="searching"
              title="No matching jobs found"
              description={
                rawJobs.length === 0
                  ? "Your agent is ready to search. Upload an active resume in Resumes and trigger a pipeline run from the Dashboard."
                  : `0 of ${rawJobs.length} loaded jobs match your active filters. Click Clear all to reset filters.`
              }
              action={
                rawJobs.length === 0 ? (
                  <Link
                    to="/"
                    className="rounded-lg bg-[#6A00D4] text-white px-5 py-2 text-xs font-semibold shadow-purple"
                  >
                    Go to Dashboard
                  </Link>
                ) : (
                  <button
                    type="button"
                    onClick={clearAllFilters}
                    className="rounded-lg bg-[#6A00D4] text-white px-5 py-2 text-xs font-semibold shadow-purple"
                  >
                    Clear all filters
                  </button>
                )
              }
            />
          ) : viewMode === "cards" ? (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {jobs.map((job) => (
                <JobCard
                  key={job.id}
                  job={job}
                  isBookmarked={bookmarkedIds.includes(job.id)}
                  onToggleBookmark={toggleBookmark}
                  onViewDetails={(id) => setSelectedJobId(id)}
                />
              ))}
            </div>
          ) : (
            <DataTable
              data={jobs}
              columns={columns}
              emptyMessage="No jobs match your filters. Try clearing filters."
            />
          )}
        </div>
      </div>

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
              {(detailQuery.data?.application_id ?? selectedRow?.application_id) ? (
                <>
                  <Link
                    to={`/applications/${detailQuery.data?.application_id ?? selectedRow?.application_id}`}
                    className="flex items-center gap-2.5 rounded-xl px-3 py-2 text-xs font-semibold hover:bg-[#F3F0FF] dark:hover:bg-[#29234A]"
                  >
                    <FileText className="h-4 w-4 text-[#6C5CE7]" />
                    <span>Open Tailored Resume</span>
                  </Link>
                  <Link
                    to={`/applications/${detailQuery.data?.application_id ?? selectedRow?.application_id}`}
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
