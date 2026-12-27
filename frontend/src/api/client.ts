import type {
  ApplicationDetail,
  ApplicationListItem,
  AutomationStatus,
  CompanyPlaybookItem,
  CurriculumWeekItem,
  DailyBriefingItem,
  DashboardStats,
  EmailAccountState,
  EmailAccountsOverview,
  EmailItem,
  FactsLedgerResponse,
  FlashcardItem,
  FreelanceBidItem,
  HealthResponse,
  InterviewSessionItem,
  JobDetail,
  JobListItem,
  OutlookHealthExtended,
  PaginatedResponse,
  PracticeReviewItem,
  ReplyItem,
  ResumeItem,
  RunDetail,
  RunItem,
  SearchLogItem,
  SettingsResponse,
  StoryBankItem,
  StoryMatchItem,
  StudyPackItem,
  TrainingPackItem,
  UsageGuideResponse,
  WeaknessHeatmapItem,
} from "../types/api";

const API_KEY_STORAGE = "jobpilot_api_key";
const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api/v1";
let memoryApiKey = "";

function safeStorageGet(storage: Storage | undefined, key: string): string | null {
  try {
    return storage && typeof storage.getItem === "function" ? storage.getItem(key) : null;
  } catch {
    return null;
  }
}

export function getStoredApiKey(): string {
  if (typeof window === "undefined") return memoryApiKey;
  return (
    safeStorageGet(window.localStorage, API_KEY_STORAGE) ??
    safeStorageGet(window.sessionStorage, API_KEY_STORAGE) ??
    memoryApiKey
  );
}

