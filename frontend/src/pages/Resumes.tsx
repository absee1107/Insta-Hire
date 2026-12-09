import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Upload } from "lucide-react";
import { api } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import { useToast } from "../hooks/useToast";
import { formatIstTimestamp } from "../lib/format";

export function Resumes() {
  const queryClient = useQueryClient();
  const { pushToast } = useToast();
  const [selectedResumeId, setSelectedResumeId] = useState<number | null>(null);

  const resumesQuery = useQuery({
    queryKey: ["resumes"],
    queryFn: api.listResumes,
  });

  const ledgerQuery = useQuery({
    queryKey: ["resume-ledger", selectedResumeId],
    queryFn: () => api.getResumeLedger(selectedResumeId!),
    enabled: selectedResumeId !== null,
  });

  const uploadMutation = useMutation({
    mutationFn: (file: File) => api.uploadResume(file),
    onSuccess: (res) => {
      pushToast(`Uploaded resume #${res.id} and parsed Facts Ledger.`, "success");
      setSelectedResumeId(res.id);
      void queryClient.invalidateQueries({ queryKey: ["resumes"] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const activateMutation = useMutation({
    mutationFn: (id: number) => api.activateResume(id),
    onSuccess: () => {
      pushToast("Activated resume and synced Facts_Ledger.json.", "success");
      void queryClient.invalidateQueries({ queryKey: ["resumes"] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) uploadMutation.mutate(file);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold tracking-tight">Resumes &amp; Facts Ledger</h2>
          <p className="text-sm text-slate-500">
            Upload your daily resume (.docx, .pdf, .txt) to build the verified Facts Ledger.
          </p>
        </div>

        <label className="inline-flex items-center gap-2 rounded-lg bg-brand-600 hover:bg-brand-700 text-white px-4 py-2 text-sm font-semibold cursor-pointer">
          <Upload className="h-4 w-4" />
          <span>{uploadMutation.isPending ? "Uploading..." : "Upload Resume"}</span>
          <input
            type="file"
            accept=".docx,.pdf,.txt,.md"
            onChange={handleFileChange}
            className="sr-only"
          />
        </label>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <section className="space-y-3">
          <h3 className="text-sm font-semibold">Uploaded Versions</h3>
          {resumesQuery.isLoading ? (
            <p className="text-sm text-slate-500">Loading resumes...</p>
          ) : (resumesQuery.data?.length ?? 0) === 0 ? (
            <div className="rounded-lg border border-dashed border-slate-300 dark:border-slate-700 p-6 text-sm text-slate-500">
              No resume uploaded yet.
            </div>
          ) : (
            resumesQuery.data!.map((res) => (
              <div
                key={res.id}
                className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 flex flex-wrap items-center justify-between gap-3"
              >
                <div>
                  <p className="text-sm font-semibold">
                    {res.file_path.split(/[/\\]/).pop()}
                  </p>
                  <p className="text-xs text-slate-500">
                    Uploaded {formatIstTimestamp(res.uploaded_at)} • SHA {res.sha256.slice(0, 10)}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  {res.is_active ? (
                    <StatusBadge value="ACTIVE" />
                  ) : (
                    <button
                      type="button"
                      onClick={() => activateMutation.mutate(res.id)}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-300 dark:border-slate-700 px-2.5 py-1 text-xs"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      <span>Set Active</span>
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => setSelectedResumeId(res.id)}
                    className="rounded-lg bg-slate-100 dark:bg-slate-800 px-2.5 py-1 text-xs font-medium"
                  >
                    View Ledger
                  </button>
                </div>
              </div>
            ))
          )}
        </section>

        <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-2">
          <h3 className="text-sm font-semibold">Parsed Facts Ledger</h3>
          {selectedResumeId === null ? (
            <p className="text-sm text-slate-500">Select a resume to inspect its Facts Ledger.</p>
          ) : ledgerQuery.isLoading ? (
            <p className="text-sm text-slate-500">Loading Facts Ledger...</p>
          ) : (
            <pre className="whitespace-pre-wrap font-mono text-xs bg-slate-50 dark:bg-slate-950 p-3 rounded-lg max-h-[520px] overflow-y-auto">
              {JSON.stringify(ledgerQuery.data?.ledger ?? {}, null, 2)}
            </pre>
          )}
        </section>
      </div>
    </div>
  );
}
