export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  size: number;
}

export interface HealthResponse {
  status: string;
  db_reachable: boolean;
  db_journal_mode: string;
  db_foreign_keys: boolean;
  mail_auth_valid: boolean;
  gemini_key_present: boolean;
  last_run_at: string | null;
  send_mode: "DRAFT_ONLY" | "AUTO_SEND";
  app_env: string;
  timestamp_ist: string;
}

export interface JobScore {
  id: number;
  total: number;
  skills: number;
  seniority: number;
  domain: number;
  location: number;
  quality: number;
  penalties: Array<{ code: string; points: number; reason: string }>;
  matched: string[];
  gaps: string[];
  decision: "APPLY" | "SKIP";
  reason: string;
}

export interface JobListItem {
  id: number;
  source_portal: string;
  source_job_id: string;
  url: string;
  company_id: number;
  company_name: string;
  title: string;
  location: string;
  work_mode: string;
  exp_min: number | null;
  exp_max: number | null;
  salary_text: string;
  posted_at: string | null;
  apply_method: string;
  status: string;
  fit_score: number | null;
  decision: string | null;
  application_id: number | null;
  created_at: string;
}

export interface JobDetail extends JobListItem {
  jd_text: string;
  keywords: string[];
  score: JobScore | null;
}

export interface DocumentItem {
  id: number;
  kind: string;
  file_path: string;
  sha256: string;
  version: number;
}

export interface EmailItem {
  id: number;
  application_id: number;
  direction: "OUT" | "IN";
  kind: string;
  to_addr: string;
  cc: string;
  subject: string;
  body: string;
  attachments: string[];
  status: string;
  gate_results: {
    all_passed?: boolean;
    gates?: Record<string, { passed: boolean; [k: string]: unknown }>;
  };
  sent_at: string | null;
}

export interface ChangeLogItem {
  id: number;
  entity_table: string;
  entity_id: number;
  field: string;
  old_value: string;
  new_value: string;
  changed_by: string;
  reason: string;
  changed_at: string;
}

export interface ApplicationListItem {
  id: number;
  job_id: number;
  job_title: string;
  company_name: string;
  location: string;
  job_url: string;
  fit_score: number | null;
  status: string;
  portal_apply: string;
  contact_email: string | null;
  contact_confidence: string | null;
  email_status: string | null;
  follow_up_due: string | null;
  folder_path: string;
  remarks: string;
  updated_at: string;
}

export interface ApplicationDetail extends ApplicationListItem {
  jd_text: string;
  matched_skills: string[];
  gaps: string[];
  base_resume_text: string;
  tailored_resume_text: string;
  cover_letter_text: string;
  documents: DocumentItem[];
  emails: EmailItem[];
  timeline: ChangeLogItem[];
}

export interface ReplyItem {
  id: number;
  application_id: number;
  company_name: string;
  job_title: string;
  event_type: string;
  from_addr: string;
  summary: string;
  occurred_at: string;
  next_action: string;
  suggested_draft: EmailItem | null;
}

export interface ResumeItem {
  id: number;
  file_path: string;
  sha256: string;
  uploaded_at: string;
  is_active: boolean;
  ledger_version: number | null;
  materially_changed: boolean;
}

export interface FactsLedgerResponse {
  id: number;
  resume_id: number;
  version: number;
  ledger: Record<string, unknown>;
}

export interface RunItem {
  id: number;
  started_at: string;
  finished_at: string | null;
  status: string;
  counts: Record<string, number>;
  errors: string[];
  report_md: string;
}

export interface RunEventItem {
  id: number;
  level: string;
  phase: string;
  message: string;
  payload: Record<string, unknown>;
  at: string;
}

export interface RunDetail extends RunItem {
  events: RunEventItem[];
}

export interface CandidateProfile {
  full_name: string;
  email: string;
  phone: string;
  linkedin_url: string;
  city: string;
  total_exp_years: number;
  notice_days: number;
  expected_ctc: string;
  target_roles: string[];
  excluded_companies: string[];
}

export interface SettingsResponse {
  send_mode: "DRAFT_ONLY" | "AUTO_SEND";
  max_jobs_per_run: number;
  max_emails_per_day: number;
  schedule_cron: string;
  api_key_status: string;
  gemini_api_key_status: string;
  gemini_model: string;
  mail_provider: string;
  profile: CandidateProfile;
}

export interface DashboardStats {
  kpis: Record<string, number>;
  funnel: Array<{ stage: string; count: number }>;
  score_distribution: Array<{ bucket: string; count: number }>;
  top_jobs: Array<{
    id: number;
    title: string;
    company: string;
    location: string;
    fit_score: number;
    status: string;
    url: string;
  }>;
  urgent_replies: Array<{
    id: number;
    application_id: number;
    company: string;
    title: string;
    summary: string;
    occurred_at: string;
  }>;
  latest_run: {
    id: number;
    status: string;
    started_at: string;
    finished_at: string | null;
    counts: Record<string, number>;
  } | null;
}
