# JobPilot — AI Job Search & Application Agent (v4.0)

> Autonomous, human-in-the-loop job search, resume tailoring, outreach, tracking, and AI interview training workspace powered by **FastAPI**, **SQLite + Alembic**, **React + Vite + Tailwind CSS**, and **Google Gemini / OpenRouter** (with deterministic offline fallbacks).

---

## Table of Contents

1. [Overview](#1-overview)
2. [Feature Matrix](#2-feature-matrix)
3. [Architecture & Repository Layout](#3-architecture--repository-layout)
4. [Prerequisites](#4-prerequisites)
5. [Installation & Quick Start](#5-installation--quick-start)
6. [Configuration & `.env` Precedence](#6-configuration--env-precedence)
7. [GCP Setup (Optional)](#7-gcp-setup-optional)
8. [Email Account Integration (Task 32)](#8-email-account-integration-task-32)
9. [Scheduler Automation](#9-scheduler-automation)
10. [Dashboard & Jobie UI](#10-dashboard--jobie-ui)
11. [Job Search Sources & Filters](#11-job-search-sources--filters)
12. [Resume Tailoring & Cover Letter](#12-resume-tailoring--cover-letter)
13. [Recruiter Email Discovery](#13-recruiter-email-discovery)
14. [Freelance Bidding](#14-freelance-bidding)
15. [Interview Preparation & Learning Layer](#15-interview-preparation--learning-layer)
16. [AI Trainer Module (Tasks 33 & 34)](#16-ai-trainer-module-tasks-33--34)
17. [Database Schema & Migrations](#17-database-schema--migrations)
18. [Excel Tracker](#18-excel-tracker)
19. [API Endpoints Reference](#19-api-endpoints-reference)
20. [Daily Execution Workflow](#20-daily-execution-workflow)
21. [Guardrails & Ethics](#21-guardrails--ethics)
22. [Verification Checklist](#22-verification-checklist)
23. [Troubleshooting](#23-troubleshooting)
24. [Deployment Scripts](#24-deployment-scripts)
25. [Roadmap (Tasks 1–35)](#25-roadmap-tasks-135)
26. [README Maintenance Rule & License](#26-readme-maintenance-rule--license)

---

## 1. Overview

JobPilot automates daily job discovery and preparation while keeping a **human in the loop** before any email leaves your machine:

- **Discovers** roles across 10+ live public feeds (remote, India-focused, Greenhouse career boards, and freelance gigs) plus optional Google CSE / SerpAPI search.
- **Sanitizes & Filters** JDs (BeautifulSoup HTML cleanup), enforces India or global-remote geography, and hard-rejects non-tech roles (Sales, Marketing, HR, Recruiter, Finance, Legal) as `SKIP`.
- **Scores & Shortlists** (`0–100`) against your resume-backed **Facts Ledger** (zero fabricated experience).
- **Tailors & Packages** ATS-safe DOCX/PDF resumes (`fabrication_guard: PASS` + `Resume_Diff_*.json`), cover letters with company hooks, Profile Cover Sheets, email drafts, and Stage 6.5 `InterviewPrep_*.docx`.
- **Discovers Contacts** with strict provenance (`jd` → `career_page` → `web_search` → `whois`; never guesses `firstname.lastname@domain`).
- **Drafts & Sends Safely** via **Local Outlook Desktop** (`Display()` only), **Gmail App Password / OAuth**, or **SMTP** — always draft-first (`SEND_MODE=DRAFT_ONLY`).
- **Tracks Everything** in SQLite (`backend/data/jobpilot.db`) with immutable `change_log` + date-wise `Job_Master_Tracker.xlsx` and `Tracker.xlsx`.
- **Trains You** with an in-app **AI Trainer & Coach** (Tasks 33 & 34): visual infographics, worked examples, downloadable DOCX syllabi, code/document reviewer, adaptive mastery path, hands-on labs, Socratic tutor, 5 interviewer persona modes, written-answer rubric grader, SM-2 flashcards, weakness heatmap, daily coach briefing, and 12-week curriculum.

---

## 2. Feature Matrix

| Area | Capabilities |
|---|---|
| **Search & Discovery** | Remotive, RemoteOK, Arbeitnow, Jobicy, Indeed RSS, WeWorkRemotely RSS, Himalayas, HN Hiring, Greenhouse career boards (`databricks`, `gitlab`), Freelancer.com API, plus optional SerpAPI / Google CSE |
| **Filtering** | Hard role filter (rejects Sales/Marketing/HR/Finance/Legal), India priority + global Remote-only rule, recency fallback (`1d → 3d → 7d`), batch + DB deduplication |
| **JD Processing** | BeautifulSoup HTML sanitization (`<style>/<script>` stripped, `<li>` → `- `, block tags → newlines), structured extraction, email provenance fields |
| **Resume Tailoring** | JD-scoped JSON transformer, Facts Ledger `validate_claims_against_ledger`, `fabrication_guard: PASS`, `Resume_Diff_*.json`, 4 profile archetypes, Windows `MAX_PATH`-safe slugs |
| **Outreach** | Company-hook cover letter, email draft, one-click **Draft in Outlook** (`CoInitialize` + `Display()` only), gated `Send SMTP` (connected Gmail → Outlook App Password → `.env` SMTP → Live Local Outlook Desktop fallback) |
| **Contact Discovery** | JD scan → company `/careers` & `/contact` → Google CSE → bounded WHOIS; one-click **Find HR Email** button + **Search Google** X-Ray link; zero email guessing |
| **Tracking & Exports** | SQLite source of truth, immutable `change_log`, `Job_Master_Tracker.xlsx` (`Summary`, `Active_Applications`, `Archive`, `History_Log` with second-precision dedupe) + 6-sheet `Tracker.xlsx` |
| **Interview Prep** | Per-JD questionnaire DOCX, adaptive mock interview simulator (4 rounds, voice/WPM/filler metrics), STAR story bank with A/B/C variants, study packs (HTTP 200 URL checks), SM-2 flashcards, company playbooks, weakness heatmap, daily briefing, 12-week roadmap |
| **AI Trainer (Tasks 33–34)** | Teacher Mode for any topic (with **Visual Flow Infographic**, comparison table, worked code/numeric examples, pitfalls, Q&A, official diagram links, **Listen** TTS), `TrainingSyllabus_*.docx` + `PracticePack_*.docx`, multi-format upload reviewer (`.py/.sql/.ipynb/.txt/.docx/.pdf/.csv/.json`), Adaptive Mastery Path, Hands-On Lab Sandbox, Socratic Tutor, 5 Interviewer Persona Modes, AI-Graded Written Answers, Optimum Usage Guide |
| **UI Theme & UX** | **Jobie** deep royal indigo-purple sidebar (`#40189D` gradient, custom SVG logo, sticky collapsible `w-[252px] ↔ w-[78px]`, floating toggle pill, curved white active pill), vibrant 4-card KPI strip (`#4E36E2`, `#45A5FF`, `#1AC973`, `#95D614`), clean `#F5F6FB` canvas, Hero search + Featured Jobs + Filter sidebar + Sort dropdown, internally scrollable Kanban columns, non-blank empty states, mobile bottom nav |
| **Accounts (Task 32)** | Zero-Cloud-Console Gmail App Password login (Fernet-encrypted at rest), optional Google OAuth2 + Token JSON import, Local Outlook live MAPI session detection & Test Draft (no password stored), Dashboard header connection badges |
| **Deployment** | Consolidated under `deploy/`: `deploy.sh`, `deploy_gcp.py`, `setup_gcp_cloud_deploy.ps1`, `cloudbuild.yaml`, `clouddeploy.yaml`, `cloudrun-backend.yaml`, `skaffold.yaml` |

---

## 3. Architecture & Repository Layout

```text
Insta-Hire/
├── backend/                     # FastAPI + SQLAlchemy 2 + Alembic + Pipeline + Tests
│   ├── alembic/                 # Migrations 0001 → 0011_task34_teacher_advanced
│   ├── app/
│   │   ├── main.py              # App factory, CORS, exception handlers, /api/v1 routers
│   │   ├── config.py            # Typed pydantic-settings (.env & backend/.env)
│   │   ├── db.py                # SQLite WAL + foreign_keys=ON + 30s busy_timeout
│   │   ├── models/              # ORM entities & enums
│   │   ├── repositories/        # Audit/change_log hooks & settings repo
│   │   ├── schemas/             # Pydantic request/response schemas
│   │   ├── api/                 # auth, jobs, applications, emails, email_accounts,
│   │   │                        # resumes, runs, settings, stats, insights, learning,
│   │   │                        # freelance, trainer, trainer_advanced, automation, deploy
│   │   ├── services/            # tailoring, scoring, contact_discovery, llm_client,
│   │   │                        # token_crypto, trainer_service, trainer_advanced_service,
│   │   │                        # learning_engine_service, interview_sim_service,
│   │   │                        # story_bank_service, freelance, user_config, gcs_state
│   │   ├── agent/               # orchestrator, phases 0-10, tools (mail, fetch, search,
│   │   │                        # docs, excel), prompts, guards, critic_agent
│   │   └── utils/               # paths (resolve_under_base), hashing, logging, time_ist
│   ├── data/                    # Local SQLite DB (jobpilot.db), Applications/, Training/, logs/
│   ├── secrets/                 # Optional local gmail_credentials.json / gmail_token.json
│   ├── tests/                   # 67+ pytest tests covering pipeline, auth, Task 32/33/34
│   ├── Dockerfile
│   ├── alembic.ini
│   └── pyproject.toml
├── frontend/                    # React 18 + Vite 6 + TypeScript + Tailwind CSS + Vitest
│   ├── src/
│   │   ├── api/client.ts        # Typed API client & protected file downloader
│   │   ├── components/          # Layout (sticky collapsible Jobie sidebar), JobCard,
│   │   │                        # EmailAccountTab, TrainerAdvancedPanel, EmptyState,
│   │   │                        # MatchRing, StatusBadge, WelcomeSplash, DataTable, etc.
│   │   ├── pages/               # Dashboard, Jobs, Applications, ApplicationDetail,
│   │   │                        # ApprovalQueue, Replies, Resumes, RunHistory,
│   │   │                        # InterviewCoach, StoryBank, LearningHub, FreelanceBids,
│   │   │                        # Trainer, Settings
│   │   ├── hooks/useToast.tsx
│   │   ├── types/api.ts
│   │   └── routes.tsx
│   ├── e2e/smoke.spec.ts
│   ├── vite.config.ts           # Dynamic /api proxy reading backend/.env API_KEY
│   ├── tailwind.config.ts       # Jobie theme tokens
│   ├── Dockerfile
│   └── package.json
├── deploy/                      # All cloud deployment scripts & manifests
│   ├── deploy.sh
│   ├── deploy_gcp.py
│   ├── setup_gcp_cloud_deploy.ps1
│   ├── cloudbuild.yaml
│   ├── clouddeploy.yaml
│   ├── cloudrun-backend.yaml
│   └── skaffold.yaml
├── docs/                        # ARCHITECTURE.md, DECISIONS.md, PROMPTS.md, RUNBOOK.md,
│                                # JobPilot_Master_Prompt.md
├── scripts/                     # authorize_gmail.py, backup_db.sh, export_excel.py,
│                                # open_dashboard.py, run_agent.py, seed_demo.py
├── .env / .env.example
├── docker-compose.yml
├── Makefile
├── CHANGELOG.md
└── README.md
```

---

## 4. Prerequisites

- **Python** `3.11+` (`backend/.venv`)
- **Node.js** `18+` (for `frontend/`)
- **Microsoft Outlook Desktop** (Windows, optional — required for `win32com` local drafts & live session detection)
- **LLM API Key** (optional — `GEMINI_API_KEY` or `OPENROUTER_API_KEY`; deterministic offline fallbacks work without keys)
- **Google Cloud CLI (`gcloud`)** (optional — only if deploying to Cloud Run)

---

## 5. Installation & Quick Start

### 1. Backend Setup
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
alembic upgrade head
```

### 2. Frontend Setup
```powershell
cd frontend
npm install
```

### 3. Environment Variables
Copy `.env.example` to `.env` (and keep `API_KEY` **identical** in root `.env` and `backend/.env`!):
```powershell
cp .env.example .env
cp backend\.env.example backend\.env
```

### 4. Run Locally (Two Terminals)
```powershell
# Terminal 1 — Backend (use --reload so new routes auto-load; port 8000 or 8001)
cd backend
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8001 --reload

# Terminal 2 — Frontend (http://localhost:5173)
cd frontend
npm run dev
```

*(Check `frontend/.env` → `VITE_BACKEND_URL=http://127.0.0.1:8001` matches your backend port.)*

### 5. Docker Compose (Alternative)
```bash
docker compose up --build
```

---

## 6. Configuration & `.env` Precedence

Local `backend/app/config.py` loads **only**:
1. Root `.env`
2. `backend/.env` *(overrides root `.env`)*
3. Process environment variables *(highest precedence)*

> Repo-root `secrets.txt` is **not** auto-loaded in local development (it is only read when `ENV_SECRETS_FILE`, `/app/env/secrets.txt`, or `GCP_ENV_SECRET_NAME` is explicitly set for cloud runs).

**Important keys:**

| Key | Default / Notes |
|---|---|
| `API_KEY` | Required. Keep identical in `.env` and `backend/.env` (VS Code's `python.terminal.useEnvFile` injects root `.env`!). |
| `APP_ENV` | `development` / `production` / `test` |
| `DATABASE_URL` | `sqlite:///./data/jobpilot.db` |
| `DATA_DIR` | `./data` |
| `SEND_MODE` | `DRAFT_ONLY` *(safe default)* or `AUTO_SEND` |
| `MAX_JOBS_PER_RUN` | `15` (1–100) |
| `MAX_EMAILS_PER_DAY` | `10` (1–50) |
| `SCHEDULE_CRON` | `0 7 * * *` (`Asia/Kolkata`) |
| `LLM_PROVIDER` | `auto` / `gemini` / `openrouter` |
| `GEMINI_API_KEY` / `GEMINI_MODEL` | Optional Google Gemini credentials |
| `OPENROUTER_API_KEY` / `OPENROUTER_MODEL` | Optional OpenRouter credentials |
| `MAIL_PROVIDER` | `outlook` / `gmail` / `imap` |
| `SMTP_HOST` / `SMTP_PORT` / `SMTP_USER` / `SMTP_PASS` | Optional fallback (Settings → Email & Account or Local Outlook work without these) |
| `SEARCH_PROVIDER` / `SEARCH_API_KEY` / `GOOGLE_CSE_CX` | Optional `serpapi` or `google_cse` |
| `TOKEN_ENCRYPTION_KEY` | Optional custom key for Fernet encryption of `email_accounts.token_encrypted` (defaults to SHA-256 of `API_KEY`) |

Owner-editable profile settings (target roles, locations, remote-only flag, daily limit, enabled sources, email/cover templates) are stored in SQLite and edited via **Settings → Profile & Pipeline**, with server-enforced RBAC whitelist (`role`, `permissions`, `user_id` rejected).

---

## 7. GCP Setup (Optional)

All deployment scripts live under `deploy/`:

```powershell
# Bash deployer (Cloud Run Job + Cloud Deploy + paused Cloud Scheduler)
& "C:\Program Files\Git\bin\bash.exe" .\deploy\deploy.sh --check
& "C:\Program Files\Git\bin\bash.exe" .\deploy\deploy.sh

# Full Python deployer (frontend + backend Cloud Run services + Job + Scheduler)
python .\deploy\deploy_gcp.py --check
python .\deploy\deploy_gcp.py
```

Required APIs: `run`, `cloudbuild`, `artifactregistry`, `cloudscheduler`, `clouddeploy`, `gmail`, `secretmanager`. New Cloud Scheduler jobs stay **PAUSED** until explicitly approved in the Dashboard's **Daily Automation Finalization** panel.

---

## 8. Email Account Integration (Task 32)

Open **`Settings → Email & Account`** (`/settings?tab=email`):

### Gmail (No Google Cloud Console Required)
- Enter your **Gmail address** + 16-character **[Google App Password](https://myaccount.google.com/apppasswords)** and click **Connect Gmail**.
- Verified live via SMTP TLS (`smtp.gmail.com:587`), **Fernet-encrypted** in SQLite (`email_accounts.token_encrypted`), never stored plaintext.
- Includes **Open Gmail**, **Test Connection**, **Sync Replies**, and **Disconnect**.
- Optional **Advanced** section supports **Google Cloud OAuth2** (`openid`, `email`, `profile`, `gmail.compose`, `gmail.readonly`) and **Import Token JSON** (`backend/secrets/gmail_credentials.json`).

### Local Outlook (Windows Desktop — Zero Password)
- Calls `GET /api/v1/emails/outlook/health` via per-thread `pythoncom.CoInitialize()` / `CoUninitialize()` MAPI inspection.
- Shows Outlook running state, detected live account (`account_name`, `account_email`), Inbox & Drafts counts.
- Actions: **Detect Outlook**, **Verify Login**, **Test Draft** (`Display()` only — never sends), **Open Outlook Web**, and **Disconnect**.
- Passwords are **never** requested or stored.

### Gated `Send SMTP` Priority Order
When you explicitly confirm inside the **`Send SMTP`** modal (`confirm_send: true`):
1. Connected encrypted **Gmail** App Password in `email_accounts`
2. Connected encrypted **Outlook** App Password in `email_accounts`
3. `SMTP_HOST` / `SMTP_USER` / `SMTP_PASS` in `backend/.env`
4. **Live Local Outlook Desktop** (`OutlookComProvider`) on Windows when signed in

---

## 9. Scheduler Automation

- Default cron: `0 7 * * *` (`Asia/Kolkata`).
- Local CLI execution: `python scripts/run_agent.py`.
- Cloud Scheduler triggers the Cloud Run Job once per day (stays `PAUSED` until approved in Dashboard).

---

## 10. Dashboard & Jobie UI

- **Jobie Palette:** Deep purple gradient sidebar (`#40189D → #2D0E75`), crisp `#F5F6FB` canvas, white `#FFFFFF` cards (`18px` radius), vibrant KPI cards (`#4E36E2`, `#45A5FF`, `#1AC973`, `#95D614`).
- **Modern Collapsible Sidebar:** Sticky full-height (`sticky top-0 h-screen`), custom SVG **JobPilot** logo mark, grouped sections (`Main`, `Outreach`, `Career Prep`, `System`), **floating edge + header + bottom collapse toggles** (`w-[252px] ↔ w-[78px]`, persisted in `localStorage`), hidden scrollbar track, curved white active pill.
- **Relocated Action Stack:** Bottom sidebar buttons were removed — **Download Excel** and **Master Excel Log** live in **Applications / Tracker** header; **Set / Update API Key** lives in **Settings → Credential & LLM Status**.
- **Key Screens:**
  - **Dashboard:** Hero 3-part search bar, Gmail/Outlook live status badges, 4 Jobie KPI cards, Today's AI Briefing, centered **Featured Jobs** (3-col bookmarkable grid + `View all`), Top Companies strip, Funnel/Score charts, Source Health audit, 4-column footer.
  - **Jobs:** 3-input search bar (`Enter Job title` | `Enter location` | `Years of experience` + `Search`), left **Filter Sidebar** (Salary LPA, Status, Work Mode, Min Score, Sources, Bookmarked Only with live counts), `All Jobs (N)` + Sort dropdown, 2-col card grid, slide-over JD drawer + FAB quick actions.
  - **Applications / Tracker:** Internally scrollable Kanban columns (`lg:max-h-[calc(100vh-210px)]`) + Table toggle + Excel exports.
  - **AI Trainer (`/trainer`):** 6 tabs including Teacher Mode, Syllabus & Downloads, Upload & Review, Mock Interview, **Mastery, Labs & Socratic**, and Optimum Usage Guide.
- **Empty States:** Every panel renders an explanatory audit trail (never blank).

---

## 11. Job Search Sources & Filters

- **Live Built-in Fetchers (10):** `remotive_public`, `remoteok_data`, `arbeitnow_public`, `jobicy_data`, `indeed_rss`, `weworkremotely_rss`, `himalayas_public`, `hn_hiring_public`, `company_careers` (Greenhouse), `freelance_feeds` (Freelancer.com).
- **Optional Paid/Keyed Search:** `serpapi`, `google_cse` (fixed to pass `google_cse_cx`).
- **Filters:** India cities + global Remote-only, negative role title rejection (`Sales`, `Account Executive`, `Marketing`, `HR`, `Recruiter`, `Finance`, `Legal`, `Director of Sales`), recency (`1d → 3d → 7d`), dedupe hash.
- Every attempt writes a `search_log` row and feeds the Dashboard **Source Health** widget.

---

## 12. Resume Tailoring & Cover Letter

- JD-scoped JSON transformer reorders skills/bullets strictly from the active **Facts Ledger**.
- `fabrication_guard: PASS` required before rendering DOCX/PDF; saves `Resume_Diff_*.json`.
- 4 role archetypes (`genai_architect`, `lead_data_scientist`, `delivery_manager`, `analytics_manager`).
- Path lengths are capped (`folder <= 55`, `Resume_Diff <= 45`, `InterviewPrep <= 45`) to stay safely under Windows' 260-char `MAX_PATH`.
- Cover letter includes verified company-specific hooks from `company_briefs`.

---

## 13. Recruiter Email Discovery

4-tier provenance-strict pipeline (`backend/app/services/contact_discovery.py`):
1. Direct JD scan (`jd`, `HIGH`)
2. Official company `/careers` & `/contact` (`career_page`)
3. Public search via Google CSE (`web_search`)
4. Bounded WHOIS domain lookup (`whois`, `LOW` — blocked from `AUTO_SEND`)

No `firstname.lastname@domain` guessing. Every `JobCard` in `Needs_Email_Manual_Entry` includes a one-click **`Find HR Email`** button plus a **`Search Google`** X-Ray link fallback.

---

## 14. Freelance Bidding

`backend/app/services/freelance.py` parses project briefs, generates phased proposals (fixed to call `gemini.generate(...)` cleanly with deterministic fallback), and persists bids in `freelance_bids` (`/freelance`).

---

## 15. Interview Preparation & Learning Layer

- Per-JD `InterviewPrep_*.docx` (technical, architecture, behavioral STAR, gap-drill, questions to ask).
- Adaptive multi-turn **Mock Interview Simulator** (4 rounds, WPM/filler/pause delivery metrics, debrief DOCX).
- **STAR Story Bank** with 64-dim cosine matching and epsilon-greedy A/B/C phrasing variants.
- **Study Packs** with HTTP 200 URL validation, **SM-2 Flashcards** (15/day queue), **Company Playbooks** (`⚠ unverified` flags), **Weakness Heatmap**, **Daily AI Coach Briefing**, and **12-Week Curriculum** (auto-rebalance on `Skipped`).

---

## 16. AI Trainer Module (Tasks 33 & 34)

Navigate to **`/trainer`** (`Career Prep → AI Trainer`):

1. **Teach Me** — Any topic + role + skill level + optional JD. Generates a rich primer, **5-stage Visual Architecture Flow Infographic**, comparison matrix table, worked code/numeric examples (with a built-in deep blueprint for **Tokenization** + LLM JSON enrichment), pitfalls, 6+ graded Q&A, 4-week syllabus, rubric, and official visual diagram links.
2. **Syllabus & Downloads** — Interactive visual viewer, one-click browser TTS **`Listen`** narration, and downloadable **`TrainingSyllabus_{Topic}.docx`** & **`PracticePack_{Topic}.docx`**.
3. **Upload & Review** — Drag-drop `.py`, `.sql`, `.ipynb`, `.txt`, `.docx`, `.pdf`, `.csv`, `.json` for **Code Review** or **JD Document Review**; flags `Needs_Manual_Review` on insufficient content; downloads **`CodeReview_{File}_{Date}.docx`**.
4. **Mock Interview** — Embeds the full adaptive `InterviewCoach`.
5. **Mastery, Labs & Socratic (Task 34):**
   - **Adaptive Mastery Path:** `skills_graph` + `learner_state` deterministic planner + 5-Q diagnostic quiz (`+20`/`−5` bounded `0–100`, `≥85` = `Mastered`).
   - **Hands-On Lab Sandbox:** Runnable SQL/Python labs with starter code, regex/AST auto-grader, and attempt history.
   - **Socratic Tutor:** Question-first multi-turn probing (summary after 4 user turns).
   - **Written Answer Grader & 5 Interviewer Modes:** `Strict Technical`, `Friendly Peer`, `Executive Panel`, `Rapid-Fire`, `Case-Study`.
6. **How to Use Optimally** — Pinned Morning / Shortlist / Tailor & Draft / AI Trainer / Evening / Weekly guide.

---

## 17. Database Schema & Migrations

SQLite (`backend/data/jobpilot.db`, `WAL` mode, `foreign_keys=ON`, `busy_timeout=30000`), managed by Alembic (`0001` → `0011_task34_teacher_advanced`):

- **Core:** `companies`, `jobs`, `job_scores`, `contacts`, `applications`, `documents`, `emails`, `response_log`, `runs`, `run_events`, `run_locks`, `search_log`, `change_log`, `settings`, `candidate_profile`, `resumes`, `facts_ledgers`, `suppression_list`, `freelance_bids`
- **Intelligence & Quality:** `company_briefs`, `salary_benchmarks`, `ats_reports`, `critiques`, `weekly_insights`, `skill_gaps`
- **Learning & Practice:** `interview_sessions`, `delivery_metrics`, `story_bank`, `story_variants`, `study_packs`, `flashcards`, `company_playbooks`, `topic_scores`, `daily_briefings`, `curriculum_roadmap`
- **Accounts (Task 32):** `email_accounts` (Fernet-encrypted `token_encrypted`)
- **AI Trainer (Tasks 33–34):** `training_content`, `uploaded_practice`, `reviews`, `skills_graph`, `learner_state`, `labs`, `lab_attempts`, `written_answers`, `socratic_sessions`

---

## 18. Excel Tracker

- **`Job_Master_Tracker.xlsx`** (`GET /api/v1/exports/master-tracker.xlsx`): `Summary`, `Active_Applications`, `Archive`, `History_Log` (append-only, second-precision dedupe).
- **`Tracker.xlsx`** (`GET /api/v1/exports/tracker.xlsx`): 6-sheet operational tracker.
- File-lock fallback saves timestamped `Job_Master_Tracker_YYYYMMDD_HHMM.xlsx` automatically on `PermissionError`.

---

## 19. API Endpoints Reference

All routes are mounted under **`/api/v1`**:

| Group | Endpoints |
|---|---|
| Health & Auth | `GET /health`, `POST /auth/login`, `GET /auth/verify`, `POST /auth/logout` |
| Runs | `GET /runs`, `POST /runs`, **`GET /runs/latest`**, `GET /runs/{run_id}` |
| Jobs | `GET /jobs`, `GET /jobs/{id}`, `POST /jobs/{id}/create-outlook-draft`, **`POST /jobs/{id}/find-contact`**, `POST /jobs/{id}/send-smtp`, `POST /jobs/{id}/discard-draft` |
| Applications & Emails | `GET /applications`, `GET/PATCH /applications/{id}`, `POST /applications/{id}/send-draft`, `POST /emails/{id}/send`, `GET /emails/outlook/health`, `GET /emails/outlook/status`, `POST /emails/outlook/sync-sent`, `GET/POST /emails/suppressions`, `GET /files?path=...`, `GET /files/{doc_id}` |
| Email Accounts (Task 32) | `GET /email-accounts`, `POST /email-accounts/direct-login`, `POST /email-accounts/gmail/oauth/start`, `GET /email-accounts/gmail/oauth/callback`, `POST /email-accounts/gmail/import-token`, `POST /email-accounts/gmail/test`, `POST /email-accounts/gmail/sync-replies`, `POST /email-accounts/gmail/disconnect`, `POST /email-accounts/outlook/detect`, `POST /email-accounts/outlook/test-draft`, `POST /email-accounts/outlook/disconnect` |
| Stats & Exports | `GET /stats/dashboard`, `GET /stats/search-log`, `GET /exports/tracker.xlsx`, `GET /exports/master-tracker.xlsx`, `POST /exports/sync` |
| Settings & Resumes | `GET/PUT /settings`, `GET/PUT /settings/profiles/{user_id}`, `GET/POST /resumes` |
| Learning & Freelance | `/learning/*` (interviews, stories, study packs, flashcards, playbooks, heatmap, briefing, curriculum), `/freelance/*` |
| AI Trainer (Tasks 33–34) | `GET /training/guide`, `GET /training/syllabus`, `POST /training/teach`, `GET /training/download/{id}/{kind}`, `GET /training/reviews`, `POST /training/upload-review`, `GET /training/reviews/{id}/download`, **`GET /training/advanced/mastery`**, **`POST /training/advanced/mastery/quiz`**, **`GET/POST /training/advanced/labs`**, **`POST /training/advanced/labs/{id}/submit`**, **`GET /training/advanced/modes`**, **`POST /training/advanced/socratic/start`**, **`POST /training/advanced/socratic/{id}/turn`**, **`GET/POST /training/advanced/written-answers`** |

---

## 20. Daily Execution Workflow

`orchestrator.py` coordinates Phases 0–10:
`Preflight → Sync Replies → Search (search_log) → Score (role filter + rubric) → Contacts (provenance) → Tailor (Facts Ledger + diff) → Cover Letter → Email Draft → Stage 6.5 Interview Prep → Package Artifacts → Excel Sync → Morning Report`

Final run report persisted in `runs` (`counts_json`, `errors_json`, `report_md`) and `backend/data/Applications/Run_Logs/{YYYY-MM-DD}_run_log.md`.

---

## 21. Guardrails & Ethics

- **Facts Ledger only:** Zero fabricated skills, dates, titles, or metrics.
- **Draft-first default:** `SEND_MODE=DRAFT_ONLY`. No email is sent without explicit user confirmation (enforced across `send-smtp`, `send-draft`, and `emails/{id}/send` with suppression list + daily cap).
- **No guessed emails:** Only verbatim/verified public addresses with source URLs.
- **No secret leakage:** `.env`, `secrets/`, `secrets.txt`, `data/`, and `*.db` are git-ignored; OAuth/App Password tokens are Fernet-encrypted; Outlook passwords are never stored.
- **Fault isolation:** Per-source and per-job errors flag `needs_manual_review = True` without crashing the pipeline.

---

## 22. Verification Checklist

```powershell
# Backend test suite
cd backend
.\.venv\Scripts\python.exe -m pytest

# Apply migrations
.\.venv\Scripts\alembic.exe upgrade head

# Frontend tests & production build
cd ..\frontend
npm test -- --run
npm run build
```

Verify live endpoints:
- `GET http://127.0.0.1:8001/api/v1/health` → `200 OK`
- `GET http://127.0.0.1:8001/api/v1/emails/outlook/health` → `healthy` (when Outlook Desktop is open)
- `GET http://localhost:5173/api/v1/jobs?size=3` → `200 OK`
- `GET http://localhost:5173/api/v1/training/guide` → `200 OK`

---

## 23. Troubleshooting

| Issue | Cause | Fix |
|---|---|---|
| `Invalid or missing X-API-Key header` | `.vscode/settings.json` injects root `.env`'s `API_KEY` into VS Code terminals, conflicting with a different `API_KEY` in `backend/.env` | Keep `API_KEY` identical in both `.env` and `backend/.env`; Vite proxy injects it dynamically in dev |
| `404 Not Found` on new routes (`/training`, `/email-accounts`) | Backend started without `--reload` (stale process) | Restart uvicorn with `--reload` |
| Port `8000` returns `404` / another app's API | Another project listening on `127.0.0.1:8000` | Stop that process or run JobPilot on `8001` with `VITE_BACKEND_URL=http://127.0.0.1:8001` |
| `SMTP credentials missing` | `SMTP_PASS` blank and no Gmail App Password saved | Connect Gmail App Password or sign into Local Outlook Desktop (automatic fallback on Windows) |
| Dummy `careers@acmedata.in` draft in Outlook | Generated by running `test_task26_27_28_rbac_smtp_gcp.py` fixture data | Safe to discard in Outlook; not in `backend/data/jobpilot.db` |
| `Errno 2` writing long filenames on Windows | Path exceeded 260-char `MAX_PATH` | Fixed by capped slugs in `tailoring.py` and `interview_prep.py` |
| `UserWarning: <built-in function any>` at startup | Upstream `google-genai==0.8.0` typing bug | Harmless third-party warning |

---

## 24. Deployment Scripts

- [`deploy/deploy.sh`](deploy/deploy.sh) — One-file Bash GCP deployment (Cloud Run Job, Cloud Deploy, paused Cloud Scheduler)
- [`deploy/deploy_gcp.py`](deploy/deploy_gcp.py) — Full Python GCP deployer (frontend + backend Cloud Run services, Job, Scheduler)
- [`deploy/setup_gcp_cloud_deploy.ps1`](deploy/setup_gcp_cloud_deploy.ps1) — PowerShell Cloud Deploy bootstrap

---

## 25. Roadmap (Tasks 1–35)

| Range / Task | Deliverable | Status |
|---|---|---|
| Tasks 1–10 | Core FastAPI backend, SQLite WAL, Alembic, Facts Ledger, HTML sanitizer, scoring, tailoring, contact discovery, Excel export, React dashboard | ✅ Done |
| Tasks 11–20 | Critic agent, company recon, ATS simulator, salary intel, weekly insights, interview simulator, STAR story bank, study packs, SM-2 flashcards, 12-week curriculum | ✅ Done |
| Tasks 21–24 | Jobspot UI overhaul, Outlook COM fix (`CoInitialize` + pre-flight + health), one-click draft, inline manual HR email | ✅ Done |
| Tasks 25–30 | Universal multi-profile search, freelance bidding, RBAC whitelist, SMTP confirmation/cap/suppression, GCP Cloud Deploy, automation finalization, contact traceability | ✅ Done |
| Task 31 | Repo reorganization (`backend/`, `frontend/`, `deploy/`, `docs/`, `scripts/`), local `.env` precedence fix, Windows `MAX_PATH` fix, Jobie theme + collapsible sticky sidebar | ✅ Done |
| Task 32 | Email & Account setup (zero-Cloud-Console Gmail App Password w/ Fernet encryption, optional OAuth, Local Outlook live login, Dashboard badges) | ✅ Done |
| Task 33 | AI Interview Trainer (`Teach Me` w/ infographics/tables/examples/pitfalls/references, DOCX syllabus/practice downloads, upload code & JD document reviewer, optimum usage guide) | ✅ Done |
| Task 34 | 10 Advanced Teacher features (Adaptive Mastery Path, Hands-On Lab Sandbox, TTS Voice Narration, SM-2 Flashcards, 12-Week Roadmap, Socratic Tutor, 5 Interviewer Modes, Written Answer Grader, Company Packs, Analytics & Daily Brief) | ✅ Done |
| Task 35 | Comprehensive, single-source-of-truth `README.md` with mandatory update rule | ✅ Active |

---

## 26. README Maintenance Rule & License

### Mandatory Update Rule
Whenever a new task, feature, UI screen, database table, API endpoint, env var, or deployment script is added:
1. Update the **Feature Matrix** (§2) and the relevant detail section.
2. Add new DB tables (§17), API endpoints (§19), and env vars (§6).
3. Update the **Roadmap** table (§25) with task ID and status.
4. Re-run backend/frontend verification commands (§22) and document any notable fixes in §23.

### License
MIT License. Built for **Shashank Abhishek** — GenAI Solution Architect & Delivery Manager.
