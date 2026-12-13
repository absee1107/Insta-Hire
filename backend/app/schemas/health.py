"""Health endpoint response schema."""

from __future__ import annotations

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Operational readiness summary for /api/v1/health."""

    status: str
    db_reachable: bool
    db_journal_mode: str
    db_foreign_keys: bool
    mail_auth_valid: bool
    gemini_key_present: bool
    openrouter_key_present: bool = False
    llm_provider: str = "auto"
    last_run_at: str | None
    send_mode: str
    app_env: str
    timestamp_ist: str
