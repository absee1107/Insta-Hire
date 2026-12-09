.PHONY: help dev test lint migrate run-agent backup

PYTHON ?= python
BACKEND_DIR := backend
FRONTEND_DIR := frontend

help: ## Show available targets
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-12s %s\n", $$1, $$2}'

dev: ## Start backend and frontend dev servers (or use docker compose up --build)
	@echo "Start backend: cd $(BACKEND_DIR) && uvicorn app.main:app --reload --port 8000"
	@echo "Start frontend: cd $(FRONTEND_DIR) && npm run dev"

test: ## Run backend and frontend test suites
	cd $(BACKEND_DIR) && $(PYTHON) -m pytest
	cd $(FRONTEND_DIR) && npm test -- --run

lint: ## Run backend (ruff, mypy) and frontend (eslint, prettier) checks
	cd $(BACKEND_DIR) && ruff check . && mypy app
	cd $(FRONTEND_DIR) && npm run lint

migrate: ## Apply Alembic database migrations
	cd $(BACKEND_DIR) && alembic upgrade head

run-agent: ## Trigger a daily agent run via CLI script
	$(PYTHON) scripts/run_agent.py

backup: ## Run SQLite online backup with integrity check
	bash scripts/backup_db.sh
