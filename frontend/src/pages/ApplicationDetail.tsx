import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "react-router-dom";
import { RefreshCw, Send } from "lucide-react";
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

  const detailQuery = useQuery({
    queryKey: ["application-detail", appId],
    queryFn: () => api.getApplication(appId),
    enabled: Number.isFinite(appId),
  });

  const patchMutation = useMutation({
    mutationFn: (payload: { status?: string; remarks?: string }) =>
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
      pushToast("Draft sent!", "success");
      void queryClient.invalidateQueries({ queryKey: ["application-detail", appId] });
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
          <StatusBadge value={app.status} />
          <button
            type="button"
            onClick={() => regenMutation.mutate()}
            disabled={regenMutation.isPending}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs font-medium"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            <span>Regenerate</span>
          </button>
          <button
            type="button"
            onClick={() => sendMutation.mutate()}
            disabled={sendMutation.isPending || app.email_status === "SENT" || !app.contact_email}
            className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 disabled:opacity-50 text-white px-3 py-1.5 text-xs font-semibold"
          >
            <Send className="h-3.5 w-3.5" />
            <span>Approve & Send</span>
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
              type="text"
              value={remarks}
              onChange={(e) => setRemarks(e.target.value)}
              placeholder={app.remarks || "Add remarks..."}
              className="flex-1 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-2.5 py-1.5 text-xs"
            />
            <button
              type="button"
              onClick={() => patchMutation.mutate({ remarks })}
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

      <section className="space-y-2">
        <h3 className="text-sm font-semibold">Tailored Resume Diff</h3>
        <DiffViewer baseText={app.base_resume_text} tailoredText={app.tailored_resume_text} />
      </section>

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
    </div>
  );
}
