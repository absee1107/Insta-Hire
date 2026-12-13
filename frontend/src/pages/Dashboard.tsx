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
  Inbox,
  Layers,
  Play,
  RefreshCw,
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
  const [showSplash, setShowSplash] = useState(false);

  const statsQuery = useQuery({
    queryKey: ["dashboard-stats"],
    queryFn: api.dashboardStats,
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
      pushToast(`Run #${run.id} finished (${run.status})`, "success");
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
            <p className="text-xs">
              Gmail OAuth:{" "}
              <strong>{automation.gmail_configured ? "Connected" : "Token not configured"}</strong>
            </p>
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
            : "Backend unreachable on port 8000. Start the backend server (uvicorn app.main:app --port 8000) or Docker Compose."}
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
      label: "Total Matched Jobs",
      value: data.kpis.found ?? 0,
      icon: Briefcase,
      accentBg: "bg-[#00CEC9]/15 text-[#008E8A] dark:text-[#00CEC9]",
      border: "border-t-4 border-t-[#00CEC9]",
    },
    {
      label: "Shortlisted",
      value: data.kpis.shortlisted ?? 0,
      icon: Sparkles,
      accentBg: "bg-[#A29BFE]/20 text-[#6C5CE7] dark:text-[#A29BFE]",
      border: "border-t-4 border-t-[#A29BFE]",
    },
    {
      label: "Drafts Ready",
      value: data.kpis.drafts ?? 0,
      icon: FileEdit,
      accentBg: "bg-[#FDCB6E]/25 text-[#9B6200] dark:text-[#FDCB6E]",
      border: "border-t-4 border-t-[#FDCB6E]",
    },
    {
      label: "Applications Sent",
      value: data.kpis.sent ?? 0,
      icon: CheckCircle2,
      accentBg: "bg-[#55EFC4]/25 text-[#007B5E] dark:text-[#55EFC4]",
      border: "border-t-4 border-t-[#55EFC4]",
    },
    {
      label: "Unread Replies",
      value: data.kpis.replies ?? 0,
      icon: Inbox,
      accentBg: "bg-[#FF7675]/20 text-[#C0392B] dark:text-[#FF7675]",
      border: "border-t-4 border-t-[#FF7675]",
    },
  ];

  const bulletIcons = [Target, Send, Layers, Clock, BookOpen];
  const recentJobs = jobsPreviewQuery.data?.items ?? [];
  const automation = automationQuery.data;
  const cronParts = automation?.schedule_cron.split(" ") ?? [];
  const initialTime =
    cronParts.length === 5 && /^\d+$/.test(cronParts[0]) && /^\d+$/.test(cronParts[1])
      ? `${cronParts[1].padStart(2, "0")}:${cronParts[0].padStart(2, "0")}`
      : "07:00";

  return (
    <div className="space-y-6">
      {showSplash && (
        <WelcomeSplash candidateName={candidateName} onDismiss={() => setShowSplash(false)} />
      )}

      {/* Jobspot Greeting Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl sm:text-3xl font-extrabold tracking-tight text-[#2D3436] dark:text-white">
            Hello, {firstName} 👋
          </h2>
          <p className="text-sm text-[#636E72] dark:text-slate-400 mt-0.5">
            You have {dueCardsCount} flashcard review(s) and {followUpsCount} follow-up(s) today.{" "}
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
            className="h-10 w-10 rounded-full bg-[#6C5CE7]/15 text-[#6C5CE7] dark:text-[#A29BFE] font-bold text-sm flex items-center justify-center hover:bg-[#6C5CE7] hover:text-white transition"
          >
            {firstName[0]?.toUpperCase() || "S"}
          </button>
          <button
            type="button"
            onClick={() => runMutation.mutate()}
            disabled={runMutation.isPending}
            className="inline-flex items-center gap-2 rounded-full bg-[#6C5CE7] hover:bg-[#5A4BCC] disabled:opacity-60 text-white px-6 py-2.5 text-sm font-semibold shadow-purple transition"
          >
            <Play className="h-4 w-4" />
            <span>{runMutation.isPending ? "Running..." : "Run Pipeline Now"}</span>
          </button>
        </div>
      </div>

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

      {/* Top Colorful Accent Widgets */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4">
        {kpiCards.map(({ label, value, icon: Icon, accentBg, border }) => (
          <div key={label} className={`jobspot-card p-4 ${border} flex flex-col justify-between gap-2`}>
            <div className="flex items-center justify-between">
              <p className="text-[11px] font-semibold text-[#636E72] uppercase">{label}</p>
              <span className={`h-8 w-8 rounded-xl flex items-center justify-center ${accentBg}`}>
                <Icon className="h-4 w-4" />
              </span>
            </div>
            <p className="text-2xl font-extrabold tabular-nums text-[#2D3436] dark:text-white">{value}</p>
          </div>
        ))}
      </div>

      {/* Recent Job Matches (Jobspot Card Grid) */}
      <section className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-base font-bold text-[#2D3436] dark:text-white">Recent Job Matches</h3>
            <p className="text-xs text-[#636E72]">{data.empty_state_reasons?.sent}</p>
          </div>
          <Link to="/jobs" className="text-xs font-semibold text-[#6C5CE7] hover:underline">
            Explore all jobs →
          </Link>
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
              <button
                type="button"
                onClick={() => runMutation.mutate()}
                className="rounded-full bg-[#6C5CE7] hover:bg-[#5A4BCC] text-white px-5 py-2 text-xs font-semibold shadow-purple"
              >
                Start Discovery Run
              </button>
            }
          />
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {recentJobs.map((job) => (
              <JobCard
                key={job.id}
                job={job}
                onViewDetails={(jobId) => navigate(`/jobs?jobId=${jobId}`)}
              />
            ))}
          </div>
        )}
      </section>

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
                <Bar dataKey="count" fill="#6C5CE7" radius={[8, 8, 0, 0]} />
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
    </div>
  );
}
