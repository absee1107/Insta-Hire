# JobPilot Architecture

## Stack

- **Frontend:** React 18, Vite, TypeScript, React Router, TanStack Query, Tailwind CSS, TanStack Table, Recharts
- **Backend:** Python 3.11+, FastAPI, Uvicorn, Pydantic v2, SQLAlchemy 2.x, Alembic
- **Database:** SQLite (`WAL` mode, `foreign_keys=ON`, `busy_timeout=5000`) — single writer container
- **AI:** Google Gemini (`google-genai` SDK) with deterministic ledger-backed offline fallback
- **Documents & Export:** `python-docx`, ReportLab (ATS-safe single-column PDFs), `openpyxl` (6-sheet `Tracker.xlsx`)
- **Mail:** `EmailProvider` abstraction (`GmailEmailProvider`, `ImapSmtpEmailProvider`, `LocalDraftEmailProvider`)

## Pipeline Architecture (Phases 0–10)

`backend/app/agent/orchestrator.py` coordinates 11 phase modules under `backend/app/agent/phases/`:
0. `preflight.py` — DB run lock (`run_locks`), folder setup, active `FactsLedger` load, mailbox check
1. `sync_replies.py` — inbound reply/bounce classification, `06_Replies/` archive, `REPLY_DRAFT` (never auto-sent), 7-day `FOLLOW_UP` drafts
2. `search.py` — India query matrix across `SearchProvider`, 24h -> 3-day fallback, filtering & DB dedupe
3. `score.py` — `WebFetcher` (`robots.txt`-compliant) + 0–100 rubric (`40` skills, `25` seniority, `15` domain, `10` location, `10` quality, penalties)
4. `contacts.py` — `(a)` JD email -> `(b)` official site -> `(c)` 2-example pattern -> `(d)` generic mailbox -> portal fallback
5–8. `tailor.py`, `cover.py`, `email.py`, `artifacts.py` — tailored DOCX/PDF resume (`validate_claims_against_ledger` enforced), cover letter, 1-page Profile Cover Sheet, `.eml`/`.txt`, `05_Notes.md`, and gated `AUTO_SEND` (`G1`–`G8`)
9. `tracker.py` — `SkillGap` aggregation + SQLite-derived `Tracker.xlsx` export
10. `report.py` — 8-section morning report saved to `Run_Logs/{YYYY-MM-DD}_run_log.md` and `runs.report_md`, releasing the DB lock

## Audit & Integrity Guarantees

- Every update to `applications`, `emails`, `contacts`, or `jobs` triggers the SQLAlchemy `before_flush` hook (`app/repositories/audit.py`) writing immutable `change_log` rows.
- Hard deletes on core entities raise `ValueError`.
- Every file download passes `resolve_under_base(DATA_DIR, ...)` to prevent path traversal.
