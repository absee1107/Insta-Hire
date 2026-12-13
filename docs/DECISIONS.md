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

## ADR-004: FastAPI `create_app` Factory with Lazy `app` Attribute & SecretStr Config
- **Date:** 2026-12-09
- **Status:** Accepted
- **Decision:** Use `SecretStr` for sensitive settings (`api_key`, `gemini_api_key`, `search_api_key`, `smtp_pass`) in `backend/app/config.py`, and expose `app.main:app` via `__getattr__` backed by `create_app()`.
- **Reason:** Prevents accidental secret logging in `str(settings)` or tracebacks while keeping `uvicorn app.main:app` working and allowing `pytest` fixtures to pass isolated `Settings` instances without triggering global `API_KEY` validation at import time.

## ADR-005: ReportLab for ATS-Safe PDF Generation
- **Date:** 2026-12-09
- **Status:** Accepted
- **Decision:** Selected ReportLab (`reportlab==4.2.5`) over WeasyPrint for rendering tailored resume, cover letter, and Profile Cover Sheet PDFs.
- **Reason:** Zero OS/Pango/Cairo system library dependencies (aligns with Section 10.9), producing clean single-column ATS-readable PDFs inside slim Docker images and Windows environments alike.

## ADR-006: Browser `sessionStorage` for Single-User `X-API-Key`
- **Date:** 2026-12-09
- **Status:** Accepted
- **Decision:** Frontend reads `X-API-Key` from `sessionStorage` entered via the UI modal rather than baking `VITE_API_KEY` into the frontend bundle.
- **Reason:** Guarantees no backend secrets are ever embedded into static client JS assets while allowing authenticated file downloads (`Tracker.xlsx`, `/api/v1/files/{id}`) via `fetch` blob URLs.

## ADR-007: OpenRouter Support & Node-side Vite Dev Proxy Auth
- **Date:** 2026-12-10
- **Status:** Accepted
- **Decision:** Keep Google Gemini (`google-genai`) as the default SDK and add `OpenRouterClient` (`backend/app/services/llm_client.py`) selected via `LLM_PROVIDER` (`auto|gemini|openrouter`), `OPENROUTER_API_KEY`, `OPENROUTER_MODEL`, and `OPENROUTER_BASE_URL` in `.env` / `backend/.env`. Additionally, in `vite dev` (`frontend/vite.config.ts`), the Node.js proxy attaches `X-API-Key` from `backend/.env` when the browser request has no explicit `x-api-key` header.
- **Reason:** Allows using any OpenRouter-hosted model strictly via `.env` without modifying code, and eliminates local dev 401 prompts in `vite dev` without ever embedding `API_KEY` into client-side JS bundles.
