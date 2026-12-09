"""Shared FastAPI dependencies for DB sessions, settings, and API key auth."""

from __future__ import annotations

import secrets
from collections.abc import Generator

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import get_db_session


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
