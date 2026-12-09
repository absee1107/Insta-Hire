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
