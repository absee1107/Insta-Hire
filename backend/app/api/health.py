"""Health check router."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.agent.tools.mail import initialize_outlook
from app.api.deps import get_app_settings, get_db
from app.config import Settings
from app.db import check_db_health
from app.schemas.health import HealthResponse
from app.utils.time_ist import format_ist, utc_now

router = APIRouter(tags=["health"])


def _is_mail_auth_configured(settings: Settings) -> bool:
    """Check whether credentials exist for the configured mail provider without reading secrets."""
    if settings.mail_provider == "gmail":
        return settings.gmail_token_file.exists() or settings.gmail_credentials_file.exists()
    if settings.mail_provider == "outlook":
        return bool(
            initialize_outlook(launch=False).get("available")
            or (settings.smtp_host and settings.smtp_user and settings.smtp_pass.get_secret_value())
        )
    return bool(settings.smtp_host and settings.smtp_user and settings.smtp_pass.get_secret_value())


@router.get("/health", response_model=HealthResponse, summary="Service health check")
def health_check(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> HealthResponse:
    """Report DB connectivity, SQLite pragmas, mail auth readiness, Gemini key, and last run."""
    db_info = check_db_health(db)
    mail_valid = _is_mail_auth_configured(settings)
    gemini_present = bool(settings.gemini_api_key.get_secret_value().strip())
    openrouter_present = bool(settings.openrouter_api_key.get_secret_value().strip())
    overall_status = "ok" if db_info["db_reachable"] else "degraded"

    return HealthResponse(
        status=overall_status,
        db_reachable=db_info["db_reachable"],
        db_journal_mode=db_info["db_journal_mode"],
        db_foreign_keys=db_info["db_foreign_keys"],
        mail_auth_valid=mail_valid,
        gemini_key_present=gemini_present,
        openrouter_key_present=openrouter_present,
        llm_provider=settings.llm_provider,
        last_run_at=db_info["last_run_at"],
        send_mode=settings.send_mode,
        app_env=settings.app_env,
        timestamp_ist=format_ist(utc_now()),
    )
