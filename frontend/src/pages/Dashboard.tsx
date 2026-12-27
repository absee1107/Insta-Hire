import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import {
  AlertTriangle,
  BookOpen,
  Briefcase,
  CheckCircle2,
  Clock,
  FileEdit,
  Layers,
  MapPin,
  Play,
  RefreshCw,
  Search,
  Send,
  Sparkles,
  Target,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ApiError, api } from "../api/client";
import { EmptyState } from "../components/EmptyState";
import { JobCard } from "../components/JobCard";
import { StatusBadge } from "../components/StatusBadge";
import { WelcomeSplash } from "../components/WelcomeSplash";
import { useToast } from "../hooks/useToast";
import { formatIstTimestamp } from "../lib/format";
import type { AutomationStatus } from "../types/api";

export function Dashboard() {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const { pushToast } = useToast();
  const [showSplash, setShowSplash] = useState(() => {
    try {
      return localStorage.getItem("jobpilot_splash_seen") !== "1";
    } catch {
      return false;
    }
  });
  const [heroQuery, setHeroQuery] = useState("");
  const [heroLocation, setHeroLocation] = useState("");
  const [bookmarkedIds, setBookmarkedIds] = useState<number[]>(() => {
    try {
      const raw = localStorage.getItem("jobpilot_bookmarks");
      return raw ? (JSON.parse(raw) as number[]) : [];
    } catch {
      return [];
    }
  });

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

  const statsQuery = useQuery({
    queryKey: ["dashboard-stats"],
    queryFn: api.dashboardStats,
  });

  const emailAccountsQuery = useQuery({
    queryKey: ["email-accounts"],
    queryFn: api.getEmailAccounts,
    retry: false,
  });

  const outlookHealthQuery = useQuery({
    queryKey: ["outlook-health"],
    queryFn: api.getOutlookHealth,
    retry: false,
  });

  const jobsPreviewQuery = useQuery({
    queryKey: ["dashboard-jobs-preview"],
    queryFn: () => api.listJobs({ size: 6 }),
  });

  const settingsQuery = useQuery({
    queryKey: ["settings-profile-name"],
    queryFn: api.getSettings,
    retry: false,
  });

  const automationQuery = useQuery({
    queryKey: ["automation-status"],
    queryFn: api.getAutomationStatus,
    retry: false,
  });

  const searchLogQuery = useQuery({
    queryKey: ["search-log"],
    queryFn: () => api.searchLog(),
  });

  const briefingQuery = useQuery({
    queryKey: ["daily-briefing"],
    queryFn: api.getTodayBriefing,
  });

  const refreshBriefingMutation = useMutation({
    mutationFn: api.regenerateBriefing,
    onSuccess: (b) => {
      queryClient.setQueryData(["daily-briefing"], b);
      pushToast("Daily AI Coach briefing refreshed.", "success");
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const runMutation = useMutation({
    mutationFn: () => api.triggerRun(),
    onSuccess: (run) => {
      if (run.status === "FAILED") {
        const reason = run.errors?.[0] || "Pipeline run failed. Check Run History.";
        pushToast(`Run #${run.id} failed: ${reason}`, "error");
      } else {
        pushToast(`Run #${run.id} finished (${run.status})`, "success");
      }
      void queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard-jobs-preview"] });
      void queryClient.invalidateQueries({ queryKey: ["search-log"] });
      void queryClient.invalidateQueries({ queryKey: ["runs"] });
      void queryClient.invalidateQueries({ queryKey: ["jobs"] });
      void queryClient.invalidateQueries({ queryKey: ["applications"] });
    },
    onError: (err: Error) => {
      pushToast(`Run failed: ${err.message}`, "error");
    },
  });

  const automationMutation = useMutation({
    mutationFn: (action: "activate" | "pause" | "resume") => {
      if (action === "activate") return api.activateScheduler();
      if (action === "pause") return api.pauseScheduler();
      return api.resumeScheduler();
    },
    onSuccess: () => {
      pushToast("Cloud Scheduler settings updated.", "success");
      void queryClient.invalidateQueries({ queryKey: ["automation-status"] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const scheduleMutation = useMutation({
    mutationFn: api.updateAutomationSchedule,
    onSuccess: () => {
      pushToast("Daily schedule saved.", "success");
      void queryClient.invalidateQueries({ queryKey: ["automation-status"] });
      void queryClient.invalidateQueries({ queryKey: ["settings"] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const gmailTokenMutation = useMutation({
    mutationFn: (file: File) => api.uploadGmailToken(file),
    onSuccess: (res) => {
      pushToast(res.message, "success");
      void queryClient.invalidateQueries({ queryKey: ["automation-status"] });
      void queryClient.invalidateQueries({ queryKey: ["settings"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const insightMutation = useMutation({
    mutationFn: api.generateWeeklyInsights,
    onSuccess: (ins) => {
      pushToast(`Generated weekly insights for ${ins.week}`, "success");
      void queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const approveInsightMutation = useMutation({
    mutationFn: (id: number) => api.approveWeeklyInsight(id),
    onSuccess: () => {
      pushToast("Weekly insight proposal approved.", "success");
      void queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  if (statsQuery.isLoading) {
    return (
      <div className="space-y-4">
        <div className="h-20 rounded-2xl bg-white/70 dark:bg-[#171525] animate-pulse" />
        <p className="text-sm text-[#636E72]">Loading dashboard metrics...</p>
      </div>
    );
  }

  interface AutomationFinalizationPanelProps {
    automation: AutomationStatus;
    initialTime: string;
    isPending: boolean;
    onAction: (action: "activate" | "pause" | "resume") => void;
    onSaveSchedule: (time: string) => void;
  }

  function AutomationFinalizationPanel({
    automation,
    initialTime,
    isPending,
    onAction,
    onSaveSchedule,
  }: AutomationFinalizationPanelProps) {
    const [time, setTime] = useState(initialTime);

    useEffect(() => setTime(initialTime), [initialTime]);

    const emailPreviewReady = automation.email_preview !== null;
    const canApprove = automation.gmail_configured && emailPreviewReady;

    return (
      <section className="rounded-2xl border border-[#A29BFE]/50 bg-white dark:bg-[#171525] p-5 shadow-purple space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h3 className="text-sm font-bold text-[#6C5CE7] dark:text-[#A29BFE]">
              Daily Automation Finalization
            </h3>
            <p className="text-xs text-[#636E72] dark:text-slate-400 mt-1">
              Review the run time and actual email draft before enabling Cloud Scheduler. Automation
              remains paused until you approve it.
            </p>
          </div>
          <StatusBadge value={automation.active ? automation.scheduler_state : "PAUSED"} />
        </div>

        <div className="grid gap-4 md:grid-cols-2">
          <div className="rounded-xl bg-[#F3F0FF]/70 dark:bg-[#221E38] p-4 space-y-3">
            <div>
              <p className="text-xs font-semibold uppercase text-[#636E72]">Schedule review</p>
              <p className="text-sm font-semibold mt-1">
                Every day at {time} {automation.timezone}
              </p>
            </div>
            <label className="block text-xs font-medium">
              Daily run time
              <input
                aria-label="Daily run time"
                type="time"
                value={time}
                onChange={(event) => setTime(event.target.value)}
                className="mt-1 block rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#171525] px-3 py-1.5"
              />
            </label>
            <button
              type="button"
              disabled={isPending || !time}
              onClick={() => onSaveSchedule(time)}
              className="rounded-full border border-[#6C5CE7]/40 text-[#6C5CE7] dark:text-[#A29BFE] px-3 py-1.5 text-xs font-semibold disabled:opacity-50"
            >
              Save schedule
            </button>
          </div>

          <div className="rounded-xl bg-[#F3F0FF]/70 dark:bg-[#221E38] p-4 space-y-2">
            <p className="text-xs font-semibold uppercase text-[#636E72]">Email configuration</p>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-xs">
                Gmail OAuth:{" "}
                <strong>{automation.gmail_configured ? "Connected" : "Token not configured"}</strong>
              </p>
              {!automation.gmail_configured && (
                <label className="inline-flex items-center gap-1.5 rounded-full border border-[#6C5CE7]/40 bg-white dark:bg-[#171525] px-3 py-1 text-[11px] font-semibold text-[#6C5CE7] dark:text-[#A29BFE] cursor-pointer hover:bg-[#EAE5FF] dark:hover:bg-[#29234A]">
                  <input
                    type="file"
                    accept=".json,application/json"
                    className="sr-only"
                    onChange={(e) => {
                      const f = e.target.files?.[0];
                      e.target.value = "";
                      if (f) gmailTokenMutation.mutate(f);
                    }}
                  />
                  <span>
                    {gmailTokenMutation.isPending ? "Uploading..." : "Upload gmail_token.json"}
                  </span>
                </label>
              )}
            </div>
            {!automation.gmail_configured && (
              <p className="text-[11px] text-[#636E72] dark:text-slate-400">
                Run <code>python scripts/authorize_gmail.py</code> locally with your Google Cloud
                OAuth <code>credentials.json</code>, then upload{" "}
                <code>backend/secrets/gmail_token.json</code> here.
              </p>
            )}
            {automation.email_preview ? (
              <div className="text-xs space-y-1">
                <p>
                  <strong>To:</strong> {automation.email_preview.recipient || "No recipient"}
                </p>
                <p>
                  <strong>Subject:</strong> {automation.email_preview.subject}
                </p>
                <p>
                  <strong>Attachments:</strong>{" "}
                  {automation.email_preview.attachments.join(", ") || "None"}
                </p>
                <details className="pt-1">
                  <summary className="cursor-pointer font-semibold text-[#6C5CE7]">
                    Preview email body for {automation.email_preview.job_title} at{" "}
                    {automation.email_preview.company_name}
                  </summary>
                  <pre className="mt-2 max-h-40 overflow-auto whitespace-pre-wrap font-sans text-xs">
                    {automation.email_preview.body}
                  </pre>
                </details>
              </div>
            ) : (
              <p className="text-xs text-amber-700 dark:text-amber-300">
                No application email draft is available. Generate an application bundle first so you
                can review its recipient, content, and attachments.
              </p>
            )}
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 dark:border-slate-800 pt-3">
          <p className="text-xs text-[#636E72]">
            {automation.approved
              ? `Scheduler ${automation.active ? "is active" : "is paused"} • ${automation.scheduler_job}`
              : "Not approved; scheduled runs cannot start."}
          </p>
          {!automation.approved ? (
            <button
              type="button"
              disabled={isPending || !canApprove}
              onClick={() => onAction("activate")}
              title={!canApprove ? "Connect Gmail and prepare an email draft before approval." : ""}
              className="rounded-full bg-[#6C5CE7] hover:bg-[#5A4BCC] text-white px-4 py-2 text-xs font-semibold disabled:opacity-50"
            >
              {isPending ? "Activating..." : "Approve & Activate Scheduler"}
            </button>
          ) : automation.active ? (
            <button
              type="button"
              disabled={isPending}
              onClick={() => onAction("pause")}
              className="rounded-full border border-amber-500/60 text-amber-700 dark:text-amber-300 px-4 py-2 text-xs font-semibold disabled:opacity-50"
            >
              {isPending ? "Updating..." : "Pause scheduler"}
            </button>
          ) : (
            <button
              type="button"
              disabled={isPending}
              onClick={() => onAction("resume")}
              className="rounded-full bg-[#6C5CE7] hover:bg-[#5A4BCC] text-white px-4 py-2 text-xs font-semibold disabled:opacity-50"
            >
              {isPending ? "Updating..." : "Resume scheduler"}
            </button>
          )}
        </div>
      </section>
    );
  }
  if (statsQuery.isError) {
    const isUnauthorized = statsQuery.error instanceof ApiError && statsQuery.error.status === 401;
    return (
      <div className="jobspot-card border-[#FF7675]/50 bg-[#FF7675]/10 p-5 text-sm text-[#2D3436] dark:text-red-200 flex flex-wrap items-center justify-between gap-3">
        <span>
          {isUnauthorized
            ? "Unauthorized (401): Unlock the dashboard by loading your .env or secrets.txt file, or pasting API_KEY."
            : "Backend unreachable at configured API URL. Start the backend server or check VITE_BACKEND_URL."}
        </span>
        {isUnauthorized && (
          <button
            type="button"
            onClick={() => window.dispatchEvent(new CustomEvent("jobpilot:open-api-key-modal"))}
            className="rounded-full bg-[#6C5CE7] hover:bg-[#5A4BCC] text-white px-4 py-1.5 text-xs font-semibold shadow-purple"
          >
            Unlock / Load .env
          </button>
        )}
      </div>
    );
  }

  const data = statsQuery.data!;
  const candidateName = settingsQuery.data?.profile?.full_name || "Shashank";
  const firstName = candidateName.trim().split(/\s+/)[0] || "Shashank";
  const dueCardsCount = briefingQuery.data?.brief?.metrics?.flashcards_due ?? 0;
  const followUpsCount = briefingQuery.data?.brief?.metrics?.follow_ups_pending ?? 0;

  const kpiCards = [
    {
      label: "Total Matched",
      value: data.kpis.found ?? 0,
      icon: Briefcase,
      cardBg: "bg-[#4E36E2]",
    },
    {
      label: "Shortlisted",
      value: data.kpis.shortlisted ?? 0,
      icon: Sparkles,
      cardBg: "bg-[#45A5FF]",
    },
    {
      label: "Drafts Ready",
      value: data.kpis.drafts ?? 0,
      icon: FileEdit,
      cardBg: "bg-[#1AC973]",
    },
    {
      label: "Applications Sent",
      value: data.kpis.sent ?? 0,
      icon: CheckCircle2,
      cardBg: "bg-[#95D614]",
    },
  ];

  const bulletIcons = [Target, Send, Layers, Clock, BookOpen];
  const recentJobs = jobsPreviewQuery.data?.items ?? [];
  const topCompanies = Array.from(
    new Set(
      [...recentJobs.map((j) => j.company_name), ...(data.top_jobs ?? []).map((j) => j.company)]
        .map((c) => (c || "").trim())
        .filter(Boolean)
    )
  ).slice(0, 6);
  const automation = automationQuery.data;
  const cronParts = automation?.schedule_cron.split(" ") ?? [];
  const initialTime =
    cronParts.length === 5 && /^\d+$/.test(cronParts[0]) && /^\d+$/.test(cronParts[1])
      ? `${cronParts[1].padStart(2, "0")}:${cronParts[0].padStart(2, "0")}`
      : "07:00";

  return (
    <div className="space-y-6">
      {showSplash && (
        <WelcomeSplash
          candidateName={candidateName}
          onDismiss={() => {
            try {
              localStorage.setItem("jobpilot_splash_seen", "1");
            } catch {
              // ignore storage errors
            }
            setShowSplash(false);
          }}
        />
      )}

      {/* Layout A: Lavender Hero Banner with Search Bar */}
      <section className="rounded-2xl bg-gradient-to-br from-[#F6F2FC] via-[#FAF7FF] to-[#EDE5FA] dark:from-[#1B152C] dark:to-[#171525] border border-[#EDE5FA] dark:border-[#2A2442] p-6 sm:p-8 shadow-soft space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="space-y-1">
            <h2 className="text-2xl sm:text-3xl font-extrabold tracking-tight text-[#1F1B2E] dark:text-white">
              Hello, {firstName} — find your next AI role
            </h2>
            <p className="text-sm text-[#6B647A] dark:text-slate-400">
              {dueCardsCount} flashcard review(s) and {followUpsCount} follow-up(s) due today.{" "}
              {data.latest_run
                ? `Latest run #${data.latest_run.id} (${data.latest_run.status}) • ${formatIstTimestamp(
                    data.latest_run.started_at
                  )}`
                : "No runs executed yet."}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              onClick={() => setShowSplash(true)}
              title="Preview Welcome Screen"
              className="h-10 w-10 rounded-full bg-white dark:bg-[#29234A] border border-[#EDE5FA] text-[#6A00D4] dark:text-[#D8B4FE] font-bold text-sm flex items-center justify-center hover:bg-[#6A00D4] hover:text-white transition shadow-soft"
            >
              {firstName[0]?.toUpperCase() || "S"}
            </button>
            <button
              type="button"
              onClick={() => runMutation.mutate()}
              disabled={runMutation.isPending}
              className="inline-flex items-center gap-2 rounded-lg bg-[#6A00D4] hover:bg-[#5500AA] disabled:opacity-60 text-white px-5 py-2.5 text-sm font-semibold shadow-purple transition"
            >
              <Play className="h-4 w-4" />
              <span>{runMutation.isPending ? "Running..." : "Run Pipeline Now"}</span>
            </button>
          </div>
        </div>

        {/* White 3-part Hero Search Bar */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const params = new URLSearchParams();
            if (heroQuery.trim()) params.set("q", heroQuery.trim());
            if (heroLocation.trim()) params.set("location", heroLocation.trim());
            navigate(`/jobs${params.toString() ? `?${params.toString()}` : ""}`);
          }}
          className="rounded-xl bg-white dark:bg-[#0F0E17] p-2 border border-[#EDE5FA] dark:border-[#2A2442] shadow-purple flex flex-col md:flex-row items-stretch md:items-center gap-2 max-w-3xl"
        >
          <label className="flex-1 flex items-center gap-2 px-3 py-2">
            <Search className="h-4 w-4 text-[#6B647A] shrink-0" />
            <input
              type="search"
              value={heroQuery}
              onChange={(e) => setHeroQuery(e.target.value)}
              placeholder="Job title, Keyword..."
              aria-label="Search job title or keyword"
              className="w-full bg-transparent text-sm focus:outline-none"
            />
          </label>
          <div className="hidden md:block w-px h-7 bg-[#EDE5FA] dark:bg-slate-700" />
          <label className="flex-1 flex items-center gap-2 px-3 py-2">
            <MapPin className="h-4 w-4 text-[#6B647A] shrink-0" />
            <input
              type="text"
              value={heroLocation}
              onChange={(e) => setHeroLocation(e.target.value)}
              placeholder="Location (e.g. Bengaluru, Remote)"
              aria-label="Search location"
              className="w-full bg-transparent text-sm focus:outline-none"
            />
          </label>
          <button
            type="submit"
            className="rounded-lg bg-[#6A00D4] hover:bg-[#5500AA] text-white px-7 py-2.5 text-sm font-semibold shadow-purple transition shrink-0"
          >
            Find Job
          </button>
        </form>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span>Suggestion:</span>
          {["GenAI Architect", "Data Analytics", "Delivery Manager", "Power BI", "Databricks"].map(
            (kw) => (
              <button
                key={kw}
                type="button"
                onClick={() => navigate(`/jobs?q=${encodeURIComponent(kw)}`)}
                className="font-medium text-[#4B445C] dark:text-[#D8B4FE] hover:text-[#6A00D4] hover:underline"
              >
                {kw}
              </button>
            )
          )}
          <span className="mx-1 text-[#D4C2F2]">|</span>
          <Link
            to="/settings?tab=email"
            className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
              emailAccountsQuery.data?.gmail.status === "Connected"
                ? "bg-[#DCFCE7] text-[#15803D]"
                : "bg-white border border-[#EDE5FA] text-[#6B647A] hover:text-[#6A00D4]"
            }`}
          >
            Gmail: {emailAccountsQuery.data?.gmail.status === "Connected" ? "Connected" : "Setup"}
          </Link>
          <Link
            to="/settings?tab=email"
            className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
              outlookHealthQuery.data?.outlook_running && outlookHealthQuery.data?.logged_in
                ? "bg-[#DCFCE7] text-[#15803D]"
                : "bg-white border border-[#EDE5FA] text-[#6B647A] hover:text-[#6A00D4]"
            }`}
          >
            Outlook:{" "}
            {outlookHealthQuery.data?.outlook_running && outlookHealthQuery.data?.logged_in
              ? "Ready"
              : "Setup"}
          </Link>
        </div>
      </section>

      {data.latest_run?.status === "FAILED" && data.latest_run.errors && data.latest_run.errors.length > 0 && (
        <div className="jobspot-card border-[#FF7675]/50 bg-[#FF7675]/10 p-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-start gap-2.5 text-sm text-[#2D3436] dark:text-red-200">
            <AlertTriangle className="h-4 w-4 text-[#C0392B] dark:text-[#FF7675] shrink-0 mt-0.5" />
            <div>
              <p className="font-semibold">
                Latest run #{data.latest_run.id} failed: {data.latest_run.errors[0]}
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            {/resume|facts ledger/i.test(data.latest_run.errors[0]) ? (
              <Link
                to="/resumes"
                className="rounded-full bg-[#6C5CE7] hover:bg-[#5A4BCC] text-white px-4 py-1.5 text-xs font-semibold shadow-purple"
              >
                Upload Master Resume
              </Link>
            ) : (
              <Link
                to="/runs"
                className="rounded-full bg-[#6C5CE7] hover:bg-[#5A4BCC] text-white px-4 py-1.5 text-xs font-semibold shadow-purple"
              >
                View Run History
              </Link>
            )}
          </div>
        </div>
      )}

      {automation && (
        <AutomationFinalizationPanel
          automation={automation}
          initialTime={initialTime}
          isPending={automationMutation.isPending || scheduleMutation.isPending}
          onAction={(action) => automationMutation.mutate(action)}
          onSaveSchedule={(time) => {
            const [hour, minute] = time.split(":").map(Number);
            scheduleMutation.mutate(`${minute} ${hour} * * *`);
          }}
        />
      )}

      {/* Task 19 — Today's AI Briefing Card */}
      {briefingQuery.data && (
        <section className="rounded-2xl border border-[#A29BFE]/50 bg-white dark:bg-[#171525] p-5 shadow-purple space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 font-bold text-sm text-[#6C5CE7] dark:text-[#A29BFE]">
              <Sparkles className="h-4 w-4" />
              <span>Today&apos;s AI Briefing ({briefingQuery.data.date})</span>
            </div>
            <button
              type="button"
              onClick={() => refreshBriefingMutation.mutate()}
              disabled={refreshBriefingMutation.isPending}
              className="inline-flex items-center gap-1 rounded-full border border-[#6C5CE7]/40 text-[#6C5CE7] dark:text-[#A29BFE] px-3 py-1 text-xs font-semibold hover:bg-[#F3F0FF] dark:hover:bg-[#29234A]"
            >
              <RefreshCw className="h-3 w-3" />
              <span>{refreshBriefingMutation.isPending ? "Refreshing..." : "Refresh Brief"}</span>
            </button>
          </div>
          <ul className="grid grid-cols-1 md:grid-cols-2 gap-2.5 text-xs text-[#2D3436] dark:text-slate-200">
            {briefingQuery.data.brief.bullets.map((b, idx) => {
              const Icon = bulletIcons[idx % bulletIcons.length];
              return (
                <li
                  key={b.label}
                  className="flex items-start gap-2.5 rounded-xl bg-[#F3F0FF]/80 dark:bg-[#221E38] p-2.5"
                >
                  <Icon className="h-4 w-4 text-[#6C5CE7] dark:text-[#A29BFE] shrink-0 mt-0.5" />
                  <span>
                    <strong className="text-[#5A4BCC] dark:text-[#A29BFE]">{b.label}:</strong> {b.text}
                  </span>
                </li>
              );
            })}
          </ul>
        </section>
      )}

      {data.urgent_replies.length > 0 && (
        <div className="rounded-2xl border border-[#FF7675]/50 bg-[#FF7675]/10 p-4 space-y-2">
          <div className="flex items-center gap-2 font-semibold text-[#C0392B] dark:text-[#FF7675] text-sm">
            <AlertTriangle className="h-4 w-4" />
            <span>URGENT: {data.urgent_replies.length} recruiter reply(s) need attention</span>
          </div>
          <ul className="space-y-1 text-sm">
            {data.urgent_replies.map((rep) => (
              <li key={rep.id} className="flex items-center justify-between gap-2">
                <span>
                  <strong>{rep.company}</strong> ({rep.title}) — {rep.summary}
                </span>
                <Link to="/replies" className="text-[#6C5CE7] font-semibold hover:underline">
                  Review draft
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Jobie Signature 4 Vibrant KPI Stat Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {kpiCards.map(({ label, value, icon: Icon, cardBg }) => (
          <div
            key={label}
            className={`${cardBg} text-white rounded-2xl p-5 shadow-purple flex items-center justify-between gap-3 transition-transform hover:-translate-y-0.5`}
          >
            <div className="h-12 w-12 rounded-xl bg-white/20 flex items-center justify-center shrink-0">
              <Icon className="h-6 w-6 text-white" />
            </div>
            <div className="text-right">
              <p className="text-xs font-medium text-white/85">{label}</p>
              <p className="text-3xl font-extrabold tabular-nums leading-tight mt-0.5">{value}</p>
            </div>
          </div>
        ))}
      </div>

      {/* Layout A: Centered Featured Jobs Section */}
      <section className="space-y-5 pt-2">
        <div className="text-center space-y-1">
          <h3 className="text-2xl font-extrabold tracking-tight text-[#1F1B2E] dark:text-white">
            Featured Jobs
          </h3>
          <p className="text-sm text-[#6B647A] dark:text-slate-400">
            Choose jobs from your top matches and draft your tailored application.
          </p>
          <p className="text-xs text-[#6B647A]">
            {[data.empty_state_reasons?.shortlisted, data.empty_state_reasons?.sent]
              .filter(Boolean)
              .join(" • ")}
          </p>
        </div>

        {recentJobs.length === 0 ? (
          <EmptyState
            variant="searching"
            title="Your agent hasn't surfaced matching roles yet"
            description={
              data.empty_state_reasons?.top_jobs ||
              "Upload your active resume and click Run Pipeline Now to discover and score matching India jobs."
            }
            action={
              data.latest_run?.status === "FAILED" &&
              /resume|facts ledger/i.test(data.latest_run.errors?.[0] || "") ? (
                <Link
                  to="/resumes"
                  className="inline-block rounded-lg bg-[#6A00D4] hover:bg-[#5500AA] text-white px-5 py-2 text-xs font-semibold shadow-purple"
                >
                  Upload Master Resume
                </Link>
              ) : (
                <button
                  type="button"
                  onClick={() => runMutation.mutate()}
                  className="rounded-lg bg-[#6A00D4] hover:bg-[#5500AA] text-white px-5 py-2 text-xs font-semibold shadow-purple"
                >
                  Start Discovery Run
                </button>
              )
            }
          />
        ) : (
          <>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              {recentJobs.map((job) => (
                <JobCard
                  key={job.id}
                  job={job}
                  isBookmarked={bookmarkedIds.includes(job.id)}
                  onToggleBookmark={toggleBookmark}
                  onViewDetails={(jobId) => navigate(`/jobs?jobId=${jobId}`)}
                />
              ))}
            </div>
            <div className="text-center pt-1">
              <Link
                to="/jobs"
                className="text-sm font-semibold text-[#6A00D4] dark:text-[#D8B4FE] underline underline-offset-4 hover:text-[#5500AA]"
              >
                View all
              </Link>
            </div>
          </>
        )}
      </section>

      {/* Top Companies Hiring Now Strip (derived from real discovered jobs) */}
      {topCompanies.length > 0 && (
        <section className="py-5 border-y border-[#EDE5FA] dark:border-[#2A2442] text-center space-y-4">
          <p className="text-xs font-semibold text-[#6B647A] dark:text-slate-400">
            Top companies in your discovered feed
          </p>
          <div className="flex flex-wrap items-center justify-center gap-x-10 gap-y-3">
            {topCompanies.map((company) => (
              <button
                key={company}
                type="button"
                onClick={() => navigate(`/jobs?q=${encodeURIComponent(company)}`)}
                className="text-base font-extrabold tracking-tight text-[#4B445C]/80 dark:text-slate-300 hover:text-[#6A00D4] transition"
              >
                {company}
              </button>
            ))}
          </div>
        </section>
      )}

      {/* Funnel & Fit Score Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <section className="jobspot-card p-5">
          <h3 className="text-sm font-bold mb-3 text-[#2D3436] dark:text-white">Application Funnel</h3>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.funnel}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.18} />
                <XAxis dataKey="stage" fontSize={12} />
                <YAxis allowDecimals={false} fontSize={12} />
                <Tooltip />
                <Bar dataKey="count" fill="#6A00D4" radius={[8, 8, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>

        <section className="jobspot-card p-5">
          <h3 className="text-sm font-bold mb-3 text-[#2D3436] dark:text-white">Fit Score Distribution</h3>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.score_distribution}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.18} />
                <XAxis dataKey="bucket" fontSize={12} />
                <YAxis allowDecimals={false} fontSize={12} />
                <Tooltip />
                <Bar dataKey="count" fill="#00CEC9" radius={[8, 8, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>
      </div>

      {/* Source Health & Search Audit */}
      <section className="jobspot-card p-5 space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-bold text-[#2D3436] dark:text-white">Source Health &amp; Search Audit</h3>
          <span className="text-xs text-[#636E72]">{data.empty_state_reasons?.jobs}</span>
        </div>
        {(data.source_health ?? []).length === 0 ? (
          <EmptyState
            compact
            variant="searching"
            title="No search audit recorded yet"
            description={
              data.empty_state_reasons?.jobs ||
              "No search queries executed yet. Click 'Run Pipeline Now' to inspect portal health."
            }
          />
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
            {data.source_health.map((src) => (
              <div
                key={src.source}
                className="rounded-xl border border-[#A29BFE]/25 bg-[#F3F0FF]/40 dark:bg-[#221E38] p-3 text-xs space-y-1"
              >
                <div className="flex items-center justify-between">
                  <span className="font-semibold">{src.source}</span>
                  <StatusBadge value={src.status} />
                </div>
                <p className="text-[#636E72] dark:text-slate-400">
                  {src.queries} query(s) • {src.results} raw hit(s)
                </p>
                {src.last_error && (
                  <p className="text-[#FF7675] truncate" title={src.last_error}>
                    {src.last_error}
                  </p>
                )}
              </div>
            ))}
          </div>
        )}
        {(searchLogQuery.data ?? []).length > 0 && (
          <details className="text-xs">
            <summary className="cursor-pointer text-[#6C5CE7] font-semibold">
              View Search Query Log ({searchLogQuery.data!.length} entries)
            </summary>
            <div className="mt-2 max-h-48 overflow-y-auto divide-y divide-slate-100 dark:divide-slate-800">
              {searchLogQuery.data!.map((row) => (
                <div key={row.id} className="py-1.5 flex items-center justify-between gap-2">
                  <span className="truncate">
                    <strong>[{row.source}]</strong> {row.keyword}
                  </span>
                  <span className="shrink-0 text-[#636E72]">
                    {row.results_count} hits ({row.status})
                  </span>
                </div>
              ))}
            </div>
          </details>
        )}
      </section>

      {/* Critic Quality & Weekly Insights */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <section className="jobspot-card p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-[#2D3436] dark:text-white">
              A5 Critic Quality &amp; A3 A/B Variants
            </h3>
            {(data.critic_summary?.needs_manual_review ?? 0) > 0 && (
              <StatusBadge value="NEEDS_MANUAL_REVIEW" />
            )}
          </div>
          <div className="grid grid-cols-2 gap-3 text-xs">
            <div className="rounded-xl bg-[#F3F0FF]/70 dark:bg-[#221E38] p-3">
              <p className="font-semibold mb-1">Avg Critic Scores</p>
              {Object.entries(data.critic_summary?.avg_by_artifact ?? {}).length === 0 ? (
                <p className="text-[#636E72]">No critiques recorded yet.</p>
              ) : (
                Object.entries(data.critic_summary?.avg_by_artifact ?? {}).map(([art, avg]) => (
                  <p key={art}>
                    {art}: <strong>{avg}/100</strong>
                  </p>
                ))
              )}
            </div>
            <div className="rounded-xl bg-[#F3F0FF]/70 dark:bg-[#221E38] p-3">
              <p className="font-semibold mb-1">Resume A/B Conversion</p>
              {["A", "B"].map((v) => {
                const vs = data.variant_stats?.[v];
                return (
                  <p key={v}>
                    Variant {v}: {vs?.total ?? 0} apps ({vs?.rate ?? 0}% response)
                  </p>
                );
              })}
            </div>
          </div>
        </section>

        <section className="jobspot-card p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-bold text-[#2D3436] dark:text-white">
              A1 Closed-Loop Weekly Insights
            </h3>
            <button
              type="button"
              onClick={() => insightMutation.mutate()}
              disabled={insightMutation.isPending}
              className="rounded-full border border-[#6C5CE7]/40 text-[#6C5CE7] px-3 py-1 text-xs font-semibold hover:bg-[#F3F0FF]"
            >
              {insightMutation.isPending ? "Analyzing..." : "Generate Weekly Insights"}
            </button>
          </div>
          {!data.latest_weekly_insight ? (
            <EmptyState
              compact
              variant="coach"
              title="No weekly feedback report yet"
              description="Click Generate Weekly Insights to analyze reply conversion across score bands and resume variants."
            />
          ) : (
            <div className="text-xs space-y-2">
              <div className="flex items-center justify-between">
                <span className="font-semibold">
                  Week {data.latest_weekly_insight.week} (
                  {data.latest_weekly_insight.report.total_jobs_analyzed ?? 0} jobs)
                </span>
                {data.latest_weekly_insight.approved ? (
                  <StatusBadge value="PASS" />
                ) : (
                  <button
                    type="button"
                    onClick={() => approveInsightMutation.mutate(data.latest_weekly_insight!.id)}
                    className="rounded-full bg-[#00B894] text-white px-3 py-1 text-[11px] font-semibold"
                  >
                    Approve Proposal
                  </button>
                )}
              </div>
              <ul className="list-disc pl-4 space-y-1 text-[#636E72] dark:text-slate-300">
                {(data.latest_weekly_insight.report.proposed_changes ?? []).map((p, idx) => (
                  <li key={idx}>{p}</li>
                ))}
              </ul>
            </div>
          )}
        </section>
      </div>
      {/* Layout A: 4-Column Lavender Footer */}
      <footer className="rounded-2xl bg-[#F6F2FC] dark:bg-[#171525] border border-[#EDE5FA] dark:border-[#2A2442] p-6 sm:p-8">
        <div className="grid grid-cols-2 md:grid-cols-4 gap-6 text-xs">
          <div className="col-span-2 md:col-span-1 space-y-2">
            <div className="flex items-center gap-2">
              <div className="h-7 w-7 rounded-md bg-[#6A00D4] text-white font-extrabold text-[11px] flex items-center justify-center">
                JP
              </div>
              <span className="text-sm font-bold text-[#6A00D4] dark:text-[#D8B4FE]">JobPilot</span>
            </div>
            <p className="text-[#6B647A] dark:text-slate-400 leading-relaxed">
              Autonomous job discovery, Facts-Ledger resume tailoring, and draft-first outreach.
            </p>
            <p className="text-[11px] text-[#6B647A]">Mode: {automation?.scheduler_state || "LOCAL"}</p>
          </div>

          <div className="space-y-2">
            <h4 className="font-bold text-[#6A00D4] dark:text-[#D8B4FE]">Quick Link</h4>
            <ul className="space-y-1.5 text-[#6B647A] dark:text-slate-400">
              <li><Link to="/" className="hover:text-[#6A00D4]">Dashboard</Link></li>
              <li><Link to="/jobs" className="hover:text-[#6A00D4]">Job Search</Link></li>
              <li><Link to="/applications" className="hover:text-[#6A00D4]">Tracker</Link></li>
              <li><Link to="/runs" className="hover:text-[#6A00D4]">Run History</Link></li>
            </ul>
          </div>

          <div className="space-y-2">
            <h4 className="font-bold text-[#6A00D4] dark:text-[#D8B4FE]">Candidate</h4>
            <ul className="space-y-1.5 text-[#6B647A] dark:text-slate-400">
              <li><Link to="/resumes" className="hover:text-[#6A00D4]">Master Resume</Link></li>
              <li><Link to="/interview-coach" className="hover:text-[#6A00D4]">Interview Coach</Link></li>
              <li><Link to="/story-bank" className="hover:text-[#6A00D4]">Story Bank</Link></li>
              <li><Link to="/learning-hub" className="hover:text-[#6A00D4]">Learning Hub</Link></li>
            </ul>
          </div>

          <div className="space-y-2">
            <h4 className="font-bold text-[#6A00D4] dark:text-[#D8B4FE]">Tools &amp; Safety</h4>
            <ul className="space-y-1.5 text-[#6B647A] dark:text-slate-400">
              <li><Link to="/approval-queue" className="hover:text-[#6A00D4]">Approval Queue</Link></li>
              <li><Link to="/replies" className="hover:text-[#6A00D4]">Replies</Link></li>
              <li><Link to="/freelance" className="hover:text-[#6A00D4]">Freelance Bids</Link></li>
              <li><Link to="/settings" className="hover:text-[#6A00D4]">Settings</Link></li>
            </ul>
          </div>
        </div>
      </footer>
    </div>
  );
}
