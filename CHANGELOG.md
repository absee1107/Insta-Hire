# Changelog

All notable changes to JobPilot are documented in this file.

## [Unreleased]

### Added
- Step 2: Scaffolded `backend/` skeleton with `pyproject.toml`, `pydantic-settings` config (`app/config.py`), SQLAlchemy 2.x SQLite engine with WAL/FK/busy_timeout pragmas (`app/db.py`), utility modules (`time_ist`, `hashing`, `paths`, `logging`), Alembic baseline (`0001_baseline`), FastAPI app factory with `{code, message, details}` error handlers, `X-API-Key` dependency, `GET /api/v1/health`, and `pytest` unit/integration tests.
- Step 1: Initialized Git repository on `main`, `.gitignore`, `.gitattributes`, `.editorconfig`, `.env.example`, `.pre-commit-config.yaml`, `Makefile`, `README.md`, and initial `docs/` files.
