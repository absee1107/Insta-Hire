import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCheck, Send } from "lucide-react";
import { api } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import { useToast } from "../hooks/useToast";
import { formatIstTimestamp } from "../lib/format";

export function Replies() {
  const queryClient = useQueryClient();
  const { pushToast } = useToast();

  const repliesQuery = useQuery({
    queryKey: ["replies"],
    queryFn: api.listReplies,
  });

  const handledMutation = useMutation({
    mutationFn: (id: number) => api.markReplyHandled(id),
    onSuccess: () => {
      pushToast("Marked reply as handled.", "success");
      void queryClient.invalidateQueries({ queryKey: ["replies"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const sendReplyMutation = useMutation({
    mutationFn: (emailId: number) => api.sendEmail(emailId),
    onSuccess: () => {
      pushToast("Reply sent.", "success");
      void queryClient.invalidateQueries({ queryKey: ["replies"] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  if (repliesQuery.isLoading) {
    return <p className="text-sm text-slate-500">Loading replies...</p>;
  }

  const replies = repliesQuery.data ?? [];

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-2xl font-bold tracking-tight">Replies Inbox</h2>
        <p className="text-sm text-slate-500">
          Classified recruiter responses and suggested draft replies (never auto-sent).
        </p>
      </div>

      {replies.length === 0 ? (
        <div className="rounded-lg border border-dashed border-slate-300 dark:border-slate-700 p-8 text-center text-sm text-slate-500">
          No recruiter replies or bounces recorded yet.
        </div>
      ) : (
        <div className="space-y-4">
          {replies.map((rep) => (
            <div
              key={rep.id}
              className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-3"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="font-semibold text-base">
                    {rep.company_name} — {rep.job_title}
                  </h3>
                  <p className="text-xs text-slate-500">
                    From: {rep.from_addr} • {formatIstTimestamp(rep.occurred_at)}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge value={rep.event_type} />
                  <span className="text-xs text-slate-500">{rep.next_action}</span>
                </div>
              </div>

              <p className="text-sm">{rep.summary}</p>

              {rep.suggested_draft && (
                <div className="rounded-lg bg-slate-50 dark:bg-slate-800/60 p-3 space-y-2">
                  <p className="text-xs font-semibold text-slate-500">
                    Suggested Draft Reply: {rep.suggested_draft.subject}
                  </p>
                  <pre className="whitespace-pre-wrap font-sans text-xs text-slate-700 dark:text-slate-300">
                    {rep.suggested_draft.body}
                  </pre>
                  <button
                    type="button"
                    onClick={() => sendReplyMutation.mutate(rep.suggested_draft!.id)}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 text-white px-3 py-1.5 text-xs font-semibold"
                  >
                    <Send className="h-3.5 w-3.5" />
                    <span>Approve & Send Reply</span>
                  </button>
                </div>
              )}

              {rep.next_action !== "Handled" && (
                <button
                  type="button"
                  onClick={() => handledMutation.mutate(rep.id)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs font-medium"
                >
                  <CheckCheck className="h-3.5 w-3.5" />
                  <span>Mark Handled</span>
                </button>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
