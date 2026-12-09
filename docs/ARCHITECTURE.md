# JobPilot Architecture

> Living document — updated as each build step in Section 10.13 is implemented.

## Target Stack

- **Frontend:** React 18 + Vite + TypeScript + Tailwind CSS + TanStack Query/Table + Recharts
- **Backend:** Python 3.11+ + FastAPI + Uvicorn + Pydantic v2 + SQLAlchemy 2.x + Alembic
- **Database:** SQLite (`WAL` mode, `foreign_keys=ON`, `busy_timeout=5000`)
- **AI:** Google Gemini (`google-genai` SDK)
- **Documents & Export:** `python-docx`, PDF generator, `openpyxl`
- **Containers:** Docker + Docker Compose (single writer container for SQLite)

## Implemented Components

### Step 1 — Repository Root
- `.gitignore`, `.gitattributes`, `.editorconfig`, `.env.example`, `.pre-commit-config.yaml`, `Makefile`, `README.md`, `CHANGELOG.md`, `docs/`

### Step 2 — Backend Skeleton, Config, DB, Alembic & Health
- `backend/pyproject.toml` — pinned runtime/dev dependencies and `pytest`/`ruff`/`mypy` config
- `backend/app/config.py` — `pydantic-settings` `Settings` with fail-fast `API_KEY`/`DATABASE_URL` validation and `masked_summary()`
- `backend/app/db.py` — SQLAlchemy 2.x engine with SQLite `WAL`, `foreign_keys=ON`, `busy_timeout=5000`, `TimestampMixin`, and `check_db_health()`
- `backend/app/utils/` — `time_ist.py` (UTC storage, IST display), `hashing.py` (SHA-256 + `job_dedupe_key`), `paths.py` (filename sanitizer, `_v2` versioning, path-traversal guard), `logging.py` (JSON logger with `run_id`/`job_id` context + rotating file log)
- `backend/app/api/deps.py` & `backend/app/api/health.py` — `X-API-Key` auth guard (`verify_api_key`) and unauthenticated `GET /api/v1/health`
- `backend/app/main.py` — `create_app()` FastAPI factory, restricted CORS, uniform `{code, message, details}` error handlers
- `backend/alembic/` — Alembic environment (`render_as_batch=True`) and `0001_baseline` migration
