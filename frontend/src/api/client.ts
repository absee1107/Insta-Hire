import type {
  ApplicationDetail,
  ApplicationListItem,
  DashboardStats,
  EmailItem,
  FactsLedgerResponse,
  HealthResponse,
  JobDetail,
  JobListItem,
  PaginatedResponse,
  ReplyItem,
  ResumeItem,
  RunDetail,
  RunItem,
  SettingsResponse,
} from "../types/api";

const API_KEY_STORAGE = "jobpilot_api_key";

export function getStoredApiKey(): string {
  return sessionStorage.getItem(API_KEY_STORAGE) ?? "";
}

export function setStoredApiKey(key: string): void {
  if (key.trim()) {
    sessionStorage.setItem(API_KEY_STORAGE, key.trim());
  } else {
    sessionStorage.removeItem(API_KEY_STORAGE);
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

async function requestJson<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const apiKey = getStoredApiKey();
  if (apiKey) {
    headers.set("X-API-Key", apiKey);
  }
  if (!(init.body instanceof FormData) && !headers.has("Content-Type") && init.body) {
    headers.set("Content-Type", "application/json");
  }

  const resp = await fetch(`/api/v1${path}`, { ...init, headers });
  if (!resp.ok) {
    let code = `HTTP_${resp.status}`;
    let message = resp.statusText;
    try {
      const errBody = (await resp.json()) as { code?: string; message?: string };
      if (errBody.code) code = errBody.code;
      if (errBody.message) message = errBody.message;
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
  const resp = await fetch(`/api/v1${path}`, { headers });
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
  listJobs: (params: Record<string, string | number | undefined>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "") qs.set(k, String(v));
    });
    return requestJson<PaginatedResponse<JobListItem>>(`/jobs?${qs.toString()}`);
  },
  getJob: (id: number) => requestJson<JobDetail>(`/jobs/${id}`),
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
    payload: { status?: string; portal_apply?: string; remarks?: string; reason?: string }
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
};
