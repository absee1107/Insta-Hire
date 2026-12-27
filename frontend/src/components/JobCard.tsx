import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Bookmark, CheckCircle2, ExternalLink, FileText, Loader2, MailPlus, MapPin, Search, Send } from "lucide-react";
import { Link } from "react-router-dom";
import { api, downloadProtectedFile } from "../api/client";
import { useToast } from "../hooks/useToast";
import type { JobListItem } from "../types/api";
import { MatchRing } from "./MatchRing";
import { StatusBadge } from "./StatusBadge";

interface JobCardProps {
  job: JobListItem;
  onViewDetails: (jobId: number) => void;
  isBookmarked?: boolean;
  onToggleBookmark?: (jobId: number) => void;
}

export function JobCard({ job, onViewDetails, isBookmarked = false, onToggleBookmark }: JobCardProps) {
  const queryClient = useQueryClient();
  const { pushToast } = useToast();

  const [manualEmail, setManualEmail] = useState(job.recruiter_email || "");
  const [showEmailPrompt, setShowEmailPrompt] = useState(false);
  const [smtpModalOpen, setSmtpModalOpen] = useState(false);
  const [smtpToInput, setSmtpToInput] = useState(job.recruiter_email || "");
  const [smtpError, setSmtpError] = useState<string | null>(null);
  const [searchFallbackUrl, setSearchFallbackUrl] = useState<string | null>(null);

  const findContactMutation = useMutation({
    mutationFn: () => api.findJobContact(job.id),
    onSuccess: (res) => {
      if (res.found && res.email) {
        setManualEmail(res.email);
        setSmtpToInput(res.email);
        setSearchFallbackUrl(null);
        pushToast(res.message, "success");
        void queryClient.invalidateQueries({ queryKey: ["jobs"] });
        void queryClient.invalidateQueries({ queryKey: ["dashboard-jobs-preview"] });
      } else {
        setSearchFallbackUrl(res.search_url || null);
        pushToast(res.message, "info");
      }
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const monogram = (job.company_name || "JP")
    .split(/\s+/)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase() || "")
    .join("");

  const isRemote =
    job.location.toLowerCase().includes("remote") ||
    job.work_mode.toLowerCase().includes("remote");
  const modeTag = job.work_mode || (isRemote ? "Remote" : "Full-Time");
  const stage = job.workflow_stage || (job.status === "SHORTLISTED" ? "Ready_For_Draft" : "Discovered");
  const needsManualEmail = showEmailPrompt || stage === "Needs_Email_Manual_Entry";

  const draftMutation = useMutation({
    mutationFn: (overrideEmail?: string) =>
      api.createJobOutlookDraft(job.id, overrideEmail?.trim() || undefined),
    onSuccess: (res) => {
      setShowEmailPrompt(false);
      if (!res.opened_in_outlook && res.eml_path) {
        const safeName = `${job.company_name}_${job.title}`.replace(/[^a-zA-Z0-9_-]+/g, "_");
        void downloadProtectedFile(
          `/files?path=${encodeURIComponent(res.eml_path)}`,
          `Draft_${safeName}.eml`
        ).catch((err: Error) => pushToast(err.message || "Failed to download .eml draft.", "error"));
      }
      pushToast(
        res.opened_in_outlook
          ? "Outlook Draft Opened. Please review and send."
          : res.message,
        res.opened_in_outlook || res.eml_path ? "success" : "info"
      );
      void queryClient.invalidateQueries({ queryKey: ["jobs"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard-jobs-preview"] });
      void queryClient.invalidateQueries({ queryKey: ["applications"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
    },
    onError: (err: Error) => {
      if (/missing recipient|manual_entry/i.test(err.message)) {
        setShowEmailPrompt(true);
      }
      pushToast(`Error: ${err.message || "Missing HR Email or Attachments."}`, "error");
      void queryClient.invalidateQueries({ queryKey: ["jobs"] });
    },
  });

  const markSentMutation = useMutation({
    mutationFn: async () => {
      if (!job.application_id) throw new Error("Application bundle not created yet.");
      return api.markApplicationSent(job.application_id);
    },
    onSuccess: () => {
      pushToast("Marked as Sent and synced to Master Excel.", "success");
      void queryClient.invalidateQueries({ queryKey: ["jobs"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard-jobs-preview"] });
      void queryClient.invalidateQueries({ queryKey: ["applications"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const smtpMutation = useMutation({
    mutationFn: () =>
      api.sendJobSmtp(job.id, {
        to_addr: smtpToInput.trim() || manualEmail.trim() || undefined,
        confirm_send: true,
      }),
    onMutate: () => setSmtpError(null),
    onSuccess: (res) => {
      setSmtpError(null);
      setSmtpModalOpen(false);
      pushToast(res.message || "Sent directly via SMTP.", "success");
      void queryClient.invalidateQueries({ queryKey: ["jobs"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard-jobs-preview"] });
      void queryClient.invalidateQueries({ queryKey: ["applications"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
    },
    onError: (err: Error) => {
      setSmtpError(err.message);
      pushToast(err.message, "error");
    },
  });

  const canDraft =
    stage !== "Sent" && (job.status === "SHORTLISTED" || job.application_id !== null);

  const isGreenPill =
    modeTag.toLowerCase().includes("part") ||
    modeTag.toLowerCase().includes("contract") ||
    modeTag.toLowerCase().includes("freelance");
  const salaryLabel =
    job.salary_text?.trim() ||
    (job.benchmark_p50 ? `~${job.benchmark_p50} LPA (P50)` : "Competitive");

  return (
    <article className="reference-job-card p-5 flex flex-col justify-between gap-3.5">
      {/* Top Row: Title + Bookmark */}
      <div className="space-y-2">
        <div className="flex items-start justify-between gap-2">
          <h3 className="font-bold text-[15px] leading-snug text-[#1F1B2E] dark:text-white line-clamp-2">
            {job.title}
          </h3>
          <button
            type="button"
            onClick={() => onToggleBookmark?.(job.id)}
            aria-label={isBookmarked ? `Remove bookmark for ${job.title}` : `Bookmark ${job.title}`}
            className={`p-1.5 rounded-lg shrink-0 transition ${
              isBookmarked
                ? "text-[#6A00D4] bg-[#EDE5FA]"
                : "text-[#6B647A] hover:text-[#6A00D4] hover:bg-[#EDE5FA]/60"
            }`}
          >
            <Bookmark className={`h-4 w-4 ${isBookmarked ? "fill-[#6A00D4]" : ""}`} />
          </button>
        </div>

        {/* Tag Pill + Salary */}
        <div className="flex flex-wrap items-center gap-2 text-[11px]">
          <span
            className={`px-2 py-0.5 rounded font-bold uppercase tracking-wide ${
              isGreenPill
                ? "bg-[#DCFCE7] text-[#15803D] dark:bg-emerald-950/60 dark:text-emerald-300"
                : "bg-[#EDE5FA] text-[#6A00D4] dark:bg-[#2E1F47] dark:text-[#D8B4FE]"
            }`}
          >
            {modeTag}
          </span>
          <span className="text-[#6B647A] dark:text-slate-400 truncate">
            Salary: {salaryLabel}
          </span>
        </div>
      </div>

      {/* Company Row + Compact Match Ring */}
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <div className="h-10 w-10 rounded-lg bg-white dark:bg-[#29234A] border border-[#EDE5FA] dark:border-slate-700 text-[#6A00D4] dark:text-[#B88CEB] font-extrabold text-xs flex items-center justify-center shrink-0 shadow-soft">
            {monogram || "JP"}
          </div>
          <div className="min-w-0">
            <p className="text-sm font-semibold text-[#1F1B2E] dark:text-white truncate">
              {job.company_name}
            </p>
            <p className="inline-flex items-center gap-1 text-xs text-[#6B647A] dark:text-slate-400 truncate">
              <MapPin className="h-3 w-3 text-[#6A00D4] shrink-0" />
              <span className="truncate">{job.location || "India"}</span>
            </p>
          </div>
        </div>
        <MatchRing score={job.fit_score} size={42} />
      </div>

      {/* Source / ATS / Status Row */}
      <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
        <span className="px-2.5 py-0.5 rounded-full bg-white dark:bg-[#221E38] border border-[#EDE5FA] dark:border-slate-700 text-[#6B647A] dark:text-slate-300 font-medium">
          {job.source_portal}
        </span>
        {job.ats_score !== null && job.ats_score !== undefined && (
          <span className="px-2.5 py-0.5 rounded-full bg-[#DCFCE7] text-[#15803D] dark:bg-emerald-950/60 dark:text-emerald-300 font-semibold">
            ATS {job.ats_score} ({job.resume_variant ?? "A"})
          </span>
        )}
        {stage !== "Discovered" && <StatusBadge value={stage} />}
      </div>

      {job.recruiter_email && (
        <div className="rounded-lg bg-[#F3F0FF]/50 dark:bg-[#221E38] px-3 py-2 text-xs">
          <span className="font-semibold">{job.recruiter_email}</span>
          {job.source_email_url ? (
            <a
              href={job.source_email_url}
              target="_blank"
              rel="noreferrer"
              className="ml-2 text-[#6C5CE7] dark:text-[#A29BFE] hover:underline"
            >
              {job.email_source || "source"} ({job.email_confidence || "unrated"})
            </a>
          ) : (
            <span className="ml-2 text-[#636E72]">No verified email source</span>
          )}
        </div>
      )}

      {needsManualEmail && canDraft && (
        <div className="space-y-1.5 rounded-xl bg-[#FFF9EB] dark:bg-[#2A2318] border border-[#FDCB6E]/60 p-2.5">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (!manualEmail.trim()) {
                pushToast("Enter an HR / recruiter email address first.", "error");
                return;
              }
              draftMutation.mutate(manualEmail.trim());
            }}
            className="flex items-center gap-2"
          >
            <input
              type="email"
              value={manualEmail}
              onChange={(e) => setManualEmail(e.target.value)}
              placeholder="Enter HR email (e.g. hr@company.com)"
              aria-label={`HR email for ${job.title}`}
              className="flex-1 min-w-0 bg-white dark:bg-[#171525] border border-[#E2E8F0] dark:border-slate-700 rounded-lg px-2.5 py-1.5 text-xs focus:outline-none focus:border-[#40189D]"
            />
            <button
              type="submit"
              disabled={draftMutation.isPending}
              className="rounded-lg bg-[#40189D] hover:bg-[#31107E] text-white px-3 py-1.5 text-[11px] font-semibold shrink-0 whitespace-nowrap"
            >
              {draftMutation.isPending ? "Saving..." : "Save & Draft"}
            </button>
          </form>
          <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
            <button
              type="button"
              disabled={findContactMutation.isPending}
              onClick={() => findContactMutation.mutate()}
              className="inline-flex items-center gap-1 font-semibold text-[#40189D] dark:text-[#B88CEB] hover:underline disabled:opacity-60"
            >
              {findContactMutation.isPending ? (
                <Loader2 className="h-3 w-3 animate-spin" />
              ) : (
                <Search className="h-3 w-3" />
              )}
              <span>{findContactMutation.isPending ? "Searching..." : "Find HR Email"}</span>
            </button>
            {searchFallbackUrl && (
              <a
                href={searchFallbackUrl}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 font-semibold text-[#45A5FF] hover:underline"
              >
                <span>Search Google</span>
                <ExternalLink className="h-3 w-3" />
              </a>
            )}
          </div>
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-[#EBEEF5] dark:border-slate-800">
        <button
          type="button"
          onClick={() => onViewDetails(job.id)}
          className="rounded-lg border border-[#D9D5EC] bg-white dark:bg-[#221E38] text-[#40189D] dark:text-[#D8B4FE] px-3 py-2 text-xs font-semibold hover:bg-[#F4F2FC] transition whitespace-nowrap"
        >
          View details
        </button>

        {stage === "Draft_Popup_Opened" && job.application_id ? (
          <button
            type="button"
            disabled={markSentMutation.isPending}
            onClick={() => markSentMutation.mutate()}
            className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-lg bg-[#1AC973] hover:bg-[#15B064] text-white px-3 py-2 text-xs font-semibold shadow-soft transition whitespace-nowrap"
          >
            <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
            <span>{markSentMutation.isPending ? "Saving..." : "Mark as Sent"}</span>
          </button>
        ) : canDraft ? (
          <button
            type="button"
            disabled={draftMutation.isPending}
            onClick={() => draftMutation.mutate(manualEmail.trim() || undefined)}
            className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-lg bg-[#40189D] hover:bg-[#31107E] disabled:opacity-60 text-white px-3 py-2 text-xs font-semibold shadow-purple transition whitespace-nowrap"
          >
            {draftMutation.isPending ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin shrink-0" />
            ) : (
              <MailPlus className="h-3.5 w-3.5 shrink-0" />
            )}
            <span>{draftMutation.isPending ? "Drafting..." : "Draft in Outlook"}</span>
          </button>
        ) : (
          <button
            type="button"
            onClick={() => onViewDetails(job.id)}
            className="flex-1 rounded-lg bg-[#40189D] hover:bg-[#31107E] text-white px-3 py-2 text-xs font-semibold shadow-purple transition whitespace-nowrap"
          >
            Apply now
          </button>
        )}

        {canDraft && (
          <button
            type="button"
            onClick={() => {
              setSmtpError(null);
              setSmtpToInput(manualEmail.trim() || job.recruiter_email || "");
              setSmtpModalOpen(true);
            }}
            title="Confirm & Send directly via SMTP with Resume & Cover Letter"
            className="inline-flex items-center justify-center gap-1 rounded-lg border border-[#D4C2F2] bg-white dark:bg-[#221E38] text-[#6A00D4] dark:text-[#D8B4FE] px-2.5 py-2 text-xs font-semibold hover:bg-[#EDE5FA]/60 transition"
          >
            <Send className="h-3.5 w-3.5" />
            <span>Send SMTP</span>
          </button>
        )}

        {job.application_id && (
          <Link
            to={`/applications/${job.application_id}`}
            title="Tailor Resume & Open Application Bundle"
            aria-label={`Open application bundle for ${job.title}`}
            className="inline-flex items-center justify-center h-8 w-8 rounded-lg border border-[#D4C2F2] bg-white dark:bg-[#221E38] text-[#6A00D4] hover:bg-[#EDE5FA]/60 transition"
          >
            <FileText className="h-3.5 w-3.5" />
          </Link>
        )}
      </div>

      {smtpModalOpen && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
        >
          <div className="w-full max-w-md rounded-2xl bg-white dark:bg-[#171525] p-5 shadow-xl border border-[#A29BFE]/40 space-y-3">
            <h4 className="text-sm font-bold text-[#2D3436] dark:text-white">
              Confirm Direct SMTP Send
            </h4>
            <p className="text-xs text-[#636E72] dark:text-slate-300">
              Verify recruiter domain email, subject, and attachments before sending:
            </p>
            <div className="space-y-2 text-xs">
              <div>
                <label className="block font-semibold mb-1">Recipient (Domain / JD Email)</label>
                <input
                  type="email"
                  value={smtpToInput}
                  onChange={(e) => setSmtpToInput(e.target.value)}
                  placeholder="hr@company.com"
                  className="w-full rounded-lg border border-[#E2E8F0] dark:border-slate-700 bg-transparent px-3 py-1.5"
                />
              </div>
              <p>
                <strong>Subject:</strong> Application for {job.title}
              </p>
              <p>
                <strong>Attachments:</strong> Tailored Resume DOCX + Cover Letter DOCX
              </p>
              {smtpError && (
                <p className="rounded-lg bg-[#FF7675]/15 text-[#C0392B] dark:text-red-300 px-3 py-2">
                  {smtpError}
                </p>
              )}
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setSmtpModalOpen(false)}
                className="rounded-full border border-slate-300 dark:border-slate-700 px-4 py-1.5 text-xs font-semibold"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={smtpMutation.isPending}
                onClick={() => smtpMutation.mutate()}
                className="rounded-full bg-[#6C5CE7] hover:bg-[#5A4BCC] text-white px-4 py-1.5 text-xs font-semibold"
              >
                {smtpMutation.isPending ? "Sending..." : "Confirm & Send SMTP"}
              </button>
            </div>
          </div>
        </div>
      )}
    </article>
  );
}
