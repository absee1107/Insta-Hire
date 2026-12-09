import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ShieldAlert } from "lucide-react";
import { api } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import { useToast } from "../hooks/useToast";
import type { CandidateProfile, SettingsResponse } from "../types/api";

export function Settings() {
  const queryClient = useQueryClient();
  const { pushToast } = useToast();
  const settingsQuery = useQuery({ queryKey: ["settings"], queryFn: api.getSettings });

  const [sendMode, setSendMode] = useState<"DRAFT_ONLY" | "AUTO_SEND">("DRAFT_ONLY");
  const [maxJobs, setMaxJobs] = useState(15);
  const [maxEmails, setMaxEmails] = useState(10);
  const [scheduleCron, setScheduleCron] = useState("0 7 * * *");
  const [profile, setProfile] = useState<CandidateProfile>({
    full_name: "",
    email: "",
    phone: "",
    linkedin_url: "",
    city: "",
    total_exp_years: 0,
    notice_days: 30,
    expected_ctc: "",
    target_roles: [],
    excluded_companies: [],
  });
  const [rolesText, setRolesText] = useState("");
  const [excludedText, setExcludedText] = useState("");
  const [confirmAutoModal, setConfirmAutoModal] = useState(false);

  useEffect(() => {
    if (!settingsQuery.data) return;
    const d = settingsQuery.data;
    setSendMode(d.send_mode);
    setMaxJobs(d.max_jobs_per_run);
    setMaxEmails(d.max_emails_per_day);
    setScheduleCron(d.schedule_cron);
    setProfile(d.profile);
    setRolesText(d.profile.target_roles.join(", "));
    setExcludedText(d.profile.excluded_companies.join(", "));
  }, [settingsQuery.data]);

  const saveMutation = useMutation({
    mutationFn: (payload: Partial<SettingsResponse>) => api.updateSettings(payload),
    onSuccess: () => {
      pushToast("Settings & candidate profile saved.", "success");
      void queryClient.invalidateQueries({ queryKey: ["settings"] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const handleToggleMode = (nextMode: "DRAFT_ONLY" | "AUTO_SEND") => {
    if (nextMode === "AUTO_SEND" && sendMode !== "AUTO_SEND") {
      setConfirmAutoModal(true);
      return;
    }
    setSendMode(nextMode);
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    saveMutation.mutate({
      send_mode: sendMode,
      max_jobs_per_run: maxJobs,
      max_emails_per_day: maxEmails,
      schedule_cron: scheduleCron,
      profile: {
        ...profile,
        target_roles: rolesText
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
        excluded_companies: excludedText
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
      },
    });
  };

  if (settingsQuery.isLoading) {
    return <p className="text-sm text-slate-500">Loading settings...</p>;
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-6 max-w-4xl">
      <div>
        <h2 className="text-2xl font-bold tracking-tight">Settings &amp; Candidate Profile</h2>
        <p className="text-sm text-slate-500">
          Configure SEND_MODE, limits, schedule, and Section 2 candidate details. Secrets remain
          masked on the server.
        </p>
      </div>

      <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-4">
        <h3 className="text-sm font-semibold">Credential Status (Server-side Masked)</h3>
        <div className="flex flex-wrap gap-4 text-xs">
          <span>
            API Key: <StatusBadge value={settingsQuery.data?.api_key_status} />
          </span>
          <span>
            Gemini Key: <StatusBadge value={settingsQuery.data?.gemini_api_key_status} />
          </span>
          <span>Model: {settingsQuery.data?.gemini_model || "Not set (offline fallback)"}</span>
          <span>Mail Provider: {settingsQuery.data?.mail_provider}</span>
        </div>
      </section>

      <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-4">
        <h3 className="text-sm font-semibold">Execution &amp; Safety</h3>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-sm">
          <div>
            <label className="block text-xs font-medium mb-1">SEND_MODE</label>
            <div className="flex gap-2">
              {(["DRAFT_ONLY", "AUTO_SEND"] as const).map((mode) => (
                <button
                  key={mode}
                  type="button"
                  onClick={() => handleToggleMode(mode)}
                  className={`rounded-lg px-3 py-1.5 text-xs font-semibold border ${
                    sendMode === mode
                      ? mode === "AUTO_SEND"
                        ? "bg-amber-600 text-white border-amber-700"
                        : "bg-brand-600 text-white border-brand-700"
                      : "border-slate-300 dark:border-slate-700"
                  }`}
                >
                  {mode}
                </button>
              ))}
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Schedule (Cron IST)</label>
            <input
              type="text"
              value={scheduleCron}
              onChange={(e) => setScheduleCron(e.target.value)}
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5"
            />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Max Jobs Per Run</label>
            <input
              type="number"
              min={1}
              max={100}
              value={maxJobs}
              onChange={(e) => setMaxJobs(Number(e.target.value))}
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5"
            />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Max Emails Per Day</label>
            <input
              type="number"
              min={1}
              max={50}
              value={maxEmails}
              onChange={(e) => setMaxEmails(Number(e.target.value))}
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5"
            />
          </div>
        </div>
      </section>

      <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-4">
        <h3 className="text-sm font-semibold">Candidate Master Profile (Section 2)</h3>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-sm">
          <input
            placeholder="Full name"
            value={profile.full_name}
            onChange={(e) => setProfile({ ...profile, full_name: e.target.value })}
            className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5"
          />
          <input
            placeholder="Sender Email"
            value={profile.email}
            onChange={(e) => setProfile({ ...profile, email: e.target.value })}
            className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5"
          />
          <input
            placeholder="Phone"
            value={profile.phone}
            onChange={(e) => setProfile({ ...profile, phone: e.target.value })}
            className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5"
          />
          <input
            placeholder="LinkedIn URL"
            value={profile.linkedin_url}
            onChange={(e) => setProfile({ ...profile, linkedin_url: e.target.value })}
            className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5"
          />
          <input
            placeholder="Current City"
            value={profile.city}
            onChange={(e) => setProfile({ ...profile, city: e.target.value })}
            className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5"
          />
          <input
            type="number"
            step="0.5"
            placeholder="Total Exp (years)"
            value={profile.total_exp_years}
            onChange={(e) => setProfile({ ...profile, total_exp_years: Number(e.target.value) })}
            className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5"
          />
          <input
            type="number"
            placeholder="Notice Period (days)"
            value={profile.notice_days}
            onChange={(e) => setProfile({ ...profile, notice_days: Number(e.target.value) })}
            className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5"
          />
          <input
            placeholder="Expected CTC"
            value={profile.expected_ctc}
            onChange={(e) => setProfile({ ...profile, expected_ctc: e.target.value })}
            className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5"
          />
        </div>
        <div className="space-y-3 text-sm">
          <div>
            <label className="block text-xs font-medium mb-1">
              Target Roles (comma-separated)
            </label>
            <input
              value={rolesText}
              onChange={(e) => setRolesText(e.target.value)}
              placeholder="GenAI Solution Architect, Lead Data Scientist, Databricks Architect"
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5"
            />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">
              Excluded Companies (comma-separated)
            </label>
            <input
              value={excludedText}
              onChange={(e) => setExcludedText(e.target.value)}
              placeholder="Current Employer, Spam Agency"
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5"
            />
          </div>
        </div>
      </section>

      <button
        type="submit"
        disabled={saveMutation.isPending}
        className="rounded-lg bg-brand-600 hover:bg-brand-700 text-white px-5 py-2 text-sm font-semibold"
      >
        {saveMutation.isPending ? "Saving..." : "Save Settings"}
      </button>

      {confirmAutoModal && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
        >
          <div className="w-full max-w-md rounded-xl bg-white dark:bg-slate-900 p-6 shadow-xl border border-slate-200 dark:border-slate-800 space-y-4">
            <div className="flex items-center gap-2 text-amber-600 font-semibold">
              <ShieldAlert className="h-5 w-5" />
              <h3>Enable AUTO_SEND Mode?</h3>
            </div>
            <p className="text-sm text-slate-600 dark:text-slate-300">
              Emails will only be auto-sent when ALL 8 gates (G1–G8) pass, including HIGH contact
              confidence and Fit Score &gt;= 80. Recruiter replies are still NEVER auto-sent.
            </p>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setConfirmAutoModal(false)}
                className="rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-sm"
              >
                Keep DRAFT_ONLY
              </button>
              <button
                type="button"
                onClick={() => {
                  setSendMode("AUTO_SEND");
                  setConfirmAutoModal(false);
                }}
                className="rounded-lg bg-amber-600 text-white px-4 py-1.5 text-sm font-semibold"
              >
                Confirm AUTO_SEND
              </button>
            </div>
          </div>
        </div>
      )}
    </form>
  );
}
