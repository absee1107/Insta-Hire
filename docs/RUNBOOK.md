# JobPilot Runbook

> Living operational guide — expanded as backend, scheduler, Gmail auth, and Docker services are implemented.

## Safety Defaults

- Default `SEND_MODE` is `DRAFT_ONLY`.
- Never commit `.env`, `secrets/`, `data/`, or `Tracker*.xlsx`.
- Always verify `git status` before committing so personal artifacts remain untracked.

## Environment Setup

1. Copy `.env.example` to `.env`.
2. Populate `API_KEY`, `GEMINI_API_KEY`, `GEMINI_MODEL`, and mail settings when running locally or via Docker.
