# JobPilot Runbook

## 1. Initial Setup

```bash
1. Copy `.env.example` to `.env` (and optionally `backend/.env` and `frontend/.env`).
2. Set `API_KEY` to a strong local token (the backend fails fast if `API_KEY` is missing or blank).
3. Configure your LLM strictly in `.env` / `backend/.env`:
   - **Gemini:** set `GEMINI_API_KEY` and `GEMINI_MODEL` (with `LLM_PROVIDER=gemini` or `auto`).
   - **OpenRouter:** set `LLM_PROVIDER=openrouter` (or `auto`), `OPENROUTER_API_KEY`, and `OPENROUTER_MODEL` (e.g., `google/gemini-2.5-flash`, `openai/gpt-4o-mini`).
4. Keep `SEND_MODE=DRAFT_ONLY` until you verify your Facts Ledger and drafts.
```

## 2. Running with Docker Compose

```bash
docker compose up --build
```
- Frontend UI: `http://localhost:5173`
- Backend API & OpenAPI Docs: `http://localhost:8000/docs`
- Health Check: `http://localhost:8000/api/v1/health`
- Optional daily scheduler container: `docker compose --profile scheduler up -d`

> **Important:** SQLite supports a single writer process; keep `backend` scaled to `1`.

## 3. Running Locally (Without Docker)

### Backend (Python 3.11+)
```bash
cd backend
python -m venv .venv
# Activate .venv, then:
pip install -e ".[dev]"
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

Seed demo data and execute a dry run (`DRAFT_ONLY`):
```bash
python scripts/seed_demo.py
python scripts/export_excel.py
```

### Frontend (Node 20+)
```bash
cd frontend
npm install
npm run dev
```

Enter your `API_KEY` from `.env` via the **Set API Key** button in the sidebar (stored only in `sessionStorage`).

## 4. Rotating Keys & Re-authenticating Gmail

1. **Rotate `API_KEY`:** Update `API_KEY` in `.env`, restart `backend`, and re-enter the new key in the UI sidebar.
2. **Re-authenticate Gmail:** Replace `./secrets/gmail_token.json` with a fresh OAuth2 token containing `gmail.compose` and `gmail.readonly` scopes (add `gmail.send` only if enabling `AUTO_SEND`).
3. **Switching `SEND_MODE`:** Toggle between `DRAFT_ONLY` and `AUTO_SEND` in **Settings** (requires confirmation modal) or update `SEND_MODE` in `.env`.

## 5. Backups & Restore

Create an online SQLite backup with `PRAGMA integrity_check` (retains latest 14 backups):
```bash
bash scripts/backup_db.sh
```

Restore a backup:
1. Stop `backend` and `scheduler` containers.
2. Copy the chosen `data/backups/jobpilot_YYYYMMDD_HHMMSS.db` over `data/jobpilot.db` (remove any stale `-wal`/`-shm` files).
3. Restart `backend` and verify `/api/v1/health`.