export function extractApiKeyFromEnvFileText(text: string): string | null {
  for (const line of text.split(/\r?\n/)) {
    const match = line.match(/^\s*(?:export\s+)?API_KEY\s*=\s*(.+?)\s*$/i);
    if (!match) continue;
    const cleaned = match[1].split(/\s+#/)[0].trim().replace(/^["']|["']$/g, "");
    if (cleaned) return cleaned;
  }
  return null;
}

export function extractApiKey(raw: string): string {
  const trimmed = raw.trim();
  if (!trimmed) return "";
  if (/[\r\n]/.test(trimmed) || /API_KEY\s*=/i.test(trimmed)) {
    const extracted = extractApiKeyFromEnvFileText(trimmed);
    if (extracted) return extracted;
  }
  return trimmed.split(/\s+#/)[0].trim().replace(/^["']|["']$/g, "");
}

export function setStoredApiKey(key: string): void {
  const cleaned = extractApiKey(key);
  memoryApiKey = cleaned;
  if (typeof window === "undefined") return;
  try {
    if (cleaned) {
      window.localStorage?.setItem?.(API_KEY_STORAGE, cleaned);
      window.sessionStorage?.removeItem?.(API_KEY_STORAGE);
    } else {
      window.localStorage?.removeItem?.(API_KEY_STORAGE);
      window.sessionStorage?.removeItem?.(API_KEY_STORAGE);
    }
  } catch {
    // ignore storage errors in headless/restricted environments
  }
}

export function consumeAuthHashFromUrl(): boolean {
  if (typeof window === "undefined") return false;
  const hash = window.location.hash || "";
  if (!hash) return false;
  const params = new URLSearchParams(hash.replace(/^#/, ""));
  const candidate = params.get("api_key") || params.get("token") || "";
  if (!candidate.trim()) return false;
  setStoredApiKey(candidate);
  try {
    const cleanUrl = `${window.location.pathname}${window.location.search}`;
    window.history?.replaceState?.(null, "", cleanUrl);
  } catch {
    // ignore history errors
  }
  return true;
}

consumeAuthHashFromUrl();

export async function loginWithCredential(
  rawCredential: string
): Promise<{ ok: boolean; error?: string }> {
  const credential = extractApiKey(rawCredential);
  if (!credential) {
    return { ok: false, error: "Please enter API_KEY, a passcode, or load .env / secrets.txt." };
  }
  try {
    const resp = await fetch(`${API_BASE}/auth/login`, {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ credential }),
    });
    if (!resp.ok) {
      let message = `Authentication failed (${resp.status}).`;
      try {
        const body = (await resp.json()) as {
          message?: string;
          detail?: string | { message?: string };
        };
        if (body.message) message = body.message;
        else if (typeof body.detail === "string") message = body.detail;
        else if (body.detail && typeof body.detail === "object" && body.detail.message) {
          message = body.detail.message;
        }
      } catch {
        // ignore JSON parse error
      }
      return { ok: false, error: message };
    }
    const data = (await resp.json()) as { token?: string };
    setStoredApiKey(data.token || credential);
    return { ok: true };
  } catch {
    return { ok: false, error: "Could not reach backend to verify credentials." };
  }
}

export class ApiError extends Error {
  code: string;
  status: number;
  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export async function requestJson<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const apiKey = getStoredApiKey();
  if (apiKey) {
    headers.set("X-API-Key", apiKey);
  }
  if (!(init.body instanceof FormData) && !headers.has("Content-Type") && init.body) {
    headers.set("Content-Type", "application/json");
  }

  const resp = await fetch(`${API_BASE}${path}`, {
    ...init,
    credentials: "include",
    headers,
  });
  if (!resp.ok) {
    let code = `HTTP_${resp.status}`;
    let message = resp.statusText;
    try {
      const errBody = (await resp.json()) as {
        code?: string;
        message?: string;
        detail?: string | { code?: string; message?: string };
      };
      if (errBody.code) code = errBody.code;
      if (errBody.message) {
        message = errBody.message;
      } else if (typeof errBody.detail === "string") {
        message = errBody.detail;
      } else if (errBody.detail && typeof errBody.detail === "object") {
        if (errBody.detail.code) code = errBody.detail.code;
        if (errBody.detail.message) message = errBody.detail.message;
      }
    } catch {
      // ignore non-JSON errors
    }
    throw new ApiError(resp.status, code, message);
  }
  return (await resp.json()) as T;
}

export async function downloadProtectedFile(path: string, fallbackName: string): Promise<void> {
  const headers = new Headers();
  const apiKey = getStoredApiKey();
  if (apiKey) {
    headers.set("X-API-Key", apiKey);
  }
  const resp = await fetch(`${API_BASE}${path}`, { credentials: "include", headers });
  if (!resp.ok) {
    throw new ApiError(resp.status, `HTTP_${resp.status}`, "Download failed");
  }
  const blob = await resp.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = fallbackName;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export const api = {
  health: () => requestJson<HealthResponse>("/health"),
  dashboardStats: () => requestJson<DashboardStats>("/stats/dashboard"),
  getAutomationStatus: () => requestJson<AutomationStatus>("/automation"),
  activateScheduler: () =>
    requestJson<{ approved: boolean; active: boolean; scheduler_state: string }>(
      "/automation/activate",
      { method: "POST" }
    ),
  pauseScheduler: () =>
    requestJson<{ approved: boolean; active: boolean; scheduler_state: string }>(
      "/automation/pause",
      { method: "POST" }
    ),
  resumeScheduler: () =>
    requestJson<{ approved: boolean; active: boolean; scheduler_state: string }>(
      "/automation/resume",
      { method: "POST" }
    ),
  updateAutomationSchedule: (schedule_cron: string) =>
    requestJson<{ schedule_cron: string; timezone: string }>("/automation/schedule", {
      method: "PUT",
      body: JSON.stringify({ schedule_cron }),
    }),
  uploadGmailToken: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return requestJson<{ gmail_configured: boolean; token_path: string; message: string }>(
      "/automation/gmail-token",
      { method: "POST", body: form }
    );
  },
  searchLog: (runId?: number) =>
    requestJson<SearchLogItem[]>(runId ? `/stats/search-log?run_id=${runId}` : "/stats/search-log"),
  generateWeeklyInsights: () =>
    requestJson<{ id: number; week: string; approved: boolean }>("/insights/generate", {
      method: "POST",
    }),
  approveWeeklyInsight: (insightId: number) =>
    requestJson<{ id: number; week: string; approved: boolean }>(`/insights/${insightId}/approve`, {
      method: "POST",
    }),
  listJobs: (params: Record<string, string | number | undefined>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "") qs.set(k, String(v));
    });
    return requestJson<PaginatedResponse<JobListItem>>(`/jobs?${qs.toString()}`);
  },
  getJob: (id: number) => requestJson<JobDetail>(`/jobs/${id}`),
  createJobOutlookDraft: (jobId: number, toAddr?: string) =>
    requestJson<{
      status: string;
      workflow_stage: string;
      opened_in_outlook: boolean;
      provider: string;
      application_id: number;
      email_id: number | null;
      to_addr: string;
      subject: string;
      attachments: string[];
      eml_path?: string;
      message: string;
    }>(`/jobs/${jobId}/create-outlook-draft`, {
      method: "POST",
      body: JSON.stringify(toAddr ? { to_addr: toAddr } : {}),
    }),
  discardJobDraft: (jobId: number) =>
    requestJson<{ status: string; workflow_stage: string }>(`/jobs/${jobId}/discard-draft`, {
      method: "POST",
    }),
  findJobContact: (jobId: number) =>
    requestJson<{
      found: boolean;
      email: string;
      source_type: string;
      source_url: string;
      confidence: string;
      search_url: string;
      message: string;
    }>(`/jobs/${jobId}/find-contact`, { method: "POST" }),
  sendJobSmtp: (
    jobId: number,
    payload: { to_addr?: string; confirm_send: boolean; subject_override?: string; body_override?: string }
  ) =>
    requestJson<{
      status: string;
      workflow_stage: string;
      provider: string;
      to_addr: string;
      subject: string;
      attachments: string[];
      daily_sent_count: number;
      daily_cap: number;
      message: string;
    }>(`/jobs/${jobId}/send-smtp`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listSuppressions: () =>
    requestJson<Array<{ id: number; email: string; reason: string; source: string; ts: string }>>(
      "/emails/suppressions"
    ),
  addSuppression: (email: string, reason = "manual") =>
    requestJson<{ id: number; email: string; reason: string; source: string }>(
      "/emails/suppressions",
      { method: "POST", body: JSON.stringify({ email, reason }) }
    ),
  listApplications: (params: Record<string, string | number | undefined>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "") qs.set(k, String(v));
    });
    return requestJson<PaginatedResponse<ApplicationListItem>>(`/applications?${qs.toString()}`);
  },
  getApplication: (id: number) => requestJson<ApplicationDetail>(`/applications/${id}`),
  patchApplication: (
    id: number,
    payload: {
      status?: string;
      portal_apply?: string;
      remarks?: string;
      offer_amount?: number;
      reason?: string;
    }
  ) =>
    requestJson<ApplicationListItem>(`/applications/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  sendDraft: (
    id: number,
    payload?: { to_addr?: string; subject?: string; body?: string }
  ) =>
    requestJson<EmailItem>(`/applications/${id}/send-draft`, {
      method: "POST",
      headers: { "Idempotency-Key": crypto.randomUUID() },
      body: payload ? JSON.stringify(payload) : undefined,
    }),
  createOutlookDraft: (id: number) =>
    requestJson<{
      created_in_outlook: boolean;
      provider: string;
      message_id: string;
      error: string;
      workflow_stage: string;
    }>(`/applications/${id}/create-outlook-draft`, { method: "POST" }),
  openOutlookDraft: (id: number) =>
    requestJson<{ opened: boolean; error: string }>(`/applications/${id}/open-outlook-draft`, {
      method: "POST",
    }),
  markApplicationSent: (id: number) =>
    requestJson<{ status: string; workflow_stage: string; sent_at: string }>(
      `/applications/${id}/mark-sent`,
      { method: "POST" }
    ),
  getOutlookStatus: () =>
    requestJson<{ available: boolean; account: string; error: string }>("/emails/outlook/status"),
  getOutlookHealth: () =>
    requestJson<OutlookHealthExtended>("/emails/outlook/health"),
  syncOutlookSent: () =>
    requestJson<{ matched_sent: number }>("/emails/outlook/sync-sent", { method: "POST" }),
  syncMasterExcel: () =>
    requestJson<{ path: string; filename: string }>("/exports/sync", { method: "POST" }),
  regenerateApplication: (id: number) =>
    requestJson<EmailItem>(`/applications/${id}/regenerate`, { method: "POST" }),
  sendEmail: (
    emailId: number,
    payload?: { to_addr?: string; subject?: string; body?: string }
  ) =>
    requestJson<EmailItem>(`/emails/${emailId}/send`, {
      method: "POST",
      headers: { "Idempotency-Key": crypto.randomUUID() },
      body: payload ? JSON.stringify(payload) : undefined,
    }),
  listReplies: () => requestJson<ReplyItem[]>("/replies"),
  markReplyHandled: (replyId: number) =>
    requestJson<{ status: string }>(`/replies/${replyId}/handled`, { method: "POST" }),
  listResumes: () => requestJson<ResumeItem[]>("/resumes"),
  uploadResume: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return requestJson<ResumeItem>("/resumes", { method: "POST", body: form });
  },
  getResumeLedger: (id: number) => requestJson<FactsLedgerResponse>(`/resumes/${id}/ledger`),
  activateResume: (id: number) =>
    requestJson<ResumeItem>(`/resumes/${id}/activate`, { method: "POST" }),
  listRuns: () => requestJson<RunItem[]>("/runs"),
  getRun: (id: number) => requestJson<RunDetail>(`/runs/${id}`),
  triggerRun: (send_mode?: "DRAFT_ONLY" | "AUTO_SEND") =>
    requestJson<RunItem>("/runs", {
      method: "POST",
      headers: { "Idempotency-Key": crypto.randomUUID() },
      body: JSON.stringify({ send_mode }),
    }),
  getSettings: () => requestJson<SettingsResponse>("/settings"),
  updateSettings: (payload: Partial<SettingsResponse>) =>
    requestJson<SettingsResponse>("/settings", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  getTodayBriefing: () => requestJson<DailyBriefingItem>("/learning/briefing/today"),
  regenerateBriefing: () =>
    requestJson<DailyBriefingItem>("/learning/briefing/generate", { method: "POST" }),
  listStories: () => requestJson<StoryBankItem[]>("/learning/stories"),
  extractStories: () =>
    requestJson<StoryBankItem[]>("/learning/stories/extract", {
      method: "POST",
      body: JSON.stringify({}),
    }),
  updateStory: (
    storyId: number,
    payload: { title?: string; star?: Record<string, string>; tags?: string[]; is_approved?: boolean }
  ) =>
    requestJson<StoryBankItem>(`/learning/stories/${storyId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  matchStories: (question: string, top_k = 3) =>
    requestJson<StoryMatchItem[]>("/learning/stories/match", {
      method: "POST",
      body: JSON.stringify({ question, top_k }),
    }),
  rateStoryVariant: (storyId: number, variantId: number, score: number) =>
    requestJson(`/learning/stories/${storyId}/variants/${variantId}/rate`, {
      method: "POST",
      body: JSON.stringify({ score }),
    }),
  listInterviews: () => requestJson<InterviewSessionItem[]>("/learning/interviews"),
  startInterview: (jobId?: number | null) =>
    requestJson<InterviewSessionItem>("/learning/interviews/start", {
      method: "POST",
      body: JSON.stringify({ job_id: jobId ?? null }),
    }),
  getInterview: (sessionId: number) =>
    requestJson<InterviewSessionItem>(`/learning/interviews/${sessionId}`),
  submitInterviewTurn: (
    sessionId: number,
    payload: { answer_text: string; audio_duration_sec?: number; long_pauses?: number }
  ) =>
    requestJson<InterviewSessionItem>(`/learning/interviews/${sessionId}/turn`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  submitVoiceTurn: (sessionId: number, form: FormData) =>
    requestJson<InterviewSessionItem>(`/learning/interviews/${sessionId}/voice-turn`, {
      method: "POST",
      body: form,
    }),
  getHeatmap: (days = 30) => requestJson<WeaknessHeatmapItem[]>(`/learning/heatmap?days=${days}`),
  listStudyPacks: () => requestJson<StudyPackItem[]>("/learning/study-packs"),
  generateStudyPack: (skill: string, jobId?: number | null) =>
    requestJson<StudyPackItem>("/learning/study-packs/generate", {
      method: "POST",
      body: JSON.stringify({ skill, job_id: jobId ?? null }),
    }),
  updateStudyPackStatus: (packId: number, status: "Started" | "Completed" | "Practiced") =>
    requestJson<StudyPackItem>(`/learning/study-packs/${packId}`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    }),
  listDueFlashcards: () => requestJson<FlashcardItem[]>("/learning/flashcards/due"),
  generateFlashcards: (jobId: number) =>
    requestJson<FlashcardItem[]>("/learning/flashcards/generate", {
      method: "POST",
      body: JSON.stringify({ job_id: jobId }),
    }),
  reviewFlashcard: (cardId: number, rating: "again" | "hard" | "good" | "easy") =>
    requestJson<FlashcardItem>(`/learning/flashcards/${cardId}/review`, {
      method: "POST",
      body: JSON.stringify({ rating }),
    }),
  listPlaybooks: () => requestJson<CompanyPlaybookItem[]>("/learning/playbooks"),
  generatePlaybook: (companyName: string, jobId?: number | null) =>
    requestJson<CompanyPlaybookItem>("/learning/playbooks/generate", {
      method: "POST",
      body: JSON.stringify({ company_name: companyName, job_id: jobId ?? null }),
    }),
  listCurriculum: () => requestJson<CurriculumWeekItem[]>("/learning/curriculum"),
  generateCurriculum: () =>
    requestJson<CurriculumWeekItem[]>("/learning/curriculum/generate", { method: "POST" }),
  updateCurriculumWeek: (weekId: number, status: "Pending" | "Done" | "Partial" | "Skipped") =>
    requestJson<CurriculumWeekItem[]>(`/learning/curriculum/${weekId}`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    }),
  listFreelanceBids: (status?: string) =>
    requestJson<FreelanceBidItem[]>(status ? `/freelance?status=${encodeURIComponent(status)}` : "/freelance"),
  generateFreelanceBid: (payload: {
    title: string;
    jd_text: string;
    platform?: string;
    client_name?: string;
    url?: string;
    budget_text?: string;
  }) =>
    requestJson<FreelanceBidItem>("/freelance/generate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateFreelanceBid: (
    bidId: number,
    payload: {
      status?: string;
      proposal_text?: string;
      proposed_rate?: string;
      estimated_timeline?: string;
      notes?: string;
    }
  ) =>
    requestJson<FreelanceBidItem>(`/freelance/${bidId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  getEmailAccounts: () => requestJson<EmailAccountsOverview>("/email-accounts"),
  directEmailLogin: (payload: { provider: "gmail" | "outlook"; email: string; app_password: string }) =>
    requestJson<EmailAccountState>("/email-accounts/direct-login", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  startGmailOAuth: (redirectUri?: string) =>
    requestJson<{ auth_url: string; state: string }>(
      `/email-accounts/gmail/oauth/start${
        redirectUri ? `?redirect_uri=${encodeURIComponent(redirectUri)}` : ""
      }`,
      { method: "POST" }
    ),
  importGmailToken: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return requestJson<EmailAccountState>("/email-accounts/gmail/import-token", {
      method: "POST",
      body: form,
    });
  },
  testGmailAccount: () =>
    requestJson<EmailAccountState>("/email-accounts/gmail/test", { method: "POST" }),
  syncGmailReplies: () =>
    requestJson<{ status: string; synced: number; checked?: number; message?: string }>(
      "/email-accounts/gmail/sync-replies",
      { method: "POST" }
    ),
  disconnectGmail: () =>
    requestJson<EmailAccountState>("/email-accounts/gmail/disconnect", { method: "POST" }),
  detectOutlookAccount: () =>
    requestJson<{ account: EmailAccountState; health: OutlookHealthExtended }>(
      "/email-accounts/outlook/detect",
      { method: "POST" }
    ),
  openOutlookTestDraft: (payload?: { to_addr?: string; subject?: string }) =>
    requestJson<{ opened: boolean; provider: string; message: string }>(
      "/email-accounts/outlook/test-draft",
      { method: "POST", body: JSON.stringify(payload ?? {}) }
    ),
  disconnectOutlook: () =>
    requestJson<EmailAccountState>("/email-accounts/outlook/disconnect", { method: "POST" }),
  getUsageGuide: () => requestJson<UsageGuideResponse>("/training/guide"),
  listTrainingPacks: () => requestJson<TrainingPackItem[]>("/training/syllabus"),
  generateTrainingPack: (payload: {
    topic: string;
    role: string;
    skill_level: string;
    job_id?: number;
    check_urls?: boolean;
  }) =>
    requestJson<TrainingPackItem>("/training/teach", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listPracticeReviews: () => requestJson<PracticeReviewItem[]>("/training/reviews"),
  uploadPracticeReview: (payload: {
    file: File;
    review_type: "code_review" | "jd_document_review";
    topic?: string;
    job_id?: number;
  }) => {
    const form = new FormData();
    form.append("file", payload.file);
    form.append("review_type", payload.review_type);
    if (payload.topic) form.append("topic", payload.topic);
    if (payload.job_id) form.append("job_id", String(payload.job_id));
    return requestJson<PracticeReviewItem>("/training/upload-review", {
      method: "POST",
      body: form,
    });
  },
};
