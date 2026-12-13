"""Shared FastAPI dependencies for DB sessions, settings, API key auth, and RBAC user context."""

from __future__ import annotations

import secrets
from collections.abc import Generator
from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import get_db_session
from app.models import CandidateProfile


@dataclass(frozen=True)
class CurrentUser:
    """Authenticated user identity resolved server-side for RBAC ownership checks (Task 26)."""

    user_id: str
    role: str
    is_admin: bool


def get_app_settings(request: Request) -> Settings:
    """Return Settings attached to FastAPI app state."""
    settings: Settings = request.app.state.settings
    return settings


def get_db(request: Request) -> Generator[Session, None, None]:
    """Yield a SQLAlchemy Session bound to app state's sessionmaker."""
    yield from get_db_session(request.app.state.session_factory)


def verify_api_key(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    settings: Settings = Depends(get_app_settings),
) -> None:
    """Enforce single-user X-API-Key authentication on protected routes."""
    expected = settings.api_key.get_secret_value()
    if not x_api_key or not secrets.compare_digest(x_api_key, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "UNAUTHORIZED",
                "message": "Invalid or missing X-API-Key header.",
                "details": None,
            },
        )


def get_current_user(
    x_user_id: str | None = Header(default=None, alias="X-User-Id"),
    db: Session = Depends(get_db),
    _: None = Depends(verify_api_key),
) -> CurrentUser:
    """Resolve logged-in user ID from session header/profile; NEVER trusts client role claims."""
    requested_uid = (x_user_id or "").strip() or "default-user"
    profile = db.execute(
        select(CandidateProfile).where(CandidateProfile.user_id == requested_uid).limit(1)
    ).scalar_one_or_none()
    role = (profile.role if profile and profile.role else "candidate").strip().lower()
    if role not in {"candidate", "admin"}:
        role = "candidate"
    return CurrentUser(user_id=requested_uid, role=role, is_admin=(role == "admin"))
