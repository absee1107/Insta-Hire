import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, FileText, Loader2, MailPlus, MapPin, Send } from "lucide-react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { useToast } from "../hooks/useToast";
import type { JobListItem } from "../types/api";
import { MatchRing } from "./MatchRing";
import { StatusBadge } from "./StatusBadge";

interface JobCardProps {
  job: JobListItem;
  onViewDetails: (jobId: number) => void;
}

export function JobCard({ job, onViewDetails }: JobCardProps) {
  const queryClient = useQueryClient();
  const { pushToast } = useToast();

  const [manualEmail, setManualEmail] = useState(job.recruiter_email || "");
  const [showEmailPrompt, setShowEmailPrompt] = useState(false);
  const [smtpModalOpen, setSmtpModalOpen] = useState(false);
  const [smtpToInput, setSmtpToInput] = useState(job.recruiter_email || "");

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
      pushToast(
        res.opened_in_outlook
          ? "Outlook Draft Opened. Please review and send."
          : res.message,
        res.opened_in_outlook ? "success" : "info"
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
    onSuccess: (res) => {
      setSmtpModalOpen(false);
      pushToast(res.message || "Sent directly via SMTP.", "success");
      void queryClient.invalidateQueries({ queryKey: ["jobs"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard-jobs-preview"] });
      void queryClient.invalidateQueries({ queryKey: ["applications"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const canDraft =
    stage !== "Sent" && (job.status === "SHORTLISTED" || job.application_id !== null);

  return (
    <article className="jobspot-card jobspot-card-interactive p-5 flex flex-col justify-between gap-4">
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-start gap-3 min-w-0">
          <div className="h-11 w-11 rounded-xl bg-[#EAE5FF] dark:bg-[#29234A] text-[#6C5CE7] dark:text-[#A29BFE] font-bold text-sm flex items-center justify-center shrink-0">
            {monogram || "JP"}
          </div>
          <div className="min-w-0">
            <h3 className="font-semibold text-[15px] leading-snug text-[#2D3436] dark:text-white truncate">
              {job.title}
            </h3>
            <p className="text-xs text-[#636E72] dark:text-slate-400 truncate mt-0.5">
              {job.company_name}
            </p>
            <p className="inline-flex items-center gap-1 text-xs text-[#636E72] dark:text-slate-400 mt-1">
              <MapPin className="h-3 w-3 text-[#6C5CE7]" />
              <span className="truncate">{job.location || "India"}</span>
            </p>
          </div>
        </div>
        <MatchRing score={job.fit_score} />
      </div>

      <div className="flex flex-wrap items-center gap-1.5">
        <span
          className={`px-3 py-1 rounded-full text-[11px] font-semibold ${
            isRemote
              ? "bg-[#00CEC9]/15 text-[#008E8A] dark:text-[#00CEC9]"
              : "bg-[#A29BFE]/20 text-[#5A4BCC] dark:text-[#A29BFE]"
          }`}
        >
          {modeTag}
        </span>
        <span className="px-3 py-1 rounded-full text-[11px] font-medium bg-[#F3F0FF] text-[#6C5CE7] dark:bg-[#29234A] dark:text-[#A29BFE]">
          {job.source_portal}
        </span>
        {job.ats_score !== null && job.ats_score !== undefined && (
          <span className="px-3 py-1 rounded-full text-[11px] font-semibold bg-[#55EFC4]/25 text-[#007B5E] dark:text-[#55EFC4]">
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
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!manualEmail.trim()) {
              pushToast("Enter an HR / recruiter email address first.", "error");
              return;
            }
            draftMutation.mutate(manualEmail.trim());
          }}
          className="flex items-center gap-2 rounded-xl bg-[#FFF8E7] dark:bg-[#2A2318] border border-[#FDCB6E]/60 px-2.5 py-2"
        >
          <input
            type="email"
            value={manualEmail}
            onChange={(e) => setManualEmail(e.target.value)}
            placeholder="Enter HR email (e.g. hr@company.com)"
            aria-label={`HR email for ${job.title}`}
            className="flex-1 min-w-0 bg-white dark:bg-[#171525] border border-[#E2E8F0] dark:border-slate-700 rounded-lg px-2.5 py-1 text-xs focus:outline-none focus:border-[#6C5CE7]"
          />
          <button
            type="submit"
            disabled={draftMutation.isPending}
            className="rounded-lg bg-[#6C5CE7] hover:bg-[#5A4BCC] text-white px-2.5 py-1 text-[11px] font-semibold shrink-0"
          >
            {draftMutation.isPending ? "Saving..." : "Save & Draft"}
          </button>
        </form>
      )}

      <div className="flex flex-wrap items-center justify-between gap-2 pt-1 border-t border-slate-100 dark:border-slate-800">
        {stage === "Draft_Popup_Opened" && job.application_id ? (
          <button
            type="button"
            disabled={markSentMutation.isPending}
            onClick={() => markSentMutation.mutate()}
            className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-full bg-[#00B894] hover:bg-[#00A383] text-white px-4 py-2 text-xs font-semibold shadow-soft transition"
          >
            <CheckCircle2 className="h-3.5 w-3.5" />
            <span>{markSentMutation.isPending ? "Saving..." : "Mark as Sent"}</span>
          </button>
        ) : canDraft ? (
          <button
            type="button"
            disabled={draftMutation.isPending}
            onClick={() => draftMutation.mutate(manualEmail.trim() || undefined)}
            className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-full bg-[#6C5CE7] hover:bg-[#5A4BCC] disabled:opacity-60 text-white px-4 py-2 text-xs font-semibold shadow-purple transition"
          >
            {draftMutation.isPending ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <MailPlus className="h-3.5 w-3.5" />
            )}
            <span>{draftMutation.isPending ? "Generating Draft..." : "Draft in Outlook"}</span>
          </button>
        ) : (
          <button
            type="button"
            onClick={() => onViewDetails(job.id)}
            className="flex-1 rounded-full bg-[#6C5CE7] hover:bg-[#5A4BCC] text-white px-4 py-2 text-xs font-semibold shadow-purple transition"
          >
            View Details
          </button>
        )}

        {canDraft && (
          <button
            type="button"
            onClick={() => {
              setSmtpToInput(manualEmail.trim() || job.recruiter_email || "");
              setSmtpModalOpen(true);
            }}
            title="Confirm & Send directly via SMTP with Resume & Cover Letter"
            className="inline-flex items-center gap-1 rounded-full border border-[#00CEC9]/60 text-[#008E8A] dark:text-[#00CEC9] px-3 py-2 text-xs font-semibold hover:bg-[#00CEC9]/10 transition"
          >
            <Send className="h-3.5 w-3.5" />
            <span>Send SMTP</span>
          </button>
        )}

        <button
          type="button"
          onClick={() => onViewDetails(job.id)}
          className="rounded-full border border-[#6C5CE7]/40 text-[#6C5CE7] dark:text-[#A29BFE] px-3 py-2 text-xs font-semibold hover:bg-[#F3F0FF] dark:hover:bg-[#29234A] transition"
        >
          Details
        </button>

        {job.application_id && (
          <Link
            to={`/applications/${job.application_id}`}
            title="Tailor Resume & Open Application Bundle"
            aria-label={`Open application bundle for ${job.title}`}
            className="inline-flex items-center justify-center h-9 w-9 rounded-full border border-[#6C5CE7]/40 text-[#6C5CE7] hover:bg-[#F3F0FF] dark:hover:bg-[#29234A] transition"
          >
            <FileText className="h-4 w-4" />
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
