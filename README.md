# JobPilot

Autonomous Indian-market job search and application assistant powered by Google Gemini, FastAPI, SQLite, and React.

## Overview

JobPilot assists a single candidate with:
- Syncing recruiter replies and follow-up drafts
- Discovering fresh Indian-market roles from public sources and job-alert emails
- Scoring job descriptions against a resume-backed **Facts Ledger** (zero fabricated claims)
- Generating tailored DOCX/PDF resumes, cover letters, and one-page Profile Cover Sheets
- Creating email drafts (`DRAFT_ONLY` by default) or gated sends (`AUTO_SEND` only when all safety gates pass)
- Tracking every change in SQLite and exporting `Tracker.xlsx`

## Tech Stack

- **Frontend:** React 18, Vite, TypeScript, React Router, TanStack Query, Tailwind CSS, TanStack Table, Recharts
- **Backend:** Python 3.11+, FastAPI, Uvicorn, Pydantic v2, SQLAlchemy 2.x, Alembic
- **Database:** SQLite (WAL mode, `foreign_keys=ON`)
- **AI:** Google Gemini (`google-genai` SDK)
- **Documents:** `python-docx`, ReportLab / WeasyPrint, `openpyxl`
- **Containers:** Docker + Docker Compose

## Quick Start

1. Copy `.env.example` to `.env` and fill in your local configuration (never commit `.env`):
   ```bash
   cp .env.example .env
   ```
2. Keep `SEND_MODE=DRAFT_ONLY` until you have verified your Facts Ledger, templates, and mailbox setup.
3. Follow `docs/RUNBOOK.md` (populated as services are scaffolded) or use the `Makefile` targets (`make dev`, `make test`, `make lint`, `make migrate`, `make run-agent`, `make backup`).

## Repository Structure

```text
jobpilot/
  README.md
  CHANGELOG.md
  Makefile
  .env.example
  .gitignore
  .gitattributes
  .editorconfig
  .pre-commit-config.yaml
  docs/
    ARCHITECTURE.md
    DECISIONS.md
    RUNBOOK.md
    PROMPTS.md
  backend/        # (scaffolded in Step 2+)
  frontend/       # (scaffolded in Step 11)
  scripts/        # (operational scripts)
  data/           # runtime volume (git-ignored)
```

## Safety Rules

- **Facts Ledger only:** No fabricated skills, titles, metrics, or dates.
- **Draft-first default:** `SEND_MODE=DRAFT_ONLY` prevents automatic sending until explicitly enabled and all 8 gates pass; recruiter replies are never auto-sent.
- **No secrets in git:** `.env`, `secrets/`, `data/`, and `Tracker*.xlsx` are git-ignored and guarded by pre-commit secret scanning.
