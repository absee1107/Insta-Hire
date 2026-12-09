# Architecture Decisions Log

Record architectural choices, deviations from defaults, and build assumptions here.

## ADR-001: Step-by-Step Build & Configurable Candidate Profile
- **Date:** 2026-12-09
- **Status:** Accepted
- **Decision:** Build the project step-by-step following Section 10.13. Keep `[[FILL]]` placeholders in the Master Prompt template (`backend/app/agent/prompts/system.md` in a later step) and make candidate profile fields configurable via the database (`candidate_profile` / `settings`) and Settings UI.
- **Reason:** Allows the application to remain generic, version-controlled without personal PII, and cleanly editable by the candidate after setup.

## ADR-002: Pre-commit Secret Scanning via `detect-secrets` + `ruff`
- **Date:** 2026-12-09
- **Status:** Accepted
- **Decision:** Configured `.pre-commit-config.yaml` with `pre-commit-hooks`, `Yelp/detect-secrets`, and `astral-sh/ruff-pre-commit` (scoped to `backend/`). Excluded `.env.example` and `package-lock.json` from `detect-secrets`.
- **Reason:** Prevents accidental commits of API keys, OAuth tokens, or private keys while avoiding false positives on example env templates.

## ADR-003: Windows Local Toolchain Note (Python / Make)
- **Date:** 2026-12-09
- **Status:** Noted
- **Context:** Local Windows environment currently has Git 2.56, Node.js v24.23.0, npm 11.21.3, and Docker 29.9.2 on PATH. `make` is not installed natively, and `python` currently resolves only to the Windows Store App Execution Alias (`WindowsApps\python.exe`).
- **Decision:** Keep standard `Makefile` targets per blueprint; for Windows local development and verification, Python 3.11+ (e.g., local `.venv` or Docker) will be needed starting in Step 2.
