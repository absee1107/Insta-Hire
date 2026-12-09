# JobPilot Architecture

> Living document — updated as each build step in Section 10.13 is implemented.

## Target Stack

- **Frontend:** React 18 + Vite + TypeScript + Tailwind CSS + TanStack Query/Table + Recharts
- **Backend:** Python 3.11+ + FastAPI + Uvicorn + Pydantic v2 + SQLAlchemy 2.x + Alembic
- **Database:** SQLite (`WAL` mode, `foreign_keys=ON`, `busy_timeout=5000`)
- **AI:** Google Gemini (`google-genai` SDK)
- **Documents & Export:** `python-docx`, PDF generator, `openpyxl`
- **Containers:** Docker + Docker Compose (single writer container for SQLite)

## Current Status

- **Step 1 (Complete):** Repository root configuration, `.gitignore`, `.env.example`, `Makefile`, `.pre-commit-config.yaml`, `README.md`, and `docs/` initialized.
