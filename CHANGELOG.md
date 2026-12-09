# Changelog

All notable changes to JobPilot are documented in this file.

## [Unreleased]

### Added
- Steps 11–13: Built full React 18 + TypeScript + Tailwind + TanStack Query/Table + Recharts frontend (9 pages + shared components + Vitest tests + Playwright smoke spec), multi-stage Dockerfiles, `docker-compose.yml`, GitHub Actions CI workflow, and completed architecture/runbook/prompts documentation.
- Steps 7–10: Built prompt templates, `G1`–`G8` send gates, Gemini wrapper with deterministic fallback, DOCX/ReportLab PDF generators, Gmail/IMAP/Local email providers, Phases 0–10 orchestrator, APScheduler cron service, 6-sheet `Tracker.xlsx` export, operational scripts (`run_agent.py`, `export_excel.py`, `backup_db.sh`, `seed_demo.py`), and unit/E2E tests.
- Steps 5–6: Built `SearchProvider` matrix, `robots.txt`-compliant `WebFetcher`, India/seniority/scam filtering & DB dedupe, 0–100 rubric scoring, `(a)`–`(d)` contact confidence discovery, and `/api/v1/jobs` endpoints.
- Steps 3–4: Added all SQLAlchemy 2.x ORM tables (`0002_initial_schema`), immutable `change_log` audit hooks, DB-level run lock, and `/api/v1/resumes` upload + Facts Ledger parser & anti-fabrication validator.
- Step 2: Scaffolded `backend/` skeleton with `pyproject.toml`, `pydantic-settings` config (`app/config.py`), SQLAlchemy 2.x SQLite engine with WAL/FK/busy_timeout pragmas (`app/db.py`), utility modules (`time_ist`, `hashing`, `paths`, `logging`), Alembic baseline (`0001_baseline`), FastAPI app factory with `{code, message, details}` error handlers, `X-API-Key` dependency, `GET /api/v1/health`, and `pytest` unit/integration tests.
- Step 1: Initialized Git repository on `main`, `.gitignore`, `.gitattributes`, `.editorconfig`, `.env.example`, `.pre-commit-config.yaml`, `Makefile`, `README.md`, and initial `docs/` files.
