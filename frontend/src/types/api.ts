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
  ats_score?: number | null;
  resume_variant?: string | null;
  benchmark_p50?: number | null;
  outcome?: string | null;
  decision: string | null;
  application_id: number | null;
  recruiter_email?: string | null;
  source_job_url?: string;
  source_job_date?: string | null;
  email_source?: string | null;
  source_email_url?: string | null;
  email_confidence?: string | null;
  email_discovery_status?: string;
  workflow_stage?: string;
  created_at: string;
}

export interface JobDetail extends JobListItem {
  jd_text: string;
  keywords: string[];
  score: JobScore | null;
  company_brief?: Record<string, unknown>;
  salary_benchmark?: {
    status?: string;
    p25?: number | null;
    p50?: number | null;
    p75?: number | null;
    p90?: number | null;
    currency?: string;
    source?: string;
    source_url?: string;
  };
  ats_reports?: Array<{
    variant: string;
    score: number;
    keyword_score: number;
    format_score: number;
    section_score: number;
    quantification_score: number;
    gaps: string[];
  }>;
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
  needs_manual_review?: boolean;
  negotiation_flag?: string;
  ats_score?: number | null;
  resume_variant?: string | null;
  workflow_stage?: string;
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
  tailoring_diff?: {
    template_used?: string;
    template_label?: string;
    summary_rewrite?: { before?: string; after?: string };
    skills_reordered?: string[];
    bullets_reemphasized?: Array<{ original: string; rewritten: string; jd_keyword: string }>;
    gaps?: string[];
    fabrication_guard?: string;
  };
  interview_prep?: {
    role_archetype?: string;
    technical_questions?: Array<{ skill: string; question: string; resume_story: string }>;
    system_design_questions?: string[];
    behavioral_questions?: string[];
    gap_drill_questions?: Array<{ gap: string; question: string }>;
    star_cheat_sheet?: Array<{
      gap: string;
      situation: string;
      task: string;
      action: string;
      result: string;
    }>;
    company_prep?: { stack?: string[]; focus_angles?: string[] };
    questions_to_ask?: string[];
  };
  company_brief?: {
    company?: string;
    ai_stack_signals?: string[];
    interview_style_signal?: string;
    why_now?: string;
    personalization_hooks?: string[];
    outreach_angle?: string;
    sources?: string[];
  };
  salary_benchmark?: {
    status?: string;
    p25?: number | null;
    p50?: number | null;
    p75?: number | null;
    p90?: number | null;
    currency?: string;
    source?: string;
    source_url?: string;
  };
  ats_reports?: Array<{
    variant: string;
    score: number;
    keyword_score: number;
    format_score: number;
    section_score: number;
    quantification_score: number;
    gaps: string[];
  }>;
  critiques?: Array<{
    artifact: string;
    score: number;
    rubric_version: string;
    failures: string[];
    loop_count: number;
    passed: boolean;
  }>;
  negotiation_prep?: {
    negotiation_flag?: string;
    offer_amount?: number | null;
    target_counter?: string;
    walk_away_floor?: string;
    leverage_points?: string[];
    counter_email_script?: string;
    verbal_tradeoffs?: string[];
  };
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

export interface SearchProfileConfig {
  name: string;
  keywords: string[];
  enabled: boolean;
}

export interface UserSearchConfig {
  search_profiles: SearchProfileConfig[];
  locations: string[];
  remote_only_global: boolean;
  sources_enabled: string[];
  daily_limit: number;
  default_cc: string;
  default_bcc: string;
  cover_letter_template: string;
  email_body_template: string;
}

export interface PortalCatalogItem {
  id: string;
  label: string;
  category: string;
  mode: string;
}

export interface SettingsResponse {
  send_mode: "DRAFT_ONLY" | "AUTO_SEND";
  max_jobs_per_run: number;
  max_emails_per_day: number;
  schedule_cron: string;
  api_key_status: string;
  llm_provider: string;
  gemini_api_key_status: string;
  gemini_model: string;
  openrouter_api_key_status: string;
  openrouter_model: string;
  mail_provider: string;
  smtp_host?: string;
  smtp_user?: string;
  smtp_configured?: boolean;
  user_id?: string;
  role?: string;
  permissions?: string[];
  can_edit?: boolean;
  profile: CandidateProfile;
  user_config?: UserSearchConfig;
  portal_catalog?: PortalCatalogItem[];
}

export interface AutomationStatus {
  approved: boolean;
  active: boolean;
  scheduler_state: string;
  schedule_cron: string;
  timezone: string;
  scheduler_job: string;
  run_job: string;
  gmail_configured: boolean;
  email_preview: {
    job_title: string;
    company_name: string;
    recipient: string;
    subject: string;
    body: string;
    attachments: string[];
    status: string;
  } | null;
}

export interface FreelanceBidItem {
  id: number;
  job_id: number | null;
  platform: string;
  title: string;
  client_name: string;
  url: string;
  budget_text: string;
  skills: string[];
  scope_summary: string;
  proposal_text: string;
  proposed_rate: string;
  estimated_timeline: string;
  status: string;
  notes: string;
  ts: string;
}

export interface SourceHealthItem {
  source: string;
  queries: number;
  results: number;
  status: string;
  last_error: string;
}

export interface SearchLogItem {
  id: number;
  run_id: number;
  source: string;
  keyword: string;
  results_count: number;
  status: string;
  error_message: string;
  url: string;
  searched_at: string;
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
  source_health: SourceHealthItem[];
  empty_state_reasons: Record<string, string>;
  critic_summary?: {
    avg_by_artifact?: Record<string, number>;
    total_critiques?: number;
    needs_manual_review?: number;
  };
  variant_stats?: Record<string, { total: number; positive: number; rate: number }>;
  latest_weekly_insight?: {
    id: number;
    week: string;
    approved: boolean;
    report: {
      total_jobs_analyzed?: number;
      proposed_changes?: string[];
      by_score_band?: Record<string, { total: number; response_rate: number }>;
      by_variant?: Record<string, { total: number; response_rate: number }>;
    };
  } | null;
  latest_run: {
    id: number;
    status: string;
    started_at: string;
    finished_at: string | null;
    counts: Record<string, number>;
    errors?: string[];
  } | null;
}

export interface DailyBriefingItem {
  id: number;
  date: string;
  brief_text: string;
  ts: string;
  brief: {
    date: string;
    bullets: Array<{ label: string; text: string }>;
    metrics: {
      recent_jobs_24h: number;
      flashcards_due: number;
      follow_ups_pending: number;
      weakest_topic: string | null;
    };
  };
}

export interface StoryVariantItem {
  id: number;
  story_id: number;
  variant_label: string;
  text: string;
  uses: number;
  avg_score: number;
}

export interface StoryBankItem {
  id: number;
  title: string;
  star: {
    situation: string;
    task: string;
    action: string;
    result: string;
  };
  strength_score: number;
  tags: string[];
  source_bullet: string;
  is_approved: boolean;
  ts: string;
  winning_variant: string | null;
  variants: StoryVariantItem[];
}

export interface StoryMatchItem {
  story_id: number;
  title: string;
  similarity: number;
  strength_score: number;
  star: Record<string, string>;
  tags: string[];
}

export interface InterviewTurnItem {
  turn: number;
  speaker: "interviewer" | "candidate";
  round: string;
  topic: string;
  question?: string;
  answer_text?: string;
  is_followup?: boolean;
  rubric?: Record<string, number>;
  content_score?: number;
  delivery_score?: number | null;
  combined_score?: number;
  wpm?: number;
  filler_pct?: number;
  long_pauses?: number;
  coaching_tips?: string[];
  suggested_stories?: StoryMatchItem[];
  suggested_variant?: { variant_id: number; label: string; text: string } | null;
}

export interface DeliveryMetricItem {
  turn: number;
  wpm: number;
  filler_pct: number;
  long_pauses: number;
  combined_score: number;
  coaching_tips: string[];
}

export interface InterviewSessionItem {
  id: number;
  job_id: number | null;
  ts: string;
  status: string;
  state: {
    question_index: number;
    difficulty: string;
    awaiting_followup: boolean;
    followups_asked: number;
    plan: Array<{ round: string; topic: string; question: string }>;
  };
  turns: InterviewTurnItem[];
  total_score: number;
  delivery_score: number | null;
  audio_path: string;
  debrief: {
    total_score?: number;
    followups_completed?: number;
    top_strengths?: string[];
    top_gaps?: string[];
    redo_questions?: string[];
    suggested_reading?: string[];
    docx_path?: string;
  };
  delivery_metrics: DeliveryMetricItem[];
}

export interface StudyPackItem {
  id: number;
  skill: string;
  job_id: number | null;
  docx_path: string;
  status: string;
  ts: string;
  content: {
    primer: string;
    patterns: string[];
    qa: Array<{ question: string; answer: string }>;
    mini_exercise: string;
  };
  resources: Array<{
    title: string;
    url: string;
    http_status: number | null;
    verified: boolean;
    checked_at: string;
  }>;
}

export interface FlashcardItem {
  id: number;
  front: string;
  back: string;
  source: string;
  job_id: number | null;
  ease: number;
  interval: number;
  next_review: string;
  reps: number;
  ts: string;
}

export interface CompanyPlaybookItem {
  company: string;
  docx_path: string;
  ts: string;
  sources: Array<{
    claim_area: string;
    url: string;
    date: string;
    http_status: number | null;
    verified: boolean;
  }>;
  playbook: {
    company: string;
    difficulty_signal: string;
    behavioral_style: string;
    known_focus_areas: string[];
    question_archetypes: string[];
    rounds: Array<{ round: number; name: string; focus: string }>;
    claims: Array<{
      claim: string;
      source_url: string;
      date: string;
      verified: boolean;
      flag: string | null;
    }>;
    personalized_gap_probes: Array<{
      gap_skill: string;
      likely_probe: string;
      recommended_action: string;
    }>;
  };
}

export interface WeaknessHeatmapItem {
  topic: string;
  avg_score: number;
  attempts: number;
  band: "green" | "yellow" | "red";
  needs_practice: boolean;
  recent_scores: number[];
}

export interface CurriculumWeekItem {
  id: number;
  week_no: number;
  theme: string;
  study_pack_id: number | null;
  project: string;
  quiz: Array<{ question: string; options: string[]; answer_index: number }>;
  cert_suggestion: string;
  status: "Pending" | "Done" | "Partial" | "Skipped";
  ts: string;
}

export interface EmailAccountState {
  id: string;
  provider: "gmail" | "outlook_local" | "smtp" | string;
  email: string;
  display_name: string;
  avatar_url: string;
  status: "Connected" | "Disconnected" | "Token_Expired" | "Error" | "Needs_Manual_Review" | string;
  scopes: string[];
  has_token: boolean;
  last_verified: string | null;
  last_error: string;
  ts: string | null;
}

export interface EmailAccountsOverview {
  gmail: EmailAccountState;
  outlook_local: EmailAccountState;
  any_connected: boolean;
  auto_send: boolean;
  gmail_credentials_present: boolean;
}

export interface OutlookHealthExtended {
  status: string;
  outlook_running: boolean;
  logged_in?: boolean;
  account_name?: string;
  account_email?: string;
  user_email?: string;
  inbox_count?: number;
  drafts_count?: number;
  accounts?: Array<{ display_name: string; email: string }>;
  message?: string;
}

export interface TrainingPackItem {
  id: number;
  topic: string;
  role: string;
  skill_level: string;
  job_id: number | null;
  syllabus_path: string;
  practice_path: string;
  resources: Array<{
    title: string;
    url: string;
    kind?: string;
    status_code: number | null;
    verified: boolean;
  }>;
  content: {
    learning_objective: string;
    primer: string;
    infographic_steps?: Array<{ step: string; title: string; detail: string; color: string }>;
    comparison_table?: { title: string; headers: string[]; rows: string[][] };
    examples?: Array<{ title: string; language: string; code: string; explanation: string }>;
    pitfalls?: string[];
    patterns: string[];
    qa_list: Array<{ difficulty: string; question: string; model_answer: string }>;
    mini_exercise: string;
    syllabus: Array<{ week: number; theme: string; outcome: string }>;
    rubric: string[];
  };
  ts: string;
}

export interface PracticeReviewItem {
  id: number;
  upload_id: number;
  file_name: string;
  file_type: string;
  topic: string;
  job_id: number | null;
  review_type: string;
  score: number;
  status: string;
  findings: {
    summary: string;
    correctness: string[];
    readability: string[];
    performance: string[];
    interview_relevance: string[];
    missing_keywords: string[];
    weak_bullets: string[];
    likely_questions: string[];
    improvement_actions: string[];
  };
  docx_path: string;
  ts: string;
}

export interface UsageGuideResponse {
  title: string;
  phases: Array<{ phase: string; steps: string[] }>;
  rules: string[];
}
