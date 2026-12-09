# JobPilot Runbook

> Living operational guide — expanded as backend, scheduler, Gmail auth, and Docker services are implemented.

## Safety Defaults

- Default `SEND_MODE` is `DRAFT_ONLY`.
- Never commit `.env`, `secrets/`, `data/`, or `Tracker*.xlsx`.
- Always verify `git status` before committing so personal artifacts remain untracked.

## Environment Setup

1. Copy `.env.example` to `.env`.
2. Set `API_KEY` to a strong local token (the backend fails fast if `API_KEY` is missing or blank).
3. Populate `GEMINI_API_KEY`, `GEMINI_MODEL`, and mail settings when ready for live runs.

## Backend Local Development (Python 3.11+)

```bash
cd backend
python -m venv .venv
# Activate .venv, then:
pip install -e ".[dev]"
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

Verify health endpoint:
```bash
curl http://localhost:8000/api/v1/health
```

Run backend tests & quality checks:
```bash
cd backend
pytest
ruff check .
mypy app
```
