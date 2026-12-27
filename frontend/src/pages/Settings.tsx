import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { KeyRound, Lock, MailCheck, Plus, ShieldAlert } from "lucide-react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api, getStoredApiKey } from "../api/client";
import { EmailAccountTab } from "../components/EmailAccountTab";
import { StatusBadge } from "../components/StatusBadge";
import { useToast } from "../hooks/useToast";
import type { CandidateProfile, SettingsResponse, UserSearchConfig } from "../types/api";

export function Settings() {
  const queryClient = useQueryClient();
  const { pushToast } = useToast();
  const [searchParams, setSearchParams] = useSearchParams();
  const activeTab = searchParams.get("tab") === "email" ? "email" : "profile";
  const navigate = useNavigate();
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
  const [userConfig, setUserConfig] = useState<UserSearchConfig>({
    search_profiles: [],
    locations: [],
    remote_only_global: true,
    sources_enabled: [],
    daily_limit: 20,
    default_cc: "",
    default_bcc: "",
    cover_letter_template: "",
    email_body_template: "",
  });
  const [locationsText, setLocationsText] = useState("");
  const [newProfileName, setNewProfileName] = useState("");
  const [outlookHealthText, setOutlookHealthText] = useState<string | null>(null);

  useEffect(() => {
    if (!settingsQuery.data) return;
    const d = settingsQuery.data;
    const requestedProfileId = searchParams.get("profileUserId");
    if (
      requestedProfileId &&
      d.user_id &&
      requestedProfileId !== d.user_id &&
      d.role !== "admin"
    ) {
      pushToast("Redirected to your own profile: cross-user editing is forbidden.", "error");
      navigate("/settings", { replace: true });
      return;
    }
    setSendMode(d.send_mode);
    setMaxJobs(d.max_jobs_per_run);
    setMaxEmails(d.max_emails_per_day);
    setScheduleCron(d.schedule_cron);
    setProfile(d.profile);
    setRolesText(d.profile.target_roles.join(", "));
    setExcludedText(d.profile.excluded_companies.join(", "));
    if (d.user_config) {
      setUserConfig(d.user_config);
      setLocationsText(d.user_config.locations.join(", "));
    }
  }, [settingsQuery.data, searchParams, navigate, pushToast]);

  const canEdit = settingsQuery.data?.can_edit !== false;

  const outlookCheckMutation = useMutation({
    mutationFn: api.getOutlookHealth,
    onSuccess: (res) => {
      if (res.outlook_running) {
        const msg = `Connected to ${res.user_email || "Outlook"} (${res.inbox_count ?? 0} inbox items)`;
        setOutlookHealthText(msg);
        pushToast(msg, "success");
      } else {
        const msg = res.message || "Outlook COM unavailable";
        setOutlookHealthText(msg);
        pushToast(msg, "error");
      }
    },
    onError: (err: Error) => {
      setOutlookHealthText(err.message);
      pushToast(err.message, "error");
    },
  });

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
      user_config: {
        ...userConfig,
        locations: locationsText
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
      },
    });
  };

  if (settingsQuery.isLoading) {
    return <p className="text-sm text-slate-500">Loading settings...</p>;
  }

  const tabBar = (
    <div className="inline-flex rounded-lg bg-[#F6F2FC] dark:bg-[#171525] p-1 border border-[#EDE5FA] mb-2">
      <button
        type="button"
        onClick={() => setSearchParams({})}
        className={`rounded-md px-4 py-1.5 text-xs font-semibold transition ${
          activeTab === "profile"
            ? "bg-[#6A00D4] text-white shadow-purple"
            : "text-[#6B647A] hover:text-[#6A00D4]"
        }`}
      >
        Profile &amp; Pipeline
      </button>
      <button
        type="button"
        onClick={() => setSearchParams({ tab: "email" })}
        className={`rounded-md px-4 py-1.5 text-xs font-semibold transition ${
          activeTab === "email"
            ? "bg-[#6A00D4] text-white shadow-purple"
            : "text-[#6B647A] hover:text-[#6A00D4]"
        }`}
      >
        Email &amp; Account
      </button>
    </div>
  );

  if (activeTab === "email") {
    return (
      <div className="space-y-4 max-w-4xl">
        <div>
          <h2 className="text-2xl font-bold tracking-tight text-[#1F1B2E] dark:text-white">
            Settings &amp; Email Accounts
          </h2>
          <p className="text-sm text-[#6B647A]">
            Connect Gmail OAuth or verify your active Local Outlook live session.
          </p>
        </div>
        {tabBar}
        <EmailAccountTab />
      </div>
    );
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-6 max-w-4xl">
      <div>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-2xl font-bold tracking-tight">Settings &amp; Candidate Profile</h2>
          <div className="flex items-center gap-2 text-xs">
            <span className="inline-flex items-center gap-1 rounded-full bg-[#F3F0FF] dark:bg-[#29234A] text-[#6C5CE7] px-3 py-1 font-semibold">
              <Lock className="h-3 w-3" />
              <span>
                RBAC: {settingsQuery.data?.role || "candidate"} ({settingsQuery.data?.user_id || "default-user"})
              </span>
            </span>
            <StatusBadge value={canEdit ? "Self-Editable" : "Read-Only"} />
          </div>
        </div>
        <p className="text-sm text-slate-500">
          Configure SEND_MODE, limits, schedule, and Section 2 self-owned candidate details. Role
          and permission fields are server-locked and secrets remain masked on the server.
        </p>
      </div>

      {tabBar}

      <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold">Credential &amp; LLM Status (Server-side from .env, Masked)</h3>
          <button
            type="button"
            onClick={() => window.dispatchEvent(new CustomEvent("jobpilot:open-api-key-modal"))}
            className="inline-flex items-center gap-1.5 rounded-full border border-[#6C5CE7]/40 text-[#6C5CE7] dark:text-[#A29BFE] px-3 py-1 text-xs font-semibold hover:bg-[#F3F0FF] dark:hover:bg-[#29234A] transition"
          >
            <KeyRound className="h-3.5 w-3.5" />
            <span>{getStoredApiKey() ? "Update API Key" : "Set API Key"}</span>
          </button>
        </div>
        <div className="flex flex-wrap gap-4 text-xs">
          <span>
            API Key: <StatusBadge value={settingsQuery.data?.api_key_status} />
          </span>
          <span>
            LLM Provider: <strong>{settingsQuery.data?.llm_provider || "auto"}</strong>
          </span>
          <span>
            Gemini Key: <StatusBadge value={settingsQuery.data?.gemini_api_key_status} />
          </span>
          <span>Gemini Model: {settingsQuery.data?.gemini_model || "Not set"}</span>
          <span>
            OpenRouter Key: <StatusBadge value={settingsQuery.data?.openrouter_api_key_status} />
          </span>
          <span>OpenRouter Model: {settingsQuery.data?.openrouter_model || "Not set"}</span>
          <span>Mail Provider: {settingsQuery.data?.mail_provider}</span>
        </div>
      </section>

      <fieldset disabled={!canEdit} className="space-y-6 min-w-0">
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

      <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold">Outlook Integration &amp; Outreach Limits</h3>
          <button
            type="button"
            disabled={outlookCheckMutation.isPending}
            onClick={() => outlookCheckMutation.mutate()}
            className="inline-flex items-center gap-1.5 rounded-full border border-[#6C5CE7]/40 text-[#6C5CE7] px-3.5 py-1 text-xs font-semibold hover:bg-[#F3F0FF]"
          >
            <MailCheck className="h-3.5 w-3.5" />
            <span>{outlookCheckMutation.isPending ? "Checking..." : "Verify Outlook Connection"}</span>
          </button>
        </div>
        {outlookHealthText && (
          <p className="text-xs text-[#636E72] dark:text-slate-300 bg-[#F3F0FF]/60 dark:bg-[#221E38] rounded-lg px-3 py-2">
            {outlookHealthText}
          </p>
        )}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-sm">
          <div>
            <label className="block text-xs font-medium mb-1">Daily Application Cap</label>
            <input
              type="number"
              min={1}
              max={100}
              value={userConfig.daily_limit}
              onChange={(e) => setUserConfig({ ...userConfig, daily_limit: Number(e.target.value) })}
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5"
            />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Default CC (Outlook Drafts)</label>
            <input
              type="email"
              value={userConfig.default_cc}
              onChange={(e) => setUserConfig({ ...userConfig, default_cc: e.target.value })}
              placeholder="optional-cc@example.com"
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5"
            />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Default BCC (Outlook Drafts)</label>
            <input
              type="email"
              value={userConfig.default_bcc}
              onChange={(e) => setUserConfig({ ...userConfig, default_bcc: e.target.value })}
              placeholder="optional-bcc@example.com"
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5"
            />
          </div>
        </div>
      </section>

      <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-4">
        <h3 className="text-sm font-semibold">Multi-Profile Search &amp; Geographical Filter</h3>
        <div className="space-y-2.5">
          {userConfig.search_profiles.map((prof, idx) => (
            <div
              key={`${prof.name}-${idx}`}
              className="flex flex-wrap items-center gap-2 rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-2 text-xs"
            >
              <label className="inline-flex items-center gap-2 font-semibold min-w-[220px]">
                <input
                  type="checkbox"
                  checked={prof.enabled}
                  onChange={(e) => {
                    const updated = [...userConfig.search_profiles];
                    updated[idx] = { ...prof, enabled: e.target.checked };
                    setUserConfig({ ...userConfig, search_profiles: updated });
                  }}
                />
                <span>{prof.name}</span>
              </label>
              <input
                value={prof.keywords.join(", ")}
                onChange={(e) => {
                  const updated = [...userConfig.search_profiles];
                  updated[idx] = {
                    ...prof,
                    keywords: e.target.value
                      .split(",")
                      .map((s) => s.trim())
                      .filter(Boolean),
                  };
                  setUserConfig({ ...userConfig, search_profiles: updated });
                }}
                placeholder="Keywords (comma-separated)"
                className="flex-1 min-w-[220px] rounded border border-slate-300 dark:border-slate-700 bg-transparent px-2.5 py-1"
              />
            </div>
          ))}
          <div className="flex flex-wrap gap-2 pt-1">
            <input
              value={newProfileName}
              onChange={(e) => setNewProfileName(e.target.value)}
              placeholder="Add custom search profile (e.g. Head of AI)"
              className="flex-1 min-w-[220px] rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5 text-xs"
            />
            <button
              type="button"
              onClick={() => {
                if (!newProfileName.trim()) return;
                setUserConfig({
                  ...userConfig,
                  search_profiles: [
                    ...userConfig.search_profiles,
                    { name: newProfileName.trim(), keywords: ["GenAI", "SQL", "Power BI"], enabled: true },
                  ],
                });
                setNewProfileName("");
              }}
              className="inline-flex items-center gap-1 rounded-lg border border-[#6C5CE7]/40 text-[#6C5CE7] px-3 py-1.5 text-xs font-semibold hover:bg-[#F3F0FF]"
            >
              <Plus className="h-3.5 w-3.5" />
              <span>Add Profile</span>
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-sm pt-2">
          <div>
            <label className="block text-xs font-medium mb-1">
              Preferred India Locations (comma-separated)
            </label>
            <input
              value={locationsText}
              onChange={(e) => setLocationsText(e.target.value)}
              placeholder="Bengaluru, Hyderabad, Pune, Gurugram, Noida, Mumbai, Chennai"
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5"
            />
          </div>
          <label className="flex items-center gap-2 text-xs font-medium pt-5">
            <input
              type="checkbox"
              checked={userConfig.remote_only_global}
              onChange={(e) =>
                setUserConfig({ ...userConfig, remote_only_global: e.target.checked })
              }
            />
            <span>
              Allow Global Remote jobs (strictly exclude foreign On-site / Hybrid roles)
            </span>
          </label>
        </div>
      </section>

      <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-3">
        <h3 className="text-sm font-semibold">Enabled Job Sources &amp; Freelance Feeds</h3>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2 text-xs">
          {(settingsQuery.data?.portal_catalog ?? []).map((src) => {
            const checked = userConfig.sources_enabled.includes(src.id);
            return (
              <label
                key={src.id}
                className="flex items-start gap-2 rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-2 cursor-pointer"
              >
                <input
                  type="checkbox"
                  checked={checked}
                  onChange={(e) => {
                    const next = e.target.checked
                      ? [...userConfig.sources_enabled, src.id]
                      : userConfig.sources_enabled.filter((x) => x !== src.id);
                    setUserConfig({ ...userConfig, sources_enabled: next });
                  }}
                />
                <div>
                  <span className="font-semibold block">{src.label}</span>
                  <span className="text-[11px] text-slate-500">
                    {src.category} • {src.mode}
                  </span>
                </div>
              </label>
            );
          })}
        </div>
      </section>

      <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-3">
        <h3 className="text-sm font-semibold">Custom Email &amp; Cover Letter Templates</h3>
        <p className="text-xs text-slate-500">
          Optional custom templates. Supported tokens: <code>{"{company}"}</code>,{" "}
          <code>{"{role}"}</code>, <code>{"{candidate_name}"}</code>, <code>{"{skills}"}</code>,{" "}
          <code>{"{notice_days}"}</code>, <code>{"{salutation}"}</code>, <code>{"{hook}"}</code>.
          Leave blank to use JobPilot&apos;s default executive templates.
        </p>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
          <div>
            <label className="block font-medium mb-1">Cover Letter Template Override</label>
            <textarea
              rows={4}
              value={userConfig.cover_letter_template}
              onChange={(e) =>
                setUserConfig({ ...userConfig, cover_letter_template: e.target.value })
              }
              placeholder="Dear {salutation}, ..."
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent p-2.5"
            />
          </div>
          <div>
            <label className="block font-medium mb-1">Email Body Template Override</label>
            <textarea
              rows={4}
              value={userConfig.email_body_template}
              onChange={(e) =>
                setUserConfig({ ...userConfig, email_body_template: e.target.value })
              }
              placeholder="Dear {salutation}, {hook} ..."
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent p-2.5"
            />
          </div>
        </div>
      </section>
      </fieldset>

      {canEdit ? (
        <button
          type="submit"
          disabled={saveMutation.isPending}
          className="rounded-lg bg-brand-600 hover:bg-brand-700 text-white px-5 py-2 text-sm font-semibold"
        >
          {saveMutation.isPending ? "Saving..." : "Save Settings"}
        </button>
      ) : (
        <p className="text-xs font-semibold text-amber-600">
          Read-only view: only the profile owner can modify these settings.
        </p>
      )}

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
