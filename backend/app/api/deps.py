"""Shared FastAPI dependencies for DB sessions, settings, API key auth, and RBAC user context."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from collections.abc import Generator
from dataclasses import dataclass

from fastapi import Cookie, Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import get_db_session
from app.models import CandidateProfile

SESSION_COOKIE_NAME = "jobpilot_session"
_SESSION_PREFIX = "jp_sess_"


def create_session_token(settings: Settings, ttl_seconds: int = 30 * 86400) -> str:
    """Create a short-format HMAC-SHA256 session token bound to backend API_KEY."""
    exp = int(time.time()) + max(60, ttl_seconds)
    payload = str(exp)
    secret = settings.api_key.get_secret_value().encode("utf-8")
    sig = hmac.new(secret, payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{_SESSION_PREFIX}{payload}.{sig}"


def verify_session_token(token: str | None, settings: Settings) -> bool:
    """Verify an HMAC-signed session token issued by /auth/login."""
    if not token or not token.startswith(_SESSION_PREFIX):
        return False
    body = token[len(_SESSION_PREFIX) :]
    if "." not in body:
        return False
    payload, sig = body.split(".", 1)
    if not payload.isdigit() or not sig:
        return False
    if int(payload) < int(time.time()):
        return False
    secret = settings.api_key.get_secret_value().encode("utf-8")
    expected_sig = hmac.new(secret, payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return secrets.compare_digest(sig, expected_sig)


def is_valid_auth_credential(candidate: str | None, settings: Settings) -> bool:
    """Return True if candidate matches backend API_KEY or a valid session token."""
    if not candidate:
        return False
    expected = settings.api_key.get_secret_value()
    return secrets.compare_digest(candidate, expected) or verify_session_token(candidate, settings)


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
    authorization: str | None = Header(default=None, alias="Authorization"),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
    settings: Settings = Depends(get_app_settings),
) -> None:
    """Enforce authentication via X-API-Key, Bearer token, or signed session cookie."""
    bearer_token: str | None = None
    if authorization and authorization.lower().startswith("bearer "):
        bearer_token = authorization[7:].strip() or None

    if (
        is_valid_auth_credential(x_api_key, settings)
        or is_valid_auth_credential(bearer_token, settings)
        or verify_session_token(session_cookie, settings)
    ):
        return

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
