"""Authentication endpoints supporting API_KEY, DASHBOARD_PASSCODE, and signed sessions."""

from __future__ import annotations

import re
import secrets

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field

from app.api.deps import (
    SESSION_COOKIE_NAME,
    create_session_token,
    get_app_settings,
    verify_api_key,
)
from app.config import Settings

router = APIRouter(prefix="/auth", tags=["auth"])

_DOTENV_API_KEY_RE = re.compile(r"^\s*(?:export\s+)?API_KEY\s*=\s*(.+?)\s*$", re.IGNORECASE)


class LoginRequest(BaseModel):
    credential: str = Field(..., min_length=1, max_length=16384)


class LoginResponse(BaseModel):
    authenticated: bool
    token: str
    auth_method: str


class VerifyResponse(BaseModel):
    authenticated: bool


def _extract_candidate_credential(raw: str) -> str:
    """Extract API_KEY from pasted single-line or multi-line dotenv text if present."""
    text = raw.strip()
    if not text:
        return ""
    if "\n" in text or "\r" in text or "API_KEY=" in text.upper():
        for line in text.splitlines():
            match = _DOTENV_API_KEY_RE.match(line)
            if match:
                val = match.group(1).split("#", 1)[0].strip().strip("\"'")
                if val:
                    return val
    return text.strip("\"'")


@router.post("/login", response_model=LoginResponse, summary="Authenticate with API_KEY or passcode")
def login(
    payload: LoginRequest,
    response: Response,
    settings: Settings = Depends(get_app_settings),
) -> LoginResponse:
    """Verify API_KEY or DASHBOARD_PASSCODE and issue a signed session token + cookie."""
    candidate = _extract_candidate_credential(payload.credential)
    expected_api_key = settings.api_key.get_secret_value()
    expected_passcode = settings.dashboard_passcode.get_secret_value().strip()

    auth_method = ""
    if candidate and secrets.compare_digest(candidate, expected_api_key):
        auth_method = "api_key"
    elif candidate and expected_passcode and secrets.compare_digest(candidate, expected_passcode):
        auth_method = "passcode"
    else:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "UNAUTHORIZED",
                "message": "Invalid API_KEY or dashboard passcode. Check API_KEY in .env or secrets.txt.",
                "details": None,
            },
        )

    token = create_session_token(settings)
    is_prod = settings.app_env == "production"
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=30 * 86400,
        httponly=True,
        secure=is_prod,
        samesite="none" if is_prod else "lax",
        path="/",
    )
    return LoginResponse(authenticated=True, token=token, auth_method=auth_method)


@router.get(
    "/verify",
    response_model=VerifyResponse,
    dependencies=[Depends(verify_api_key)],
    summary="Verify active credentials",
)
def verify_auth() -> VerifyResponse:
    """Confirm that the current X-API-Key, Bearer token, or session cookie is valid."""
    return VerifyResponse(authenticated=True)


@router.post("/logout", response_model=VerifyResponse, summary="Clear session cookie")
def logout(response: Response) -> VerifyResponse:
    """Clear the HttpOnly session cookie."""
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return VerifyResponse(authenticated=False)
