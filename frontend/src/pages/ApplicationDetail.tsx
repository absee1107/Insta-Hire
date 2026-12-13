import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "react-router-dom";
import { Link } from "react-router-dom";
import { BookOpen, CheckCircle2, ExternalLink, MailPlus, RefreshCw, Send, Sparkles } from "lucide-react";
import { api } from "../api/client";
import { ChangeTimeline } from "../components/ChangeTimeline";
import { DiffViewer } from "../components/DiffViewer";
import { EmailPreview } from "../components/EmailPreview";
import { FileLinks } from "../components/FileLinks";
import { FitScoreBar } from "../components/FitScoreBar";
import { StatusBadge } from "../components/StatusBadge";
import { useToast } from "../hooks/useToast";

export function ApplicationDetail() {
  const { id } = useParams();
  const appId = Number(id);
  const queryClient = useQueryClient();
  const { pushToast } = useToast();
  const [remarks, setRemarks] = useState("");
  const [offerAmount, setOfferAmount] = useState("");
  const [confirmSendOpen, setConfirmSendOpen] = useState(false);

  const detailQuery = useQuery({
    queryKey: ["application-detail", appId],
    queryFn: () => api.getApplication(appId),
    enabled: Number.isFinite(appId),
  });

  const patchMutation = useMutation({
    mutationFn: (payload: { status?: string; remarks?: string; offer_amount?: number }) =>
      api.patchApplication(appId, payload),
    onSuccess: () => {
      pushToast("Application updated.", "success");
      void queryClient.invalidateQueries({ queryKey: ["application-detail", appId] });
      void queryClient.invalidateQueries({ queryKey: ["applications"] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const regenMutation = useMutation({
    mutationFn: () => api.regenerateApplication(appId),
    onSuccess: () => {
      pushToast("Tailored bundle regenerated.", "success");
      void queryClient.invalidateQueries({ queryKey: ["application-detail", appId] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const sendMutation = useMutation({
    mutationFn: () => api.sendDraft(appId),
    onSuccess: () => {
      setConfirmSendOpen(false);
      pushToast("Draft sent!", "success");
      void queryClient.invalidateQueries({ queryKey: ["application-detail", appId] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const outlookDraftMutation = useMutation({
    mutationFn: () => api.createOutlookDraft(appId),
    onSuccess: (res) => {
      pushToast(
        res.created_in_outlook
          ? "Saved draft in local Microsoft Outlook (Attachments included)."
          : `Saved locally (${res.error || "Outlook desktop unavailable"}).`,
        res.created_in_outlook ? "success" : "info"
      );
      void queryClient.invalidateQueries({ queryKey: ["application-detail", appId] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const openOutlookMutation = useMutation({
    mutationFn: () => api.openOutlookDraft(appId),
    onSuccess: (res) => {
      pushToast(
        res.opened ? "Opened draft in Outlook." : res.error || "Could not open Outlook draft.",
        res.opened ? "success" : "info"
      );
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const markSentMutation = useMutation({
    mutationFn: () => api.markApplicationSent(appId),
    onSuccess: () => {
      pushToast("Marked as Sent and synced to Master Excel.", "success");
      void queryClient.invalidateQueries({ queryKey: ["application-detail", appId] });
      void queryClient.invalidateQueries({ queryKey: ["applications"] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  if (detailQuery.isLoading) {
    return <p className="text-sm text-slate-500">Loading application detail...</p>;
  }
  if (detailQuery.isError || !detailQuery.data) {
    return <p className="text-sm text-red-600">Application not found.</p>;
  }

  const app = detailQuery.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold">
            {app.company_name} — {app.job_title}
          </h2>
          <p className="text-sm text-slate-500">
            {app.location} • Contact: {app.contact_email || "Portal apply only"}{" "}
            {app.contact_confidence && <StatusBadge value={app.contact_confidence} />}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <FitScoreBar score={app.fit_score} />
          <StatusBadge value={app.workflow_stage || app.status} />
          <StatusBadge value={app.status} />
          <Link
            to={`/interview-coach?jobId=${app.job_id}`}
            className="inline-flex items-center gap-1.5 rounded-full border border-[#6C5CE7]/40 text-[#6C5CE7] px-3 py-1.5 text-xs font-semibold hover:bg-[#F3F0FF]"
          >
            <Sparkles className="h-3.5 w-3.5" />
            <span>Practice Interview</span>
          </Link>
          <Link
            to={`/learning-hub?tab=playbooks&company=${encodeURIComponent(app.company_name)}&jobId=${app.job_id}`}
            className="inline-flex items-center gap-1.5 rounded-full border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs font-semibold hover:bg-slate-50 dark:hover:bg-slate-800"
          >
            <BookOpen className="h-3.5 w-3.5" />
            <span>Playbook &amp; Study</span>
          </Link>
          <button
            type="button"
            onClick={() => outlookDraftMutation.mutate()}
            disabled={outlookDraftMutation.isPending}
            className="inline-flex items-center gap-1.5 rounded-full border border-[#FDCB6E] bg-[#FDCB6E]/20 text-[#8A5A00] dark:text-[#FDCB6E] px-3 py-1.5 text-xs font-semibold"
          >
            <MailPlus className="h-3.5 w-3.5" />
            <span>Save Outlook Draft</span>
          </button>
          <button
            type="button"
            onClick={() => openOutlookMutation.mutate()}
            disabled={openOutlookMutation.isPending}
            className="inline-flex items-center gap-1.5 rounded-full border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs font-semibold"
          >
            <ExternalLink className="h-3.5 w-3.5" />
            <span>Open Draft in Outlook</span>
          </button>
          <button
            type="button"
            onClick={() => markSentMutation.mutate()}
            disabled={markSentMutation.isPending || app.email_status === "SENT"}
            className="inline-flex items-center gap-1.5 rounded-full border border-[#00B894] text-[#007B5E] dark:text-[#55EFC4] disabled:opacity-50 px-3 py-1.5 text-xs font-semibold"
          >
            <CheckCircle2 className="h-3.5 w-3.5" />
            <span>Mark as Sent</span>
          </button>
          <button
            type="button"
            onClick={() => regenMutation.mutate()}
            disabled={regenMutation.isPending}
            className="inline-flex items-center gap-1.5 rounded-full border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs font-medium"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            <span>Regenerate</span>
          </button>
          <button
            type="button"
            onClick={() => setConfirmSendOpen(true)}
            disabled={sendMutation.isPending || app.email_status === "SENT" || !app.contact_email}
            className="inline-flex items-center gap-1.5 rounded-full bg-[#6C5CE7] hover:bg-[#5A4BCC] disabled:opacity-50 text-white px-4 py-1.5 text-xs font-semibold shadow-purple"
          >
            <Send className="h-3.5 w-3.5" />
            <span>Approve &amp; Send</span>
          </button>
        </div>
      </div>

      <section className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-2">
          <h3 className="text-sm font-semibold">Matched Skills vs Gaps</h3>
          <p className="text-xs">
            <strong className="text-emerald-600">Matched:</strong>{" "}
            {app.matched_skills.join(", ") || "None"}
          </p>
          <p className="text-xs">
            <strong className="text-amber-600">Gaps (excluded from claims):</strong>{" "}
            {app.gaps.join(", ") || "None"}
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-2">
          <h3 className="text-sm font-semibold">Update Status / Remarks</h3>
          <div className="flex flex-wrap gap-2">
            <select
              value={app.status}
              onChange={(e) => patchMutation.mutate({ status: e.target.value })}
              aria-label="Application status"
              className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-2.5 py-1.5 text-xs"
            >
              {["DRAFTED", "APPLIED", "RESPONDED", "INTERVIEW", "REJECTED", "OFFER", "CLOSED"].map(
                (st) => (
                  <option key={st} value={st}>
                    {st}
                  </option>
                )
              )}
            </select>
            <input
              type="number"
              step="0.5"
              value={offerAmount}
              onChange={(e) => setOfferAmount(e.target.value)}
              placeholder="Offer LPA (optional)"
              className="w-36 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-2.5 py-1.5 text-xs"
            />
            <input
              type="text"
              value={remarks}
              onChange={(e) => setRemarks(e.target.value)}
              placeholder={app.remarks || "Add remarks..."}
              className="flex-1 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-2.5 py-1.5 text-xs"
            />
            <button
              type="button"
              onClick={() =>
                patchMutation.mutate({
                  remarks: remarks || undefined,
                  offer_amount: offerAmount ? Number(offerAmount) : undefined,
                })
              }
              className="rounded-lg bg-slate-900 dark:bg-slate-700 text-white px-3 py-1.5 text-xs font-medium"
            >
              Save
            </button>
          </div>
        </div>
      </section>

      <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-3">
        <h3 className="text-sm font-semibold">Artifacts</h3>
        <FileLinks documents={app.documents} />
      </section>

      <section className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 text-xs space-y-1.5">
          <h3 className="text-sm font-semibold">A2 Company Recon Brief</h3>
          {app.company_brief?.why_now ? (
            <>
              <p>{app.company_brief.why_now}</p>
              <p>
                <strong>AI Stack:</strong>{" "}
                {(app.company_brief.ai_stack_signals ?? []).join(", ") || "—"}
              </p>
              <p>
                <strong>Interview Style:</strong> {app.company_brief.interview_style_signal}
              </p>
              <p className="text-emerald-700 dark:text-emerald-300">
                <strong>Hook:</strong> {(app.company_brief.personalization_hooks ?? [])[0]}
              </p>
            </>
          ) : (
            <p className="text-slate-500">No company brief generated.</p>
          )}
        </div>

        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 text-xs space-y-1.5">
          <h3 className="text-sm font-semibold">
            A3 ATS A/B Simulator (Winner: {app.resume_variant ?? "—"})
          </h3>
          {(app.ats_reports ?? []).length === 0 ? (
            <p className="text-slate-500">No ATS A/B reports yet.</p>
          ) : (
            app.ats_reports!.map((r) => (
              <p key={r.variant}>
                <strong>Variant {r.variant}:</strong> {r.score}/100 (KW {r.keyword_score}, Fmt{" "}
                {r.format_score}, Sec {r.section_score}, Quant {r.quantification_score})
              </p>
            ))
          )}
        </div>

        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 text-xs space-y-1.5">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold">A4 Salary Benchmark</h3>
            {app.negotiation_flag && <StatusBadge value={app.negotiation_flag} />}
          </div>
          {app.salary_benchmark?.status === "OK" ? (
            <>
              <p>
                P25: {app.salary_benchmark.p25} | P50: {app.salary_benchmark.p50} | P75:{" "}
                {app.salary_benchmark.p75} {app.salary_benchmark.currency}
              </p>
              <p className="text-slate-500">Source: {app.salary_benchmark.source}</p>
            </>
          ) : (
            <p className="text-slate-500">
              {app.salary_benchmark?.status || "Insufficient_Data"} — enter Offer LPA above when
              an offer arrives to run Negotiation Prep.
            </p>
          )}
          {app.negotiation_prep?.target_counter && (
            <p className="text-emerald-700 dark:text-emerald-300">
              <strong>Target Counter:</strong> {app.negotiation_prep.target_counter}
            </p>
          )}
        </div>
      </section>

      {(app.critiques ?? []).length > 0 && (
        <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-2">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold">A5 Critic Quality Gate</h3>
            {app.needs_manual_review && <StatusBadge value="NEEDS_MANUAL_REVIEW" />}
          </div>
          <div className="flex flex-wrap gap-2 text-xs">
            {app.critiques!.map((cr, idx) => (
              <div
                key={idx}
                className="rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-1.5"
              >
                <strong>{cr.artifact}</strong>: {cr.score}/100 (loop {cr.loop_count}){" "}
                <StatusBadge value={cr.passed ? "PASS" : "ERROR"} />
                {cr.failures.length > 0 && (
                  <span className="ml-1 text-red-600">{cr.failures.join("; ")}</span>
                )}
              </div>
            ))}
          </div>
        </section>
      )}

      <section className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold">JD-Scoped Resume Diff</h3>
          {app.tailoring_diff?.fabrication_guard && (
            <div className="flex items-center gap-2 text-xs">
              <span className="text-slate-500">
                Template: {app.tailoring_diff.template_label || app.tailoring_diff.template_used}
              </span>
              <StatusBadge value={app.tailoring_diff.fabrication_guard} />
            </div>
          )}
        </div>
        {app.tailoring_diff?.summary_rewrite && (
          <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 text-xs space-y-2">
            <p>
              <strong>Summary Before:</strong> {app.tailoring_diff.summary_rewrite.before}
            </p>
            <p className="text-emerald-700 dark:text-emerald-300">
              <strong>Summary After:</strong> {app.tailoring_diff.summary_rewrite.after}
            </p>
          </div>
        )}
        <DiffViewer baseText={app.base_resume_text} tailoredText={app.tailored_resume_text} />
      </section>

      {app.interview_prep && (app.interview_prep.technical_questions?.length ?? 0) > 0 && (
        <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-base font-semibold">
              Stage 6.5 — Interview Prep ({app.interview_prep.role_archetype})
            </h3>
            <span className="text-xs text-slate-500">
              Also exported as InterviewPrep DOCX in Artifacts above
            </span>
          </div>

          <div className="space-y-2">
            <h4 className="text-xs font-semibold uppercase text-slate-500">
              Role-Specific Technical Questions ({app.interview_prep.technical_questions?.length})
            </h4>
            <ul className="space-y-2 text-xs">
              {app.interview_prep.technical_questions?.map((item, idx) => (
                <li key={idx} className="rounded-lg bg-slate-50 dark:bg-slate-800/60 p-3">
                  <p className="font-semibold">
                    Q{idx + 1} [{item.skill}]: {item.question}
                  </p>
                  <p className="text-slate-500 mt-1">Story anchor: {item.resume_story}</p>
                </li>
              ))}
            </ul>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
            <div>
              <h4 className="font-semibold uppercase text-slate-500 mb-1">System Design</h4>
              <ul className="list-disc pl-4 space-y-1">
                {app.interview_prep.system_design_questions?.map((q, i) => (
                  <li key={i}>{q}</li>
                ))}
              </ul>
            </div>
            <div>
              <h4 className="font-semibold uppercase text-slate-500 mb-1">Behavioral</h4>
              <ul className="list-disc pl-4 space-y-1">
                {app.interview_prep.behavioral_questions?.map((q, i) => (
                  <li key={i}>{q}</li>
                ))}
              </ul>
            </div>
          </div>

          {(app.interview_prep.gap_drill_questions?.length ?? 0) > 0 && (
            <div className="text-xs space-y-1">
              <h4 className="font-semibold uppercase text-slate-500">
                Gap-Drill &amp; STAR Cheat Sheet
              </h4>
              {app.interview_prep.gap_drill_questions?.map((g, i) => (
                <p key={i}>
                  <strong>[{g.gap}]</strong> {g.question}
                </p>
              ))}
            </div>
          )}

          {(app.interview_prep.questions_to_ask?.length ?? 0) > 0 && (
            <div className="text-xs">
              <h4 className="font-semibold uppercase text-slate-500 mb-1">
                Questions to Ask Interviewer
              </h4>
              <ul className="list-disc pl-4 space-y-1">
                {app.interview_prep.questions_to_ask?.map((q, i) => (
                  <li key={i}>{q}</li>
                ))}
              </ul>
            </div>
          )}
        </section>
      )}

      {app.cover_letter_text && (
        <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-2">
          <h3 className="text-sm font-semibold">Cover Letter Preview</h3>
          <pre className="whitespace-pre-wrap font-sans text-sm text-slate-700 dark:text-slate-300">
            {app.cover_letter_text}
          </pre>
        </section>
      )}

      <section className="space-y-3">
        <h3 className="text-sm font-semibold">Emails & Drafts</h3>
        {app.emails.map((email) => (
          <EmailPreview key={email.id} email={email} />
        ))}
      </section>

      <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-3">
        <h3 className="text-sm font-semibold">Change Timeline</h3>
        <ChangeTimeline items={app.timeline} />
      </section>

      {/* Task 22 Safety Confirmation Gate Modal */}
      {confirmSendOpen && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
        >
          <div className="w-full max-w-md rounded-2xl bg-white dark:bg-[#171525] p-6 shadow-purple-lg border border-[#A29BFE]/30 space-y-4">
            <h3 className="text-base font-bold text-[#2D3436] dark:text-white">
              Confirm Email Dispatch
            </h3>
            <p className="text-xs text-[#636E72] dark:text-slate-300 leading-relaxed">
              Confirm send to <strong>{app.contact_email}</strong> for role{" "}
              <strong>
                {app.job_title} ({app.company_name})
              </strong>
              ? Tailored Resume and Cover Letter will be attached.
            </p>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setConfirmSendOpen(false)}
                className="rounded-full px-4 py-1.5 text-xs font-semibold border border-slate-300 dark:border-slate-700"
              >
                Cancel (Keep Draft)
              </button>
              <button
                type="button"
                disabled={sendMutation.isPending}
                onClick={() => sendMutation.mutate()}
                className="rounded-full px-5 py-1.5 text-xs bg-[#6C5CE7] hover:bg-[#5A4BCC] text-white font-semibold shadow-purple"
              >
                {sendMutation.isPending ? "Sending..." : "Confirm & Send"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
