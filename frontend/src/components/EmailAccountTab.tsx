import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  ExternalLink,
  Mail,
  MailCheck,
  RefreshCw,
  ShieldCheck,
  Unplug,
  Upload,
} from "lucide-react";
import { api } from "../api/client";
import { useToast } from "../hooks/useToast";
import { formatIstTimestamp } from "../lib/format";

function StatusPill({ status }: { status: string }) {
  const norm = status.toLowerCase();
  const isOk = norm === "connected" || norm === "healthy";
  const isWarn = norm === "token_expired" || norm === "needs_manual_review";
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
        isOk
          ? "bg-[#DCFCE7] text-[#15803D] dark:bg-emerald-950/60 dark:text-emerald-300"
          : isWarn
            ? "bg-[#FEF3C7] text-[#92400E] dark:bg-amber-950/60 dark:text-amber-300"
            : "bg-[#F1F5F9] text-[#475569] dark:bg-slate-800 dark:text-slate-300"
      }`}
    >
      {isOk && <CheckCircle2 className="h-3 w-3" />}
      {isWarn && <AlertTriangle className="h-3 w-3" />}
      <span>{status.replace(/_/g, " ")}</span>
    </span>
  );
}

export function EmailAccountTab() {
  const queryClient = useQueryClient();
  const { pushToast } = useToast();
  const fileRef = useRef<HTMLInputElement | null>(null);

  const [gmailEmail, setGmailEmail] = useState("");
  const [gmailAppPwd, setGmailAppPwd] = useState("");

  const accountsQuery = useQuery({
    queryKey: ["email-accounts"],
    queryFn: api.getEmailAccounts,
  });

  const outlookHealthQuery = useQuery({
    queryKey: ["outlook-health"],
    queryFn: api.getOutlookHealth,
  });

  const refreshAll = () => {
    void queryClient.invalidateQueries({ queryKey: ["email-accounts"] });
    void queryClient.invalidateQueries({ queryKey: ["outlook-health"] });
  };

  const directLoginMutation = useMutation({
    mutationFn: () =>
      api.directEmailLogin({
        provider: "gmail",
        email: gmailEmail.trim(),
        app_password: gmailAppPwd,
      }),
    onSuccess: (acc) => {
      setGmailAppPwd("");
      pushToast(`Gmail connected (${acc.email}). Credentials encrypted for this session.`, "success");
      refreshAll();
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const oauthStartMutation = useMutation({
    mutationFn: () =>
      api.startGmailOAuth(`${window.location.origin}/api/v1/email-accounts/gmail/oauth/callback`),
    onSuccess: (res) => {
      window.open(res.auth_url, "_blank", "noopener,noreferrer");
      pushToast("Google sign-in window opened. Complete consent and click Test Connection.", "info");
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const importTokenMutation = useMutation({
    mutationFn: (file: File) => api.importGmailToken(file),
    onSuccess: (acc) => {
      pushToast(`Gmail token encrypted & connected (${acc.email || "verified"}).`, "success");
      refreshAll();
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const testGmailMutation = useMutation({
    mutationFn: api.testGmailAccount,
    onSuccess: (acc) => {
      pushToast(
        acc.status === "Connected"
          ? `Gmail connection verified (${acc.email || "ready"}).`
          : acc.last_error || `Gmail status: ${acc.status}`,
        acc.status === "Connected" ? "success" : "error"
      );
      refreshAll();
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const syncRepliesMutation = useMutation({
    mutationFn: api.syncGmailReplies,
    onSuccess: (res) => {
      pushToast(
        res.message || `Checked ${res.checked ?? 0} messages; synced ${res.synced} reply update(s).`,
        res.status === "ok" ? "success" : "info"
      );
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const disconnectGmailMutation = useMutation({
    mutationFn: api.disconnectGmail,
    onSuccess: () => {
      pushToast("Gmail disconnected and encrypted credentials cleared.", "info");
      refreshAll();
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const detectOutlookMutation = useMutation({
    mutationFn: api.detectOutlookAccount,
    onSuccess: ({ account, health }) => {
      pushToast(
        health.logged_in
          ? `Outlook connected: ${account.email || account.display_name || "Active Profile"}`
          : "Open Outlook Desktop, sign in with your live account, then click Verify.",
        health.logged_in ? "success" : "info"
      );
      refreshAll();
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const testDraftMutation = useMutation({
    mutationFn: () => api.openOutlookTestDraft(),
    onSuccess: (res) => pushToast(res.message, "success"),
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const disconnectOutlookMutation = useMutation({
    mutationFn: api.disconnectOutlook,
    onSuccess: () => {
      pushToast("Local Outlook connection cleared in JobPilot.", "info");
      refreshAll();
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const gmail = accountsQuery.data?.gmail;
  const outlook = accountsQuery.data?.outlook_local;
  const oHealth = outlookHealthQuery.data;

  return (
    <div className="space-y-6 max-w-4xl">
      {/* Safety Banner */}
      <div className="rounded-xl border border-[#EDE5FA] bg-[#F6F2FC] dark:bg-[#1E1932] dark:border-[#2A2442] p-4 flex items-start gap-3 text-xs text-[#4B445C] dark:text-slate-300">
        <ShieldCheck className="h-4 w-4 text-[#6A00D4] shrink-0 mt-0.5" />
        <div className="space-y-0.5">
          <p className="font-semibold text-[#1F1B2E] dark:text-white">
            Draft-First Guardrail Active (AUTO_SEND={accountsQuery.data?.auto_send ? "true" : "false"})
          </p>
          <p>
            No email is ever sent automatically. Credentials/tokens are Fernet-encrypted at rest, and
            Local Outlook uses your signed-in Windows Desktop session (no password stored).
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Card 1: Gmail Account (No Cloud Console Required!) */}
        <section className="reference-job-card p-6 space-y-4">
          <div className="flex items-start justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <div className="h-10 w-10 rounded-lg bg-white dark:bg-[#29234A] border border-[#EDE5FA] flex items-center justify-center text-[#6A00D4]">
                <Mail className="h-5 w-5" />
              </div>
              <div>
                <h3 className="text-base font-bold text-[#1F1B2E] dark:text-white">Gmail Account</h3>
                <p className="text-xs text-[#6B647A]">Direct App Password (no Cloud Console)</p>
              </div>
            </div>
            <StatusPill status={gmail?.status || "Disconnected"} />
          </div>

          {gmail?.status === "Connected" && (
            <div className="rounded-lg bg-white dark:bg-[#0F0E17] border border-[#EDE5FA] dark:border-slate-700 p-3 flex items-center gap-3 text-xs">
              {gmail.avatar_url ? (
                <img
                  src={gmail.avatar_url}
                  alt={gmail.display_name || "Gmail Avatar"}
                  className="h-9 w-9 rounded-full object-cover"
                />
              ) : (
                <div className="h-9 w-9 rounded-full bg-[#EDE5FA] text-[#6A00D4] font-bold flex items-center justify-center">
                  {(gmail.display_name || gmail.email || "G")[0].toUpperCase()}
                </div>
              )}
              <div className="min-w-0">
                <p className="font-semibold text-[#1F1B2E] dark:text-white truncate">
                  {gmail.display_name || "Connected Gmail Account"}
                </p>
                <p className="text-[#6B647A] truncate">{gmail.email || "Verified"}</p>
                {gmail.last_verified && (
                  <p className="text-[11px] text-[#6B647A]">
                    Verified: {formatIstTimestamp(gmail.last_verified)}
                  </p>
                )}
              </div>
            </div>
          )}

          {/* Direct Email + App Password Login (No Google Cloud Console needed) */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              directLoginMutation.mutate();
            }}
            className="space-y-2.5 rounded-lg bg-white dark:bg-[#0F0E17] border border-[#EDE5FA] dark:border-slate-700 p-3.5"
          >
            <p className="text-[11px] text-[#6B647A] dark:text-slate-400">
              Google blocks apps from hijacking browser logins. Sign in once using your Gmail +
              16-char{" "}
              <a
                href="https://myaccount.google.com/apppasswords"
                target="_blank"
                rel="noreferrer"
                className="text-[#6A00D4] font-semibold hover:underline"
              >
                App Password
              </a>{" "}
              (no Google Cloud Console needed):
            </p>
            <input
              type="email"
              required
              value={gmailEmail}
              onChange={(e) => setGmailEmail(e.target.value)}
              placeholder="you@gmail.com"
              aria-label="Gmail address"
              className="w-full rounded-lg border border-[#E6DBF7] dark:border-slate-700 bg-[#FAF7FF] dark:bg-[#171525] px-3 py-2 text-xs focus:outline-none focus:border-[#6A00D4]"
            />
            <input
              type="password"
              required
              value={gmailAppPwd}
              onChange={(e) => setGmailAppPwd(e.target.value)}
              placeholder="16-char Google App Password"
              aria-label="Gmail App Password"
              className="w-full rounded-lg border border-[#E6DBF7] dark:border-slate-700 bg-[#FAF7FF] dark:bg-[#171525] px-3 py-2 text-xs focus:outline-none focus:border-[#6A00D4]"
            />
            <div className="flex flex-wrap gap-2">
              <button
                type="submit"
                disabled={directLoginMutation.isPending}
                className="flex-1 rounded-lg bg-[#6A00D4] hover:bg-[#5500AA] disabled:opacity-60 text-white px-4 py-2 text-xs font-semibold shadow-purple transition"
              >
                {directLoginMutation.isPending ? "Verifying..." : "Connect Gmail"}
              </button>
              <a
                href="https://mail.google.com"
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 rounded-lg border border-[#D4C2F2] bg-white dark:bg-[#221E38] text-[#4C1D95] dark:text-[#D8B4FE] px-3 py-2 text-xs font-semibold hover:bg-[#EDE5FA]/60 transition"
              >
                <span>Open Gmail</span>
                <ExternalLink className="h-3 w-3" />
              </a>
            </div>
          </form>

          {gmail?.has_token && (
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={testGmailMutation.isPending}
                onClick={() => testGmailMutation.mutate()}
                className="inline-flex items-center gap-1 rounded-lg border border-[#D4C2F2] bg-white dark:bg-[#221E38] text-[#4C1D95] px-3 py-1.5 text-xs font-semibold hover:bg-[#EDE5FA]/60 transition"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                <span>Test Connection</span>
              </button>
              <button
                type="button"
                disabled={syncRepliesMutation.isPending}
                onClick={() => syncRepliesMutation.mutate()}
                className="rounded-lg border border-[#D4C2F2] bg-white dark:bg-[#221E38] text-[#4C1D95] px-3 py-1.5 text-xs font-semibold hover:bg-[#EDE5FA]/60 transition"
              >
                Sync Replies
              </button>
              <button
                type="button"
                disabled={disconnectGmailMutation.isPending}
                onClick={() => disconnectGmailMutation.mutate()}
                className="inline-flex items-center gap-1 rounded-lg border border-[#FF7675]/60 text-[#C0392B] px-3 py-1.5 text-xs font-semibold hover:bg-[#FF7675]/10 transition"
              >
                <Unplug className="h-3.5 w-3.5" />
                <span>Disconnect</span>
              </button>
            </div>
          )}

          {/* Optional Advanced OAuth */}
          <details className="text-[11px] text-[#6B647A]">
            <summary className="cursor-pointer font-semibold text-[#6A00D4] hover:underline">
              Advanced: Google Cloud OAuth / Token JSON
            </summary>
            <div className="flex flex-wrap gap-2 pt-2">
              <button
                type="button"
                disabled={oauthStartMutation.isPending}
                onClick={() => oauthStartMutation.mutate()}
                className="rounded-lg border border-[#D4C2F2] bg-white px-3 py-1.5 text-xs font-semibold text-[#4C1D95] hover:bg-[#EDE5FA]/60"
              >
                Sign in with Google OAuth
              </button>
              <input
                ref={fileRef}
                type="file"
                accept=".json,application/json"
                className="hidden"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  e.target.value = "";
                  if (file) importTokenMutation.mutate(file);
                }}
              />
              <button
                type="button"
                disabled={importTokenMutation.isPending}
                onClick={() => fileRef.current?.click()}
                className="inline-flex items-center gap-1 rounded-lg border border-[#D4C2F2] bg-white px-3 py-1.5 text-xs font-semibold text-[#4C1D95] hover:bg-[#EDE5FA]/60"
              >
                <Upload className="h-3 w-3" />
                <span>Import Token JSON</span>
              </button>
            </div>
          </details>
        </section>

        {/* Card 2: Local Outlook (Live Desktop Account Login) */}
        <section className="reference-job-card p-6 space-y-4">
          <div className="flex items-start justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <div className="h-10 w-10 rounded-lg bg-white dark:bg-[#29234A] border border-[#EDE5FA] flex items-center justify-center text-[#6A00D4]">
                <MailCheck className="h-5 w-5" />
              </div>
              <div>
                <h3 className="text-base font-bold text-[#1F1B2E] dark:text-white">Local Outlook</h3>
                <p className="text-xs text-[#6B647A]">Live Desktop Session (no password needed)</p>
              </div>
            </div>
            <StatusPill
              status={
                oHealth?.outlook_running && oHealth?.logged_in
                  ? "Connected"
                  : outlook?.status || "Disconnected"
              }
            />
          </div>

          <div className="rounded-lg bg-white dark:bg-[#0F0E17] border border-[#EDE5FA] dark:border-slate-700 p-3 text-xs space-y-1.5">
            <div className="flex justify-between">
              <span className="text-[#6B647A]">Outlook Running</span>
              <span className="font-semibold">
                {outlookHealthQuery.isLoading ? "Checking..." : oHealth?.outlook_running ? "Yes" : "No"}
              </span>
            </div>
            <div className="flex justify-between gap-2">
              <span className="text-[#6B647A]">Detected Account</span>
              <span className="font-semibold truncate">
                {oHealth?.account_email || oHealth?.account_name || outlook?.email || "None detected"}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-[#6B647A]">Inbox / Drafts</span>
              <span className="font-semibold">
                {oHealth?.inbox_count ?? 0} / {oHealth?.drafts_count ?? 0}
              </span>
            </div>
          </div>

          {!outlookHealthQuery.isLoading && !(oHealth?.outlook_running && oHealth?.logged_in) && (
            <p className="text-xs text-[#7C4A03] dark:text-amber-200 bg-[#FFF8E7] dark:bg-[#2A2318] border border-[#FDCB6E]/50 rounded-lg px-3 py-2">
              Open Outlook Desktop, sign in with your live account, then click Verify.
            </p>
          )}

          <div className="flex flex-wrap gap-2 pt-1">
            <button
              type="button"
              disabled={detectOutlookMutation.isPending}
              onClick={() => detectOutlookMutation.mutate()}
              className="rounded-lg bg-[#6A00D4] hover:bg-[#5500AA] disabled:opacity-60 text-white px-4 py-2 text-xs font-semibold shadow-purple transition"
            >
              {detectOutlookMutation.isPending ? "Detecting..." : "Detect Outlook"}
            </button>
            <button
              type="button"
              disabled={detectOutlookMutation.isPending}
              onClick={() => detectOutlookMutation.mutate()}
              className="rounded-lg border border-[#D4C2F2] bg-white dark:bg-[#221E38] text-[#4C1D95] px-3 py-2 text-xs font-semibold hover:bg-[#EDE5FA]/60 transition"
            >
              Verify Login
            </button>
            <button
              type="button"
              disabled={testDraftMutation.isPending}
              onClick={() => testDraftMutation.mutate()}
              className="rounded-lg border border-[#D4C2F2] bg-white dark:bg-[#221E38] text-[#4C1D95] px-3 py-2 text-xs font-semibold hover:bg-[#EDE5FA]/60 transition"
            >
              {testDraftMutation.isPending ? "Opening..." : "Test Draft"}
            </button>
            <a
              href="https://outlook.live.com"
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 rounded-lg border border-[#D4C2F2] bg-white dark:bg-[#221E38] text-[#4C1D95] px-3 py-2 text-xs font-semibold hover:bg-[#EDE5FA]/60 transition"
            >
              <span>Open Outlook Web</span>
              <ExternalLink className="h-3 w-3" />
            </a>
            {outlook?.status === "Connected" && (
              <button
                type="button"
                disabled={disconnectOutlookMutation.isPending}
                onClick={() => disconnectOutlookMutation.mutate()}
                className="inline-flex items-center gap-1 rounded-lg border border-[#FF7675]/60 text-[#C0392B] px-3 py-2 text-xs font-semibold hover:bg-[#FF7675]/10 transition"
              >
                <Unplug className="h-3.5 w-3.5" />
                <span>Disconnect</span>
              </button>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
