import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Edit3, RefreshCw, XCircle } from "lucide-react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { FitScoreBar } from "../components/FitScoreBar";
import { StatusBadge } from "../components/StatusBadge";
import { useToast } from "../hooks/useToast";

export function ApprovalQueue() {
  const queryClient = useQueryClient();
  const { pushToast } = useToast();
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editBody, setEditBody] = useState("");
  const [editSubject, setEditSubject] = useState("");

  const appsQuery = useQuery({
    queryKey: ["applications", "approval-queue"],
    queryFn: () => api.listApplications({ status: "DRAFTED", size: 50 }),
  });

  const detailQueries = useQuery({
    queryKey: ["approval-details", appsQuery.data?.items.map((a) => a.id)],
    queryFn: async () => {
      const items = appsQuery.data?.items ?? [];
      return Promise.all(items.map((item) => api.getApplication(item.id)));
    },
    enabled: Boolean(appsQuery.data?.items.length),
  });

  const sendMutation = useMutation({
    mutationFn: ({ appId, subject, body }: { appId: number; subject?: string; body?: string }) =>
      api.sendDraft(appId, subject || body ? { subject, body } : undefined),
    onSuccess: () => {
      pushToast("Email approved and sent.", "success");
      setEditingId(null);
      void queryClient.invalidateQueries({ queryKey: ["applications"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const regenMutation = useMutation({
    mutationFn: (appId: number) => api.regenerateApplication(appId),
    onSuccess: () => {
      pushToast("Draft regenerated.", "success");
      void queryClient.invalidateQueries({ queryKey: ["applications"] });
      void queryClient.invalidateQueries({ queryKey: ["approval-details"] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const rejectMutation = useMutation({
    mutationFn: (appId: number) =>
      api.patchApplication(appId, { status: "CLOSED", reason: "Rejected in Approval Queue" }),
    onSuccess: () => {
      pushToast("Application closed.", "info");
      void queryClient.invalidateQueries({ queryKey: ["applications"] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  if (appsQuery.isLoading || detailQueries.isLoading) {
    return <p className="text-sm text-slate-500">Loading approval queue...</p>;
  }

  const bundles = detailQueries.data ?? [];

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-2xl font-bold tracking-tight">Approval Queue</h2>
        <p className="text-sm text-slate-500">
          Review drafts, inspect G1–G8 send gates, edit, regenerate, or approve &amp; send.
        </p>
      </div>

      {bundles.length === 0 ? (
        <div className="rounded-lg border border-dashed border-slate-300 dark:border-slate-700 p-8 text-center text-sm text-slate-500">
          No pending drafts in queue.
        </div>
      ) : (
        <div className="space-y-4">
          {bundles.map((app) => {
            const draft = app.emails.find((e) => e.direction === "OUT" && e.status === "DRAFT");
            if (!draft) return null;
            const gates = draft.gate_results.gates ?? {};
            const isEditing = editingId === app.id;

            return (
              <div
                key={app.id}
                className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <Link
                      to={`/applications/${app.id}`}
                      className="text-base font-bold text-brand-600 hover:underline"
                    >
                      {app.company_name} — {app.job_title}
                    </Link>
                    <p className="text-xs text-slate-500">
                      To: {draft.to_addr || "No email found (portal only)"}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <FitScoreBar score={app.fit_score} />
                    <StatusBadge value={app.contact_confidence || "NONE"} />
                    {app.needs_manual_review && <StatusBadge value="NEEDS_MANUAL_REVIEW" />}
                  </div>
                </div>

                <div className="flex flex-wrap gap-1.5">
                  {Object.entries(gates).map(([gateName, gateInfo]) => (
                    <span
                      key={gateName}
                      className={`rounded px-2 py-0.5 text-[11px] font-medium ${
                        gateInfo.passed
                          ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-200"
                          : "bg-red-100 text-red-800 dark:bg-red-950/60 dark:text-red-200"
                      }`}
                    >
                      {gateName}: {gateInfo.passed ? "PASS" : "FAIL"}
                    </span>
                  ))}
                </div>

                {isEditing ? (
                  <div className="space-y-2">
                    <input
                      type="text"
                      value={editSubject}
                      onChange={(e) => setEditSubject(e.target.value)}
                      className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5 text-sm"
                    />
                    <textarea
                      rows={7}
                      value={editBody}
                      onChange={(e) => setEditBody(e.target.value)}
                      className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-sm"
                    />
                  </div>
                ) : (
                  <div className="rounded-lg bg-slate-50 dark:bg-slate-800/50 p-3 space-y-1">
                    <p className="text-xs font-semibold">{draft.subject}</p>
                    <pre className="whitespace-pre-wrap font-sans text-xs text-slate-700 dark:text-slate-300">
                      {draft.body}
                    </pre>
                  </div>
                )}

                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    disabled={!draft.to_addr || sendMutation.isPending}
                    onClick={() =>
                      sendMutation.mutate({
                        appId: app.id,
                        subject: isEditing ? editSubject : undefined,
                        body: isEditing ? editBody : undefined,
                      })
                    }
                    className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white px-3 py-1.5 text-xs font-semibold"
                  >
                    <Check className="h-3.5 w-3.5" />
                    <span>Approve & Send</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      if (isEditing) {
                        setEditingId(null);
                      } else {
                        setEditingId(app.id);
                        setEditSubject(draft.subject);
                        setEditBody(draft.body);
                      }
                    }}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs font-medium"
                  >
                    <Edit3 className="h-3.5 w-3.5" />
                    <span>{isEditing ? "Cancel Edit" : "Edit"}</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => regenMutation.mutate(app.id)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs font-medium"
                  >
                    <RefreshCw className="h-3.5 w-3.5" />
                    <span>Regenerate</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => rejectMutation.mutate(app.id)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-red-300 text-red-700 dark:border-red-800 dark:text-red-300 px-3 py-1.5 text-xs font-medium"
                  >
                    <XCircle className="h-3.5 w-3.5" />
                    <span>Reject</span>
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
