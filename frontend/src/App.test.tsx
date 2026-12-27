import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import App from "./App";
import {
  consumeAuthHashFromUrl,
  extractApiKey,
  extractApiKeyFromEnvFileText,
  getStoredApiKey,
  setStoredApiKey,
} from "./api/client";
import { ChangeTimeline } from "./components/ChangeTimeline";
import { DiffViewer } from "./components/DiffViewer";
import { EmptyState } from "./components/EmptyState";
import { FitScoreBar } from "./components/FitScoreBar";
import { JobCard } from "./components/JobCard";
import { MatchRing } from "./components/MatchRing";
import { StatusBadge } from "./components/StatusBadge";
import { ToastProvider } from "./hooks/useToast";

describe("JobPilot UI components", () => {
  it("renders FitScoreBar with accessible label", () => {
    render(<FitScoreBar score={86} />);
    expect(screen.getByLabelText("Fit score 86 out of 100")).toBeInTheDocument();
    expect(screen.getByText("86")).toBeInTheDocument();
  });

  it("renders StatusBadge", () => {
    render(<StatusBadge value="DRAFTED" />);
    expect(screen.getByText("DRAFTED")).toBeInTheDocument();
  });

  it("renders DiffViewer highlighting changed lines", () => {
    render(<DiffViewer baseText={"Line A\nLine B"} tailoredText={"Line A\nLine C"} />);
    expect(screen.getByText("Base Resume")).toBeInTheDocument();
    expect(screen.getByText(/\+ Line C/)).toBeInTheDocument();
  });

  it("renders ChangeTimeline entries", () => {
    render(
      <ChangeTimeline
        items={[
          {
            id: 1,
            entity_table: "applications",
            entity_id: 1,
            field: "status",
            old_value: "DRAFTED",
            new_value: "APPLIED",
            changed_by: "CANDIDATE",
            reason: "Approved",
            changed_at: "2026-12-09T10:00:00+00:00",
          },
        ]}
      />
    );
    expect(screen.getByText(/Approved/)).toBeInTheDocument();
  });

  it("renders navigation sidebar without bottom Excel/API key action stack", () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes("/learning/briefing/today")) {
          if (url.includes("/jobs")) {
          return {
            ok: true,
            json: async () => ({ items: [], total: 0, page: 1, size: 6 }),
          };
        }
        if (url.includes("/settings")) {
          return {
            ok: true,
            json: async () => ({ profile: { full_name: "Shashank" } }),
          };
        }
        return {
            ok: true,
            json: async () => ({
              id: 1,
              date: "2026-12-12",
              brief_text: "Today's priority: Practice System Design.",
              ts: "2026-12-12T08:00:00Z",
              brief: {
                date: "2026-12-12",
                bullets: [{ label: "Today's priority", text: "Practice System Design." }],
                metrics: {
                  recent_jobs_24h: 2,
                  flashcards_due: 3,
                  follow_ups_pending: 0,
                  weakest_topic: "System Design",
                },
              },
            }),
          };
        }
        if (url.includes("/jobs")) {
          return {
            ok: true,
            json: async () => ({ items: [], total: 0, page: 1, size: 6 }),
          };
        }
        if (url.includes("/settings")) {
          return {
            ok: true,
            json: async () => ({ profile: { full_name: "Shashank" } }),
          };
        }
        return {
          ok: true,
          json: async () => ({
            kpis: { found: 2, shortlisted: 1, drafts: 1, sent: 0, replies: 0 },
            funnel: [],
            score_distribution: [],
            top_jobs: [],
            urgent_replies: [],
            source_health: [],
            empty_state_reasons: {},
            latest_run: null,
          }),
        };
      })
    );
    render(<App />);
    expect(screen.getByRole("heading", { name: "JobPilot" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Download Excel" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Master Excel Log" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Set API Key|API Key Set/i })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Approval Queue/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Interview Coach/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Story Bank/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Learning Hub/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Freelance Bids/i })).toBeInTheDocument();
  });

  it("renders Task 21 & 24 Jobspot components (EmptyState, MatchRing, JobCard with Draft in Outlook)", () => {
    const onView = vi.fn();
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <ToastProvider>
          <MemoryRouter>
            <div>
              <MatchRing score={88} />
              <EmptyState
                variant="congrats"
                title="Congratulations! Queue Clear"
                description="No pending drafts right now."
              />
              <JobCard
                job={{
                  id: 42,
                  company_id: 1,
                  company_name: "NexaAI India",
                  title: "GenAI Solution Architect",
                  location: "Bengaluru (Remote)",
                  work_mode: "Remote",
                  source_portal: "Google Jobs",
                  source_job_id: "nexa-42",
                  url: "https://example.com/job/42",
                  exp_min: 8,
                  exp_max: 14,
                  salary_text: "40-50 LPA",
                  posted_at: "2026-12-12T06:00:00Z",
                  apply_method: "email",
                  fit_score: 88,
                  decision: "APPLY",
                  status: "SHORTLISTED",
                  application_id: null,
                  ats_score: 84,
                  resume_variant: "A",
                  benchmark_p50: 45,
                  workflow_stage: "Ready_For_Draft",
                  created_at: "2026-12-12T06:00:00Z",
                }}
                onViewDetails={onView}
              />
            </div>
          </MemoryRouter>
        </ToastProvider>
      </QueryClientProvider>
    );
    expect(screen.getAllByLabelText("Match score 88 out of 100")).toHaveLength(2);
    expect(screen.getByText("Congratulations! Queue Clear")).toBeInTheDocument();
    expect(screen.getByText("GenAI Solution Architect")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Draft in Outlook/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Send SMTP/i })).toBeInTheDocument();
  });

  it("renders inline HR email input on JobCard when Needs_Email_Manual_Entry is active", () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <ToastProvider>
          <MemoryRouter>
            <JobCard
              job={{
                id: 99,
                company_id: 2,
                company_name: "Camunda",
                title: "GenAI Lead",
                location: "Remote India",
                work_mode: "Remote",
                source_portal: "google_jobs",
                source_job_id: "cam-99",
                url: "https://example.com/99",
                exp_min: 8,
                exp_max: 14,
                salary_text: "40 LPA",
                posted_at: "2026-12-12T06:00:00Z",
                apply_method: "email",
                fit_score: 85,
                decision: "APPLY",
                status: "SHORTLISTED",
                application_id: 1,
                ats_score: 82,
                resume_variant: "A",
                benchmark_p50: 42,
                workflow_stage: "Needs_Email_Manual_Entry",
                created_at: "2026-12-12T06:00:00Z",
              }}
              onViewDetails={vi.fn()}
            />
          </MemoryRouter>
        </ToastProvider>
      </QueryClientProvider>
    );
    expect(screen.getByLabelText("HR email for GenAI Lead")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save & Draft" })).toBeInTheDocument();
  });

  it("extracts API_KEY from multi-line .env text and hash URL without picking OPENAI_API_KEY", () => {
    const sampleEnv = [
      "APP_ENV=production",
      "OPENAI_API_KEY=sk-or-line15-not-api-key",
      "API_KEY=jp_real_key_12345 # inline note",
      "GEMINI_API_KEY=gem-line16",
    ].join("\n");

    expect(extractApiKeyFromEnvFileText(sampleEnv)).toBe("jp_real_key_12345");
    expect(extractApiKey(sampleEnv)).toBe("jp_real_key_12345");

    setStoredApiKey("");
    window.location.hash = "#api_key=jp_hash_token_999";
    expect(consumeAuthHashFromUrl()).toBe(true);
    expect(getStoredApiKey()).toBe("jp_hash_token_999");
    expect(window.location.hash).toBe("");
    setStoredApiKey("");
  });
});
