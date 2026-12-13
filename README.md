# 🤖 AI Job Search & Application Agent

An autonomous, intelligent job search and application tool that searches multiple job portals, tailors your resume, generates cover letters, creates email drafts, and tracks your applications — all with human-in-the-loop approval.

---

## 📋 Table of Contents

1. [Overview](#-overview)
2. [Features](#-features)
3. [Architecture](#-architecture)
4. [Prerequisites](#-prerequisites)
5. [Installation](#-installation)
6. [Configuration](#-configuration)
7. [GCP Setup](#-gcp-setup)
8. [Email Integration (Gmail API)](#-email-integration-gmail-api)
9. [Outlook Integration](#-outlook-integration)
10. [Scheduler Automation](#-scheduler-automation)
11. [Dashboard & UI](#-dashboard--ui)
12. [Job Search Sources](#-job-search-sources)
13. [Resume Tailoring & Cover Letter](#-resume-tailoring--cover-letter)
14. [Recruiter Email Discovery](#-recruiter-email-discovery)
15. [Freelance Bidding](#-freelance-bidding)
16. [Interview Preparation](#-interview-preparation)
17. [Deployment Script](#-deployment-script)
18. [Troubleshooting](#-troubleshooting)
19. [Project Structure](#-project-structure)
20. [License](#-license)

---

## 🎯 Overview

The AI Job Search & Application Agent is a production-grade, semi-autonomous tool designed for professionals who want to automate their job search while maintaining complete control over what gets sent. It:

- **Searches** multiple job portals (LinkedIn, Naukri, JobsAhead, Monster, Indeed, Upwork, and more)
- **Parses** job descriptions and extracts required skills, emails, and application URLs
- **Scores** jobs against your profile (0–100 match score)
- **Tailors** your resume and cover letter per job (never fabricates experience)
- **Discovers** publicly listed HR/recruiter emails
- **Creates** Outlook drafts or sends via Gmail API
- **Tracks** every application with date-wise Excel logs and SQLite DB
- **Generates** interview prep questionnaires dynamically
- **Runs daily** via Cloud Scheduler or Windows Task Scheduler
- **Deploys** via a single GCP script

**Your Profile Context:** GenAI Solution Architect / Delivery Manager with 12+ years of experience leading 2 projects. Core expertise: GenAI, Azure OpenAI, GCP, Databricks, SAS, SQL, Power BI, Alteryx.

---

## ✨ Features

### Job Discovery
| Feature | Description |
|---|---|
| Multi-portal search | LinkedIn, Naukri, JobsAhead, Monster/Foundit, Indeed, TimesJobs, Shine, Hirist, Instahyre, CutShort, Wellfound, Google Jobs |
| Freelance platforms | Upwork, Freelancer.com, Toptal (bid proposal generation) |
| Multi-profile search | GenAI Architect, Data Analytics Manager, Delivery Manager, Cloud Architect, Freelance Consultant |
| Geography rules | India priority; international = remote only |
| Date filtering | Last 24 hours / 3 days / 7 days |
| HTML sanitization | BeautifulSoup cleans raw scraped HTML |

### Application Automation
| Feature | Description |
|---|---|
| Resume tailoring | JD-scoped JSON transformer with fabrication guard |
| Cover letter generation | Per-role, company-specific, with JD hook |
| Email drafting | Outlook draft or SMTP send; never auto-sends |
| One-click Outlook draft | `win32com.client` opens composed email for review |
| Gmail API send | For cloud/headless execution |
| Human confirmation | Final approval gate before any email is sent |

### Tracking & Reporting
| Feature | Description |
|---|---|
| SQLite DB | Source of truth for dashboard |
| Excel Master Tracker | `Job_Master_Tracker.xlsx` with Summary, Active, Archive, History sheets |
| Status history | Append-only log (never overwrite) |
| Follow-up reminders | 3/7/14 days post-application |
| Daily AI briefing | "Today's priority" + insights |
| Source traceability | Job URL + email source URL per record |

### Interview Prep
| Feature | Description |
|---|---|
| Mock interview chat | Multi-turn, adaptive follow-ups, scored per answer |
| STAR story bank | Extracted from resume, vectorized, reusable |
| Per-JD study packs | Generated for each skill gap |
| Flashcards | SM-2 spaced repetition |
| Weakness heatmap | Per-topic scores over 30 days |
| 12-week curriculum | Auto-generated upskilling roadmap |

### Advanced
| Feature | Description |
|---|---|
| Critic agent | Scores every artifact; max 2 revise loops |
| Company recon | Public brief per company + hiring manager |
| ATS simulator | Keyword coverage score + A/B variant testing |
| Salary intelligence | P25/P50/P75 benchmarks + negotiation prep |
| Feedback loop | Weekly pattern analysis from responses |

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    Scheduler (Cloud/Cron)                    │
│                    Daily 7:00 AM IST                         │
└─────────────────────────┬───────────────────────────────────┘
                          │
┌─────────────────────────▼───────────────────────────────────┐
│                   Orchestrator (LangGraph)                   │
├─────────────────────────────────────────────────────────────┤
│  Scout → JD-Analyst → Tailor → Outreach → Interviewer       │
│                              ↓                               │
│                         Critic Agent                         │
│                    (PASS / REVISE loop)                      │
└─────────────────────────┬───────────────────────────────────┘
                          │
        ┌─────────────────┼─────────────────┐
        ▼                 ▼                 ▼
┌──────────────┐  ┌──────────────┐  ┌──────────────┐
│  SQLite DB   │  │  Excel Log   │  │  Artifacts   │
│  (jobs.db)   │  │ (Tracker)    │  │  (Folders)   │
└──────┬───────┘  └──────────────┘  └──────────────┘
       │
       ▼
┌──────────────────────────────────────────────────────────────┐
│                     Dashboard (React)                         │
│  Home │ Jobs │ Tracker │ Practice │ Freelance │ Settings     │
└──────────────────────────────────────────────────────────────┘
       │
       ▼
┌──────────────────────────────────────────────────────────────┐
│                   Email Layer                                 │
│  Outlook (win32com)  │  Gmail API  │  SMTP                    │
└──────────────────────────────────────────────────────────────┘
```

---

## 📦 Prerequisites

| Requirement | Minimum Version | Notes |
|---|---|---|
| Python | 3.10+ | Use `pyenv` or system Python |
| Node.js | 18+ | For React dashboard |
| Git | 2.x | Clone repo |
| GCP Account | — | For Cloud Run, Scheduler, Gmail API |
| Microsoft Outlook | Desktop app | For `win32com` draft creation (Windows only) |
| Gmail Account | — | For Gmail API send (optional) |
| Windows / Linux | — | Outlook requires Windows; Gmail API works anywhere |

---

## 🚀 Installation

### Step 1: Clone the Repository
```bash
git clone https://github.com/your-org/ai-job-agent.git
cd ai-job-agent
```

### Step 2: Create Python Virtual Environment
```bash
python -m venv venv

# Windows
venv\Scripts\activate

# Linux/Mac
source venv/bin/activate
```

### Step 3: Install Dependencies
```bash
pip install -r requirements.txt
```

`requirements.txt` includes:
```
fastapi
uvicorn
sqlalchemy
openpyxl
python-docx
beautifulsoup4
requests
selenium
playwright
win32com-client ; sys_platform == "win32"
pywin32 ; sys_platform == "win32"
google-api-python-client
google-auth-httplib2
google-auth-oauthlib
langgraph
crewai
python-dotenv
pandas
```

### Step 4: Install Frontend Dependencies
```bash
cd frontend
npm install
cd ..
```

### Step 5: Set Up Environment Variables
```bash
cp .env.example .env
```

Edit `.env`:
```env
# App
APP_ENV=development
DAILY_APPLICATION_LIMIT=20
MATCH_SCORE_THRESHOLD=75
AUTO_SEND=false

# Database
DB_PATH=./data/jobs.db
EXCEL_TRACKER_PATH=./data/Job_Master_Tracker.xlsx

# GCP
GCP_PROJECT_ID=your-project-id
GCP_REGION=asia-south1

# Gmail API
GMAIL_CREDENTIALS_FILE=./credentials.json
GMAIL_TOKEN_FILE=./backend/secrets/gmail_token.json

# Public contact-search fallback (Google Custom Search)
SEARCH_PROVIDER=google_cse
SEARCH_API_KEY=
GOOGLE_CSE_CX=

# Job Portal Credentials (optional, for authenticated scraping)
LINKEDIN_EMAIL=
LINKEDIN_PASSWORD=
NAUKRI_EMAIL=
NAUKRI_PASSWORD=
```

### Step 6: Initialize Database
```bash
python scripts/init_db.py
```

This creates `data/jobs.db` with tables: `jobs`, `runs`, `events`, `search_log`, `interview_sessions`, `story_bank`, `study_packs`, `flashcards`, `topic_scores`, `company_briefs`, `salary_benchmarks`, `curriculum_roadmap`.

### Step 7: Upload Your Resume
Place your resume at `data/resume/base_resume.docx`. The agent will use this as the template for tailoring.

### Step 8: Run Locally
```bash
# Backend
uvicorn app.main:app --reload --port 8000

# Frontend (separate terminal)
cd frontend
npm run dev
```

Access dashboard at `http://localhost:3000`.

---

## ⚙️ Configuration

### User Profile (`config/user_profile.yaml`)
```yaml
candidate:
  name: "Shashank Abhishek"
  email: "your.email@example.com"
  phone: "+91-XXXXXXXXXX"
  seniority: "Technical Manager / Delivery Manager"
  years_experience: 12
  current_role: "Leading 2 active GenAI projects"

core_expertise:
  - Generative AI Solutions
  - AI Solution Architecture
  - Prompt Engineering
  - Microsoft Azure (Azure OpenAI)
  - Google Cloud Platform
  - Databricks
  - SAS
  - SQL
  - Power BI
  - Alteryx
  - MLOps
  - Data Engineering

target_roles:
  - GenAI Solution Architect
  - AI Delivery Manager
  - AI Program Manager
  - AI Transformation Lead
  - Data & AI Manager
  - Data Analytics Manager
  - Cloud AI Architect
  - Azure AI Architect
  - GCP AI Architect
  - Databricks Consultant
  - Head of AI
  - Principal Consultant
  - Freelance AI/Data Consultant

locations:
  priority: "India"
  cities:
    - Bangalore
    - Hyderabad
    - Pune
    - Noida
    - Gurgaon
    - Mumbai
    - Chennai
  international_rule: "remote_only"

employment_types:
  - Full Time
  - Hybrid
  - Remote
  - Freelance

daily_limits:
  max_applications: 20
  max_freelance_bids: 10

email_templates:
  signature: |
    Regards,
    Shashank Abhishek
    Technical Manager | GenAI Solution Architect
    LinkedIn: linkedin.com/in/shashank-abhishek
```

### Settings UI
All the above can also be edited via **Dashboard → Settings**. Changes are validated and saved to `user_config.json`, which the agent reads on every run.

---

## ☁️ GCP Setup

### Step 1: Prepare GCP access
Install the Google Cloud CLI and Git for Windows, sign in, select a project, and
confirm that billing is enabled. The deploying identity needs permission to
enable APIs, create resources and service accounts, and update IAM policies
(Project Owner is the simplest bootstrap role; use least-privilege roles for
production):

```powershell
gcloud auth login
gcloud config set project YOUR_PROJECT_ID
gcloud auth list
```

Set `GCP_PROJECT_ID` in the root or `backend/.env`, or use the active project
from `gcloud config`. The deploy script reads `.env` values without executing
the file; `backend/.env` takes precedence over the root `.env`, and process
environment variables take precedence over both. Keep these files private.
Replace the sample `API_KEY=change-me` with a unique random key before running
the script; deployment refuses the sample placeholder.

### Step 2: Check and deploy
Run these commands from the repository root in PowerShell. Deployment is a Bash
script, not an npm script; `package.json` is under `frontend/`.

```powershell
& "C:\Program Files\Git\bin\bash.exe" .\deploy.sh --check
& "C:\Program Files\Git\bin\bash.exe" .\deploy.sh
```

You can pass a project ID directly with
`& "C:\Program Files\Git\bin\bash.exe" .\deploy.sh YOUR_PROJECT_ID`. `--check`
validates the local setup, active gcloud account, and project access without
changing GCP resources.

The script enables required APIs, creates Artifact Registry and service
accounts when needed, grants the Cloud Build service account permission to
publish images, publishes backend secrets to Secret Manager, builds the backend
image, deploys a one-shot Cloud Run Job, registers Cloud Deploy resources, and
creates the daily Cloud Scheduler job paused. Secrets are read from `.env` or
process environment and are never printed. New schedulers stay paused until
explicitly approved in the Dashboard; redeploying preserves the existing
scheduler's pause/enabled state.

Set `MAIL_PROVIDER=gmail` and provide an authorized `GMAIL_TOKEN_FILE` if the
Cloud Run Job should send through Gmail. Outlook COM is not available in Cloud
Run. LLM and database credentials are also read from `.env` and stored as
Secret Manager secrets when configured.

The Cloud Run Job defaults to local SQLite, whose storage is ephemeral between
Cloud Run executions. Configure a durable database before relying on scheduled
runs for persistent job/application history.

### Full application deployment with Python

The root `deploy_gcp.py` script deploys the frontend and backend as public Cloud
Run services, builds and pushes both images to Artifact Registry, deploys the
scheduled Cloud Run Job, configures Cloud Scheduler, and registers the Cloud
Deploy pipeline. Run it from the repository root:

```powershell
python .\deploy_gcp.py --check
python .\deploy_gcp.py
```

Set a unique `API_KEY` in `.env` before the preflight. If you choose
`--generate-api-key`, the script writes a new key to the ignored `.env` file(s)
and continues with deployment; it never prints the key. A SQLite
`DATABASE_URL` blocks deployment unless `--allow-ephemeral-sqlite` is supplied
for a disposable demo. Cloud Run services are publicly reachable, while API
routes require the API key. A new Scheduler job is created with a non-triggering
schedule, then paused and updated to the configured schedule; it remains paused
until Dashboard approval.

### Step 3: Configure Dashboard Cloud access
The backend serving the Dashboard needs Application Default Credentials with
Cloud Scheduler job-editor permissions. The Bash script grants that role to
the active `gcloud` identity; the Python deployer grants it to the Cloud Run
runtime service account. Set `GCP_PROJECT_ID`, `GCP_PROJECT_NUMBER`,
`GCP_REGION`, `GCP_RUN_JOB_NAME`, and `GCP_SCHEDULER_JOB_NAME` to the deployed
values in the `.env` used by the Dashboard backend. The Scheduler's OAuth
service account also needs `roles/run.invoker` on the Cloud Run Job; the script
binds it during deployment.

The `deploy.sh` script:
1. Enables all required APIs
2. Builds the Docker image via Cloud Build
3. Pushes to Artifact Registry
4. Deploys/updates the Cloud Run Job
5. Registers the Cloud Deploy pipeline
6. Creates or updates Cloud Scheduler and prints the exact creation command

---

## 📧 Email Integration (Gmail API)

### Step 1: Create OAuth Credentials
1. Go to [GCP Console → APIs & Services → Credentials](https://console.cloud.google.com/apis/credentials)
2. Click **Create Credentials → OAuth Client ID**
3. Application type: **Desktop app**
4. Download `credentials.json` to project root

### Step 2: First-Time Authorization
```bash
python scripts/authorize_gmail.py
```

This opens a browser and requests only the Gmail `gmail.compose` scope. The
token is saved to `backend/secrets/gmail_token.json`; it is ignored by Git.
For Cloud Run, set `GMAIL_TOKEN_FILE` to upload the token to Secret Manager
during deployment. Inbox/reply synchronization is not available with the
compose-only token.

### Step 4: Email Send Logic
The agent uses `google-api-python-client`:

```python
from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials

creds = Credentials.from_authorized_user_file('token.json')
service = build('gmail', 'v1', credentials=creds)

message = create_message(
    to=recruiter_email,
    subject=f"Application for {role} - Shashank Abhishek",
    body=html_body,
    attachments=[resume_path, cover_path],
)
service.users().messages().send(userId="me", body=message).execute()
```

### Guardrails
- **Recipient must be extracted from JD or public career page.** No guessing.
- **Daily cap enforced** (default 20).
- **Confirmation gate:** User must approve in dashboard before send.
- **Bounce suppression:** Failed addresses added to suppression list.

---

## 📨 Outlook Integration

Outlook integration uses `win32com.client` and works only on Windows.

### Prerequisites
- Microsoft Outlook desktop app installed and configured with your email
- Outlook must be running when the agent triggers

### One-Click Draft Flow
1. User clicks **"Draft in Outlook"** on a job card
2. Backend calls `open_outlook_draft(job_id)`
3. Function:
   - Validates recipient, resume, cover letter exist
   - Creates `MailItem`
   - Sets `.To`, `.Subject`, `.HTMLBody`
   - Attaches resume + cover letter
   - Calls `.Display()` (pops up Outlook window)
   - **Never calls `.Send()`**
4. User reviews in Outlook and clicks Send manually
5. Dashboard status updates to `Draft_Popup_Opened`

### Error Handling
| Error | Cause | Fix |
|---|---|---|
| `CoInitialize has not been called` | COM threading | Wrap in `pythoncom.CoInitialize()` / `CoUninitialize()` |
| `File not found` | Relative path | Use `Path(path).resolve()` |
| `Server threw an exception` | Outlook closed | Open Outlook and retry |
| `Programmatic access blocked` | Trust Center | Outlook → Trust Center → Programmatic Access → Never warn |

---

## ⏰ Scheduler Automation

### Option A: GCP Cloud Scheduler (Recommended for Cloud)
`bash deploy.sh` registers the daily job in `PAUSED` state. Review the
Dashboard's **Daily Automation Finalization** panel, set the time in the
configured timezone, inspect the latest email draft and its attachments, then
choose **Approve & Activate Scheduler**. The panel also supports pause/resume.
The Cloud Run Job starts `app.cli` once and exits; it does not run an idle
background scheduler.

### Option B: Windows Task Scheduler (Local)
1. Open Task Scheduler → Create Basic Task
2. Trigger: Daily at 7:00 AM
3. Action: Start a program → `python.exe`
4. Arguments: `C:\path\to\app\run_daily.py`
5. Start in: `C:\path\to\app`

### Option C: Cron (Linux/Mac)
```
0 7 * * * cd /path/to/app && /path/to/venv/bin/python run_daily.py >> logs/cron.log 2>&1
```

### User Finalization Gate
Before the first automated run, the dashboard shows:
- Human-readable cron expression ("Every day at 7:00 AM IST")
- Editable time picker
- Sample email preview (recipient, subject, body, attachments)
- **"Approve & Activate Scheduler"** button

Until confirmed, the Cloud Scheduler job stays `PAUSED`. The panel requires a
Gmail compose token and an application email draft to be available for review.

---

## 🖥️ Dashboard & UI

### Design System
| Token | Value |
|---|---|
| Primary | `#6C5CE7` (Purple) |
| Primary hover | `#5A4BCC` |
| Background | `#F3F0FF` |
| Card background | `#FFFFFF` |
| Text main | `#2D3436` |
| Text muted | `#636E72` |
| Accent cyan | `#00CEC9` (remote/info) |
| Accent orange | `#FF7675` (warning) |
| Accent yellow | `#FDCB6E` (draft) |
| Accent green | `#55EFC4` (applied/success) |
| Border radius | `16px` (cards), `50px` (pill buttons) |
| Shadow | `0 8px 16px rgba(108, 92, 231, 0.1)` |

### Pages
| Page | Content |
|---|---|
| **Home** | Daily briefing, top matches, stats widgets |
| **Jobs** | All discovered jobs, filterable by source/status/score |
| **Tracker** | Kanban board (Discovered → Draft → Sent → Interview) |
| **Practice** | Mock interview, flashcards, study packs, story bank |
| **Freelance** | Bid proposals, project briefs |
| **Settings** | Profile, locations, sources, email templates, schedule |

### Empty States
Every section shows **why** it's empty:
- "0 jobs found — search log: LinkedIn (12), Naukri (0 — API blocked), JobsAhead (8)"
- "0 applied — top score 62 < 75 threshold"
- "No drafts ready — agent is searching"

### Status Pills
| Status | Color | Meaning |
|---|---|---|
| `Discovered` | Grey | Found but not scored |
| `Shortlisted` | Purple | Score ≥ 75, ready to apply |
| `Draft_Ready_In_Outlook` | Yellow | Outlook draft created |
| `Draft_Popup_Opened` | Yellow | Outlook window opened for review |
| `Applied` | Green | Email sent |
| `Needs_Manual_Email` | Orange | Email not found |
| `Rejected_Poor_Fit` | Red | Role mismatch |
| `Interview` | Blue | Interview scheduled |
| `Offer` | Gold | Offer received |

---

## 🔍 Job Search Sources

### Full Source List
| Category | Sources |
|---|---|
| **Indian Job Boards** | Naukri, JobsAhead, Monster/Foundit, TimesJobs, Shine, Hirist, Instahyre, CutShort, iimjobs |
| **Global/Remote** | LinkedIn Jobs, Indeed, Glassdoor, Wellfound (AngelList), RemoteOK, WeWorkRemotely |
| **Freelance** | Upwork, Freelancer.com, Toptal, Truelancer |
| **Aggregators** | Google Jobs, Indeed RSS |
| **Company Career Pages** | Top 50 target companies (MAANG, Big 4, Indian IT) |

### Keyword Matrix
The agent loops through profile × keyword × source combinations:

**Profiles:** GenAI Architect, Data Analytics Manager, Delivery Manager, Cloud Architect, Freelance Consultant

**Keywords per profile:**
- GenAI: `"Generative AI"`, `"GenAI Solution Architect"`, `"Azure OpenAI"`, `"LLM"`, `"Prompt Engineer"`, `"RAG"`
- Data Analytics: `"Data Analytics Manager"`, `"BI Manager"`, `"Power BI"`, `"SQL"`, `"Alteryx"`, `"Tableau"`
- Delivery: `"Delivery Manager"`, `"Program Manager"`, `"AI Delivery"`
- Cloud: `"GCP Architect"`, `"Azure AI Architect"`, `"Databricks"`
- Freelance: `"freelance AI consultant"`, `"GenAI project"`

### Geography Rules
- **Primary:** India (Bangalore, Hyderabad, Pune, Noida, Gurgaon, Mumbai, Chennai)
- **Secondary:** Global **remote only** — agent ignores on-site US/UK/EU roles
- **Regex filter:** `location.match(/remote|anywhere|work from home/i)` for international

### Search Audit
Every search writes a row to `search_log`:
```
run_id | source | keyword | results_count | url | ts
```

Dashboard shows source health:
```
LinkedIn Jobs      ✅ 12 results
Naukri             ⚠️  0 results — likely blocked/rate-limited
JobsAhead          ✅  8 results
Monster/Foundit    ❌ 0 — selector changed, parser broken
```

---

## 📝 Resume Tailoring & Cover Letter

### Resume Tailoring (JD-Scoped Only)

**Rule:** Never fabricate. Only reorganize, re-highlight, and rephrase existing experience.

**Process:**
1. Read `base_resume.docx` → structured JSON
2. Read JD → `required_skills`, `preferred_skills`
3. For each JD skill:
   - **Exact evidence** → keep, re-emphasize
   - **Transferable evidence** → map explicitly (e.g., "GenAI" → "Agentic AI")
   - **No evidence** → list in `gap_analysis`, do NOT invent
4. Produce structured diff:
```json
{
  "summary_rewrite": {"before": "...", "after": "..."},
  "skills_reordered": ["..."],
  "bullets_reemphasized": [{"original": "...", "rewritten": "...", "jd_keyword": "..."}],
  "gaps": ["..."],
  "fabrication_guard": "PASS — every 'after' traces to resume_json source"
}
```
5. Validate `fabrication_guard = PASS`
6. Render to DOCX: `Resume_{Company}_{Role}_{Date}.docx`
7. Save diff as `Resume_Diff_{Company}_{Role}.json`

### Per-Profile Templates
`profile_templates/` folder contains role archetypes:
- `genai_architect.docx`
- `delivery_manager.docx`
- `analytics_manager.docx`
- `cloud_architect.docx`

Agent picks closest template, then applies JD diff on top.

### Cover Letter Generation

**Structure:**
1. **Header:** Your name, contact
2. **Salutation:** "Dear Hiring Team at {Company}," (or recruiter name if known)
3. **Opening:** Mention specific role + Job ID
4. **Body P1:** "In my 12+ years of experience leading 2 GenAI projects..."
5. **Body P2:** Address JD requirements directly
6. **Body P3:** Company-specific hook (from recon brief)
7. **Closing:** "I have attached my resume and look forward to discussing..."
8. **Signature**

**Tone:** Professional, executive, confident. Max 1 page.

**Output:** `CoverLetter_{Company}_{Role}.docx`

### ATS Simulator
Score (0–100):
- Keyword coverage: 50% (exact + synonym match, weighted by JD frequency)
- Format: 20% (no tables/columns/graphics, standard headings)
- Section presence: 15% (Summary, Skills, Experience, Education)
- Quantification: 15% (bullets with numbers/%)

**Synonym map:** `GenAI ↔ Generative AI ↔ LLM ↔ GPT`, `Azure OpenAI ↔ AOAI`, etc.

---

## 📧 Recruiter Email Discovery

### Multi-Step Pipeline

| Step | Method | Output |
|---|---|---|
| 1 | **JD direct scan** — extract a published address from the JD | `email_source = "JD"` |
| 2 | **Company site** — inspect the homepage, `/careers`, and `/contact` | `email_source = "career_page"` |
| 3 | **Google Custom Search** — optional X-Ray queries when `SEARCH_PROVIDER=google_cse`, API key, and `GOOGLE_CSE_CX` are configured | `email_source = "web_search"` |
| 4 | **WHOIS** — bounded public registry lookup in non-test runs | `email_source = "whois"`; confidence is always `LOW` |

### Source Traceability (Mandatory)

Job API records expose the original posting URL/date and the contact source
captured per application (so a reused contact address cannot overwrite a
different job's provenance):

| Field | Example |
|---|---|
| `job_title` | Data Analytics Manager |
| `job_portal` | Naukri |
| `source_job_url` | `https://www.naukri.com/job-listings-...` |
| `source_job_date` | 2026-12-12 |
| `recruiter_email` | `hr@company.com` |
| `email_source` | `career_page` |
| `source_email_url` | `https://company.com/careers` |
| `email_confidence` | `HIGH` |

### Rules
- **No guessing.** No inferred `firstname.lastname@company.com` addresses are used.
- **Exact source required.** Search results without a source URL are not accepted.
- **WHOIS contacts are low confidence** and cannot pass the high-confidence AUTO_SEND gate.
- **If no email found:** status = `Needs_Manual_Email`, store `application_url` for manual apply.
- **Dashboard displays** source link next to each email for user verification.

### Outlook Draft Creation

When user clicks **"Draft in Outlook"**:
1. Backend validates recipient + attachments exist
2. `win32com.client` creates `MailItem`
3. Sets `.To`, `.Subject`, `.HTMLBody`
4. Attaches resume + cover letter
5. Calls `.Display()` — **pops up Outlook window**
6. **Never calls `.Send()`**
7. DB status → `Draft_Popup_Opened`

User reviews and clicks Send manually in Outlook.

### Gmail API Send

For cloud/headless execution:
```python
service.users().messages().send(userId="me", body=message).execute()
```

Guardrails:
- Recipient must be extracted from JD/public page
- Daily cap enforced
- User confirms in dashboard before send
- Bounce suppression list

---

## 💼 Freelance Bidding

### Supported Platforms
- Upwork
- Freelancer.com
- Toptal
- Truelancer

### Process
1. **Parse project brief** → `parse_freelance_project(jd_text)`
2. **Extract:** budget, timeline, required skills, client history
3. **Generate bid proposal:**
   - Opening: understanding of problem
   - Approach: how you'd solve it (GenAI/Data expertise)
   - Timeline: phased delivery
   - Cost estimate: based on market rates
   - Portfolio references: from your resume
4. **Save to `Freelance_Bids` table**
5. **Dashboard → Freelance tab** shows all bids

### Auto-Submit (Optional)
If platform APIs/credentials are provided, the agent can auto-submit. Otherwise, drafts are created for manual submission.

---

## 🎤 Interview Preparation

### Mock Interview Chat
- **Stateful session** per job
- **Round structure:**
  - Round 1: 3 technical (JD required skills)
  - Round 2: 2 architecture/system-design
  - Round 3: 3 behavioral (STAR)
  - Round 4: 2 gap-drill (skills absent from resume)
- **Adaptive follow-ups:**
  - Answer lacks metrics → "What was the measurable impact?"
  - Answer vague → "Walk me through the architecture decisions"
  - Strong answer → increase difficulty
- **Scoring per answer (0–10):** clarity, structure, technical depth, evidence, relevance
- **Debrief:** top 3 strengths, top 3 gaps, 2 practice questions to redo

### STAR Story Bank
- **Extract** every resume bullet with a metric → STAR skeleton
- **User fills gaps** in UI
- **Embed** each approved story (text-embedding-3)
- **Match:** new JD question → retrieve top-3 stories by cosine similarity
- **Story strength score:** metric present, scope clear, ownership explicit, ≤90s spoken

### Per-JD Study Packs
For each gap skill, generate:
- **Primer** (300 words): what it is, why it matters
- **3 patterns** in your context (GenAI, Azure/GCP, Databricks)
- **5 Q&A** (interview-style, with model answers)
- **Mini-exercise** (1-hour hands-on task)
- **3 cited resources** (URLs validated 200 OK)

### Flashcards + SM-2
- Auto-generate cards from JDs + study packs
- SM-2 spaced repetition algorithm
- Daily review queue (15 cards max, ~10 min)
- Card quality: ≤60 words per side, every card cites source

### Weakness Heatmap
- Tag every answer by topic
- Compute per-topic average score over 30 days
- Heatmap in dashboard (green/yellow/red)
- Topics < 7.0 → auto-generate 5 new questions + 2 flashcards

### 12-Week Curriculum
- Aggregate gaps across last 90 days of jobs
- Rank by frequency × market demand
- Dependency sort (learn RAG after LLM basics)
- Build 12-week roadmap: 1 theme + 1 study pack + 1 mini-project + 3 practice questions per week
- Weekly checkpoint quiz
- Certification mapping per theme

### Company Interview Playbook
- Aggregate public interview experiences (Glassdoor, LeetCode Discuss)
- **Playbook structure:**
  - Interview rounds (count, order)
  - Question archetypes
  - Difficulty signal
  - Known focus areas
  - Behavioral style
- Every claim source-cited with URL + date
- Unverified claims flagged `⚠ unverified`

---

## 🚀 Deployment Script

### `deploy.sh` — One-File GCP Deployment

```powershell
# From the repository root; the script reads API_KEY from .env.
& "C:\Program Files\Git\bin\bash.exe" .\deploy.sh --check
& "C:\Program Files\Git\bin\bash.exe" .\deploy.sh
```

Do not run `npm run gcp:deploy` from the repository root; there is no root
`package.json`. Frontend commands belong in `frontend/`, while `deploy.sh` is
run from the root using Git Bash. The script also works when called from another
directory because it resolves paths relative to itself.

Use `bash deploy.sh --help` for configuration options. Set `GCP_PROJECT_ID`,
`GCP_PROJECT_NUMBER`, `GCP_REGION`, `GCP_RUN_JOB_NAME`, and
`GCP_SCHEDULER_JOB_NAME` in `.env` to keep the local Dashboard backend aligned
with the deployed resources. The Dashboard backend needs ADC credentials and
Cloud Scheduler job-editor permissions. Configure a durable database before
using Cloud Run Jobs for persistent application history; Cloud Run's local
filesystem is ephemeral.

---

## 🔧 Troubleshooting

### Dashboard Shows Nothing
| Cause | Fix |
|---|---|
| DB not written | Check `data/jobs.db` exists; run `python scripts/init_db.py` |
| Dashboard reads Excel, not DB | Switch dashboard to SQLite (see architecture) |
| Tool failures swallowed | Add try/catch logging; check `logs/run_*.log` |

### Outlook "Internal Server Error"
| Cause | Fix |
|---|---|
| `CoInitialize` missing | Add `pythoncom.CoInitialize()` / `CoUninitialize()` |
| Relative paths | Use `Path(path).resolve()` |
| Outlook closed | Open Outlook and retry |
| Programmatic access blocked | Outlook → Trust Center → Programmatic Access → Never warn |

### Email Not Found
| Cause | Fix |
|---|---|
| No email in JD | Check `email_source`; status = `Needs_Manual_Email` |
| Career page blocked | Use public web search fallback |
| Email unverified | Don't guess; add to manual review queue |

### Scheduler Not Running
| Cause | Fix |
|---|---|
| Cloud Run Job not deployed | Run `./deploy.sh` |
| Scheduler paused | `gcloud scheduler jobs resume JOB_NAME --location=REGION` |
| Service account missing `run.invoker` | Grant role (see GCP Setup) |
| Timezone mismatch | Check `--timezone` flag |

### Search Returns 0 Results
| Cause | Fix |
|---|---|
| Source blocked | Check `search_log` for per-source counts |
| Selectors changed | Update scraper selectors |
| No matching keywords | Widen keyword matrix in Settings |
| Location filter too strict | Check `international_rule: remote_only` |

---

## 📁 Project Structure

```
ai-job-agent/
├── app/
│   ├── main.py                  # FastAPI entry point
│   ├── config.py                # Settings loader
│   ├── database.py              # SQLite connection
│   ├── models.py                # SQLAlchemy models
│   ├── agents/
│   │   ├── orchestrator.py      # LangGraph orchestrator
│   │   ├── scout.py             # Job search agent
│   │   ├── jd_analyst.py        # JD parser + scorer
│   │   ├── tailor.py            # Resume tailor
│   │   ├── outreach.py          # Cover letter + email
│   │   ├── interviewer.py       # Mock interview
│   │   └── critic.py            # Quality gate
│   ├── tools/
│   │   ├── web_search.py        # Multi-source search
│   │   ├── email_extractor.py   # Recruiter email discovery
│   │   ├── outlook.py           # win32com integration
│   │   ├── gmail.py             # Gmail API
│   │   ├── excel_sync.py        # Excel export
│   │   └── html_cleaner.py      # BeautifulSoup sanitization
│   ├── routes/
│   │   ├── jobs.py              # Job CRUD
│   │   ├── applications.py      # Application flow
│   │   ├── interviews.py        # Mock interview sessions
│   │   ├── settings.py          # User config
│   │   └── health.py            # Health checks
│   └── utils/
│       ├── logger.py
│       └── validators.py
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── hooks/
│   │   └── styles/
│   ├── package.json
│   └── tailwind.config.js
├── data/
│   ├── jobs.db                  # SQLite
│   ├── Job_Master_Tracker.xlsx  # Excel tracker
│   ├── resume/
│   │   └── base_resume.docx
│   └── applications/            # Per-job artifact folders
├── config/
│   ├── user_profile.yaml
│   └── profile_templates/
├── scripts/
│   ├── init_db.py
│   ├── gmail_auth.py
│   ├── test_gmail_send.py
│   ├── run_daily.py
│   └── sync_excel.py
├── deploy.sh                    # One-file GCP deploy
├── Dockerfile
├── requirements.txt
├── .env.example
├── clouddeploy.yaml
└── README.md
```

---

## 📄 License

This project is licensed under the MIT License. See `LICENSE` for details.

---

## 🙏 Acknowledgments

- Built with [LangGraph](https://github.com/langchain-ai/langgraph), [FastAPI](https://fastapi.tiangolo.com/), and [React](https://react.dev/)
- Powered by [Gemini 2.5 Pro](https://deepmind.google/technologies/gemini/) (primary LLM)
- Design inspired by the [Jobspot UI Kit](https://www.figma.com/community/) purple theme

---

**Built for Shashank Abhishek — GenAI Solution Architect & Delivery Manager**

# JobPilot

Autonomous Indian-market job search and application assistant powered by Google Gemini, FastAPI, SQLite, and React.

## Overview

JobPilot assists a single candidate with:
- Syncing recruiter replies and creating 7-day follow-up drafts (never auto-sent)
- Discovering fresh Indian-market roles from public sources and job-alert emails
- Scoring job descriptions (`0–100`) against a resume-backed **Facts Ledger** (zero fabricated claims)
- Generating ATS-safe tailored DOCX/PDF resumes, cover letters, and one-page Profile Cover Sheets
- Creating email drafts (`DRAFT_ONLY` by default) or gated sends (`AUTO_SEND` only when all 8 gates `G1–G8` pass)
- Tracking every change in SQLite (`change_log`) and regenerating the 6-sheet `Tracker.xlsx`

## Tech Stack

- **Frontend:** React 18, Vite, TypeScript, React Router, TanStack Query, Tailwind CSS, TanStack Table, Recharts
- **Backend:** Python 3.11+, FastAPI, Uvicorn, Pydantic v2, SQLAlchemy 2.x, Alembic
- **Database:** SQLite (`WAL` mode, `foreign_keys=ON`, `busy_timeout=5000`)
- **AI:** Google Gemini (`google-genai` SDK) with deterministic offline fallback
- **Documents & Export:** `python-docx`, ReportLab, `openpyxl`
- **Containers & CI:** Docker, Docker Compose, GitHub Actions

## Quick Start

1. Copy `.env.example` to `.env` and fill in your local configuration (`API_KEY` is required):
   ```bash
   cp .env.example .env
   ```
2. Keep `SEND_MODE=DRAFT_ONLY` until you have verified your Facts Ledger, templates, and mailbox setup.
3. Launch with Docker Compose:
   ```bash
   docker compose up --build
   ```
   Or follow [docs/RUNBOOK.md](docs/RUNBOOK.md) to run backend and frontend locally.

## Repository Structure

```text
jobpilot/
  README.md
  CHANGELOG.md
  Makefile
  docker-compose.yml
  .env.example
  .gitignore
  .gitattributes
  .editorconfig
  .pre-commit-config.yaml
  .github/workflows/ci.yml
  docs/
    ARCHITECTURE.md  DECISIONS.md  RUNBOOK.md  PROMPTS.md
  backend/
    Dockerfile  pyproject.toml  alembic.ini  alembic/
    app/
      main.py  config.py  db.py
      models/  repositories/  schemas/  api/  services/  utils/
      agent/   # orchestrator, phases 0-10, prompts, tools, guards
    tests/
  frontend/
    Dockerfile  nginx.conf  package.json  vite.config.ts
    src/       # 9 pages, reusable components, typed API client, Vitest tests
    e2e/       # Playwright smoke spec
  scripts/
    run_agent.py  export_excel.py  backup_db.sh  seed_demo.py
```

## Safety Rules

- **Facts Ledger only:** No fabricated skills, titles, metrics, or dates.
- **Draft-first default:** `SEND_MODE=DRAFT_ONLY` prevents automatic sending until explicitly enabled and all 8 gates (`G1–G8`) pass; recruiter replies are never auto-sent.
- **No secrets in git:** `.env`, `secrets/`, `data/`, and `Tracker*.xlsx` are git-ignored and guarded by pre-commit secret scanning.
