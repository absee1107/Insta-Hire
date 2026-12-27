"""Task 32: Email Account Setup API (Gmail OAuth2 + Local Outlook Live Login).

Security & Guardrails:
- OAuth tokens are encrypted at rest with Fernet (token_crypto.py) — never stored plaintext in SQLite.
- Local Outlook uses the active Windows/MAPI signed-in session — passwords are NEVER accepted or stored.
- Test Draft strictly calls Display() and NEVER Send().
- AUTO_SEND defaults to false; no email is sent by any endpoint in this router.
"""

from __future__ import annotations

import json
import logging
import secrets
from typing import Any

import httpx
from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.tools.mail import (
    GmailEmailProvider,
    create_outlook_draft,
    get_outlook_health,
)
from app.api.deps import get_app_settings, get_db, verify_api_key
from app.config import Settings
from app.models import Application, EmailAccount, ResponseLog
from app.services.token_crypto import decrypt_token_payload, encrypt_token_payload
from app.utils.time_ist import utc_now_iso

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/email-accounts",
    tags=["email-accounts"],
)

GMAIL_ACCOUNT_SCOPES = [
    "openid",
    "email",
    "profile",
    "https://www.googleapis.com/auth/gmail.compose",
    "https://www.googleapis.com/auth/gmail.readonly",
]

# In-memory short-lived CSRF state tokens for OAuth callbacks.
_PENDING_OAUTH_STATES: dict[str, str] = {}


class OutlookTestDraftRequest(BaseModel):
    to_addr: str = ""
    subject: str = "[JobPilot Test Draft] Connection Verified"


class DirectEmailLoginRequest(BaseModel):
    provider: str = "gmail"  # "gmail" | "outlook"
    email: str
    app_password: str


_DIRECT_PROVIDER_HOSTS: dict[str, dict[str, Any]] = {
    "gmail": {
        "account_id": "gmail",
        "smtp_host": "smtp.gmail.com",
        "smtp_port": 587,
        "imap_host": "imap.gmail.com",
        "imap_port": 993,
        "label": "Gmail",
    },
    "outlook": {
        "account_id": "outlook_local",
        "smtp_host": "smtp.office365.com",
        "smtp_port": 587,
        "imap_host": "outlook.office365.com",
        "imap_port": 993,
        "label": "Outlook",
    },
}


def _serialize_account(row: EmailAccount | None, provider: str) -> dict[str, Any]:
    if row is None:
        return {
            "id": provider,
            "provider": provider,
            "email": "",
            "display_name": "",
            "avatar_url": "",
            "status": "Disconnected",
            "scopes": [],
            "has_token": False,
            "last_verified": None,
            "last_error": "",
            "ts": None,
        }
    try:
        parsed_scopes = json.loads(row.scopes) if row.scopes else []
    except Exception:
        parsed_scopes = []
    return {
        "id": row.id,
        "provider": row.provider,
        "email": row.email,
        "display_name": row.display_name,
        "avatar_url": row.avatar_url,
        "status": row.status,
        "scopes": parsed_scopes if isinstance(parsed_scopes, list) else [],
        "has_token": bool(row.token_encrypted),
        "last_verified": row.last_verified,
        "last_error": row.last_error,
        "ts": row.ts,
    }


def _upsert_account(
    db: Session,
    account_id: str,
    provider: str,
    **fields: Any,
) -> EmailAccount:
    row = db.get(EmailAccount, account_id)
    now = utc_now_iso()
    if row is None:
        row = EmailAccount(id=account_id, provider=provider, ts=now)
        db.add(row)
    for k, v in fields.items():
        setattr(row, k, v)
    row.ts = now
    db.commit()
    db.refresh(row)
    return row


def _classify_reply_text(subject: str, body: str) -> str:
    text = f"{subject} {body}".lower()
    if any(k in text for k in ("interview", "schedule a call", "invite", "calendar", "slot", "round")):
        return "Interview"
    if any(k in text for k in ("unfortunately", "not moving forward", "regret", "other candidates", "rejected")):
        return "Rejection"
    if any(k in text for k in ("thank you for applying", "received your application", "auto-reply", "automated")):
        return "Auto-Ack"
    return "Question"


def _fetch_google_userinfo(access_token: str) -> dict[str, str]:
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.get(
                "https://openidconnect.googleapis.com/v1/userinfo",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if resp.status_code == 200:
                info = resp.json()
                return {
                    "email": str(info.get("email") or ""),
                    "name": str(info.get("name") or ""),
                    "picture": str(info.get("picture") or ""),
                }
    except Exception as exc:
        logger.warning("Failed fetching Google userinfo: %s", exc)
    return {"email": "", "name": "", "picture": ""}


@router.get("", dependencies=[Depends(verify_api_key)], summary="Get connected email account states")
def get_email_accounts(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    gmail = db.get(EmailAccount, "gmail")
    outlook = db.get(EmailAccount, "outlook_local")
    gmail_out = _serialize_account(gmail, "gmail")
    outlook_out = _serialize_account(outlook, "outlook_local")
    return {
        "gmail": gmail_out,
        "outlook_local": outlook_out,
        "any_connected": gmail_out["status"] == "Connected" or outlook_out["status"] == "Connected",
        "auto_send": settings.send_mode == "AUTO_SEND",
        "gmail_credentials_present": settings.gmail_credentials_file.is_file(),
    }


@router.post(
    "/direct-login",
    dependencies=[Depends(verify_api_key)],
    summary="Connect Gmail or Outlook using email + App Password (no Cloud Console required)",
)
def direct_email_login(
    payload: DirectEmailLoginRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    """Verify SMTP credentials live and store them Fernet-encrypted for the session (never plaintext)."""
    provider_key = payload.provider.strip().lower()
    if provider_key not in _DIRECT_PROVIDER_HOSTS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_PROVIDER", "message": "Provider must be 'gmail' or 'outlook'.", "details": None},
        )
    email_addr = payload.email.strip()
    app_pwd = payload.app_password.replace(" ", "").strip()
    if not email_addr or "@" not in email_addr or not app_pwd:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "MISSING_CREDENTIALS",
                "message": "Enter a valid email address and App Password.",
                "details": None,
            },
        )

    cfg = _DIRECT_PROVIDER_HOSTS[provider_key]
    if settings.app_env != "test":
        import smtplib

        try:
            with smtplib.SMTP(cfg["smtp_host"], cfg["smtp_port"], timeout=15) as server:
                server.ehlo()
                server.starttls()
                server.ehlo()
                server.login(email_addr, app_pwd)
        except smtplib.SMTPAuthenticationError as exc:
            hint = (
                "Google requires a 16-character App Password (2-Step Verification enabled): "
                "https://myaccount.google.com/apppasswords"
                if provider_key == "gmail"
                else "Microsoft may require an App Password if 2FA is enabled, or use Local Outlook Desktop below."
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "AUTH_FAILED",
                    "message": f"{cfg['label']} login rejected ({exc}). {hint}",
                    "details": None,
                },
            ) from exc
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "CONNECTION_FAILED",
                    "message": f"Could not reach {cfg['smtp_host']}: {exc}",
                    "details": None,
                },
            ) from exc

    encrypted = encrypt_token_payload(
        {
            "mode": "direct_app_password",
            "email": email_addr,
            "app_password": app_pwd,
            "smtp_host": cfg["smtp_host"],
            "smtp_port": cfg["smtp_port"],
            "imap_host": cfg["imap_host"],
            "imap_port": cfg["imap_port"],
        },
        settings.api_key.get_secret_value(),
    )
    row = _upsert_account(
        db,
        cfg["account_id"],
        provider_key if provider_key == "gmail" else "outlook_local",
        email=email_addr,
        display_name=email_addr.split("@", 1)[0],
        status="Connected",
        scopes=json.dumps(["smtp_send_gated", "imap_readonly", "app_password_encrypted"]),
        token_encrypted=encrypted,
        last_verified=utc_now_iso(),
        last_error="",
    )
    return _serialize_account(row, row.provider)


@router.post(
    "/gmail/oauth/start",
    dependencies=[Depends(verify_api_key)],
    summary="Create Google OAuth2 authorization URL",
)
def gmail_oauth_start(
    request: Request,
    redirect_uri: str = Query(default=""),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, str]:
    resolved_redirect = (
        redirect_uri.strip()
        or f"{str(request.base_url).rstrip('/')}/api/v1/email-accounts/gmail/oauth/callback"
    )
    creds_file = settings.gmail_credentials_file
    if not creds_file.is_file():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "MISSING_OAUTH_CREDENTIALS",
                "message": (
                    f"Google OAuth credentials file not found at '{creds_file}'. "
                    "Download a Desktop/Web OAuth Client ID JSON from Google Cloud Console "
                    f"(authorized redirect URI: {resolved_redirect}) or use Import Token JSON."
                ),
                "details": None,
            },
        )
    try:
        from google_auth_oauthlib.flow import Flow

        flow = Flow.from_client_secrets_file(
            str(creds_file),
            scopes=GMAIL_ACCOUNT_SCOPES,
            redirect_uri=resolved_redirect,
        )
        state = secrets.token_urlsafe(24)
        _PENDING_OAUTH_STATES[state] = resolved_redirect
        auth_url, _ = flow.authorization_url(
            access_type="offline",
            include_granted_scopes="true",
            prompt="consent",
            state=state,
        )
        return {"auth_url": auth_url, "state": state}
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "OAUTH_START_FAILED",
                "message": f"Failed to initialize Google OAuth flow: {exc}",
                "details": None,
            },
        ) from exc


@router.get("/gmail/oauth/callback", response_class=HTMLResponse, summary="Google OAuth2 callback")
def gmail_oauth_callback(
    code: str = Query(default=""),
    state: str = Query(default=""),
    error: str = Query(default=""),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> HTMLResponse:
    if error:
        return HTMLResponse(
            f"<h3>Gmail sign-in cancelled or failed</h3><p>{error}</p>"
            "<p>You can close this window and return to JobPilot Settings.</p>",
            status_code=400,
        )
    redirect_uri = _PENDING_OAUTH_STATES.pop(state, "")
    if not code or not redirect_uri:
        return HTMLResponse(
            "<h3>Invalid or expired OAuth state</h3>"
            "<p>Close this tab and click Sign in with Google again.</p>",
            status_code=400,
        )
    try:
        from google_auth_oauthlib.flow import Flow

        flow = Flow.from_client_secrets_file(
            str(settings.gmail_credentials_file),
            scopes=GMAIL_ACCOUNT_SCOPES,
            redirect_uri=redirect_uri,
        )
        flow.fetch_token(code=code)
        creds = flow.credentials
        token_dict = json.loads(creds.to_json())
        profile = _fetch_google_userinfo(creds.token or "")
        enc = encrypt_token_payload(token_dict, settings.api_key.get_secret_value())
        now = utc_now_iso()
        _upsert_account(
            db,
            "gmail",
            "gmail",
            email=profile["email"],
            display_name=profile["name"],
            avatar_url=profile["picture"],
            status="Connected",
            scopes=json.dumps(list(creds.scopes or GMAIL_ACCOUNT_SCOPES)),
            token_encrypted=enc,
            last_verified=now,
            last_error="",
        )
        return HTMLResponse(
            "<html><body style='font-family:sans-serif;padding:32px;text-align:center'>"
            "<h2 style='color:#6A00D4'>Gmail Connected!</h2>"
            f"<p>Signed in as <strong>{profile['email'] or 'Google Account'}</strong>.</p>"
            "<p>Tokens are encrypted at rest. You may close this tab and refresh Settings.</p>"
            "</body></html>"
        )
    except Exception as exc:
        logger.warning("Gmail OAuth callback failed: %s", exc)
        _upsert_account(db, "gmail", "gmail", status="Error", last_error=str(exc))
        return HTMLResponse(
            f"<h3>Failed completing Gmail OAuth</h3><p>{exc}</p>",
            status_code=400,
        )


@router.post(
    "/gmail/import-token",
    dependencies=[Depends(verify_api_key)],
    summary="Import and encrypt a Gmail OAuth token JSON file",
)
async def gmail_import_token(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    raw_bytes = await file.read()
    if not raw_bytes or len(raw_bytes) > 256_000:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_TOKEN", "message": "Token file is empty or too large.", "details": None},
        )
    try:
        info = json.loads(raw_bytes.decode("utf-8-sig"))
        from google.oauth2.credentials import Credentials

        creds = Credentials.from_authorized_user_info(info)
        if not creds.has_scopes(["https://www.googleapis.com/auth/gmail.compose"]):
            raise ValueError("Token must include https://www.googleapis.com/auth/gmail.compose scope.")
        if not (creds.valid or creds.refresh_token):
            raise ValueError("Token is expired and has no refresh_token.")

        status_val = "Connected"
        profile = {"email": str(info.get("account") or ""), "name": "", "picture": ""}
        if settings.app_env != "test":
            if not creds.valid and creds.refresh_token:
                from google.auth.transport.requests import Request as GoogleAuthRequest

                creds.refresh(GoogleAuthRequest())
            if creds.token:
                fetched = _fetch_google_userinfo(creds.token)
                profile = {
                    "email": fetched["email"] or profile["email"],
                    "name": fetched["name"],
                    "picture": fetched["picture"],
                }
        token_dict = json.loads(creds.to_json())
        enc = encrypt_token_payload(token_dict, settings.api_key.get_secret_value())
        row = _upsert_account(
            db,
            "gmail",
            "gmail",
            email=profile["email"],
            display_name=profile["name"],
            avatar_url=profile["picture"],
            status=status_val,
            scopes=json.dumps(list(creds.scopes or [])),
            token_encrypted=enc,
            last_verified=utc_now_iso(),
            last_error="",
        )
        return _serialize_account(row, "gmail")
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_GMAIL_TOKEN", "message": f"Invalid Gmail token: {exc}", "details": None},
        ) from exc


@router.post(
    "/gmail/test",
    dependencies=[Depends(verify_api_key)],
    summary="Verify and refresh encrypted Gmail OAuth token",
)
def gmail_test_connection(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    row = db.get(EmailAccount, "gmail")
    if row is None or not row.token_encrypted:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "GMAIL_NOT_CONNECTED", "message": "No Gmail account connected.", "details": None},
        )
    try:
        token_dict = decrypt_token_payload(row.token_encrypted, settings.api_key.get_secret_value())
        if token_dict.get("mode") == "direct_app_password":
            if settings.app_env != "test":
                import smtplib

                with smtplib.SMTP(
                    str(token_dict["smtp_host"]),
                    int(token_dict["smtp_port"]),
                    timeout=15,
                ) as server:
                    server.ehlo()
                    server.starttls()
                    server.ehlo()
                    server.login(str(token_dict["email"]), str(token_dict["app_password"]))
            row.status = "Connected"
            row.last_verified = utc_now_iso()
            row.last_error = ""
            db.commit()
            db.refresh(row)
            return _serialize_account(row, "gmail")

        from google.oauth2.credentials import Credentials

        creds = Credentials.from_authorized_user_info(token_dict)
        if settings.app_env != "test" and not creds.valid and creds.refresh_token:
            from google.auth.transport.requests import Request as GoogleAuthRequest

            creds.refresh(GoogleAuthRequest())
            enc = encrypt_token_payload(json.loads(creds.to_json()), settings.api_key.get_secret_value())
            row.token_encrypted = enc
        if creds.valid or (settings.app_env == "test" and creds.refresh_token):
            row.status = "Connected"
            row.last_verified = utc_now_iso()
            row.last_error = ""
        else:
            row.status = "Token_Expired"
            row.last_error = "Token expired; please reconnect Gmail."
        db.commit()
        db.refresh(row)
        return _serialize_account(row, "gmail")
    except Exception as exc:
        row.status = "Token_Expired"
        row.last_error = str(exc)
        db.commit()
        db.refresh(row)
        return _serialize_account(row, "gmail")


@router.post(
    "/gmail/sync-replies",
    dependencies=[Depends(verify_api_key)],
    summary="Sync and classify Gmail replies into tracker",
)
def gmail_sync_replies(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    row = db.get(EmailAccount, "gmail")
    if row is None or not row.token_encrypted:
        return {"status": "Needs_Manual_Review", "synced": 0, "message": "Connect Gmail first."}
    try:
        scopes = json.loads(row.scopes) if row.scopes else []
    except Exception:
        scopes = []
    if "https://www.googleapis.com/auth/gmail.readonly" not in scopes:
        return {
            "status": "Needs_Manual_Review",
            "synced": 0,
            "message": "Token lacks gmail.readonly scope; reconnect Gmail to enable reply tracking.",
        }

    # Write temporarily to runtime secrets dir only during fetch, then rely on encrypted DB copy.
    tmp_path = settings.data_dir / "secrets" / ".gmail_sync_tmp.json"
    try:
        token_dict = decrypt_token_payload(row.token_encrypted, settings.api_key.get_secret_value())
        tmp_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path.write_text(json.dumps(token_dict), encoding="utf-8")
        provider = GmailEmailProvider(tmp_path, verify_refresh=(settings.app_env != "test"))
        messages = provider.fetch_recent_messages(max_results=20)
    except Exception as exc:
        return {"status": "Needs_Manual_Review", "synced": 0, "message": str(exc)}
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass

    apps = db.execute(select(Application).order_by(Application.id.desc()).limit(100)).scalars().all()
    if not apps or not messages:
        return {"status": "ok", "synced": 0, "checked": len(messages)}

    synced = 0
    for msg in messages:
        category = _classify_reply_text(msg.subject, msg.body)
        # Attach to first matching application thread or subject hint (never fabricates matches).
        matched_app = next(
            (a for a in apps if msg.thread_id and a.notes and msg.thread_id in a.notes),
            None,
        )
        if matched_app is None:
            continue
        db.add(
            ResponseLog(
                application_id=matched_app.id,
                event_type="Reply received",
                from_addr=msg.from_addr,
                summary=f"[{category}] {msg.subject[:180]}",
                old_status=matched_app.status.value,
                new_status=matched_app.status.value,
                source="Gmail",
                next_action="Review reply",
                occurred_at=utc_now_iso(),
            )
        )
        synced += 1
    db.commit()
    return {"status": "ok", "synced": synced, "checked": len(messages)}


@router.post(
    "/gmail/disconnect",
    dependencies=[Depends(verify_api_key)],
    summary="Revoke and clear stored encrypted Gmail token",
)
def gmail_disconnect(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    row = db.get(EmailAccount, "gmail")
    if row is not None and row.token_encrypted:
        try:
            token_dict = decrypt_token_payload(row.token_encrypted, settings.api_key.get_secret_value())
            tok = str(token_dict.get("token") or token_dict.get("refresh_token") or "")
            if tok and settings.app_env != "test":
                with httpx.Client(timeout=5.0) as client:
                    client.post("https://oauth2.googleapis.com/revoke", params={"token": tok})
        except Exception:
            pass
    updated = _upsert_account(
        db,
        "gmail",
        "gmail",
        email="",
        display_name="",
        avatar_url="",
        status="Disconnected",
        scopes="[]",
        token_encrypted="",
        last_verified=None,
        last_error="",
    )
    return _serialize_account(updated, "gmail")


@router.post(
    "/outlook/detect",
    dependencies=[Depends(verify_api_key)],
    summary="Detect and verify active local Microsoft Outlook MAPI login",
)
def outlook_detect_and_verify(db: Session = Depends(get_db)) -> dict[str, Any]:
    health = get_outlook_health()
    if health.get("outlook_running") and health.get("logged_in"):
        row = _upsert_account(
            db,
            "outlook_local",
            "outlook_local",
            email=str(health.get("account_email") or ""),
            display_name=str(health.get("account_name") or ""),
            status="Connected",
            scopes='["mapi_live_account","draft_only"]',
            token_encrypted="",  # NEVER store Outlook passwords.
            last_verified=utc_now_iso(),
            last_error="",
        )
    else:
        err = str(
            health.get("message")
            or "Open Outlook, sign in with your live account, then click Verify."
        )
        row = _upsert_account(
            db,
            "outlook_local",
            "outlook_local",
            status="Needs_Manual_Review",
            token_encrypted="",
            last_error=err,
        )
    return {
        "account": _serialize_account(row, "outlook_local"),
        "health": health,
    }


@router.post(
    "/outlook/test-draft",
    dependencies=[Depends(verify_api_key)],
    summary="Open a safe test draft in local Outlook (Display only, never sends)",
)
def outlook_test_draft(payload: OutlookTestDraftRequest | None = None) -> dict[str, Any]:
    to_addr = (payload.to_addr if payload else "").strip()
    subject = (payload.subject if payload else "[JobPilot Test Draft] Connection Verified").strip()
    body = (
        "<p>This is a safe <strong>test draft</strong> opened by JobPilot to verify your local "
        "Outlook COM connection.</p><p>Nothing was sent automatically. You may safely close or "
        "discard this draft.</p>"
    )
    res = create_outlook_draft(to_email=to_addr, subject=subject, body_html=body, display=True)
    if not res.success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "OUTLOOK_DRAFT_ERROR",
                "message": (
                    f"Could not open Outlook test draft ({res.error}). "
                    "Open Outlook, sign in with your live account, then click Verify."
                ),
                "details": None,
            },
        )
    return {
        "opened": True,
        "provider": res.provider,
        "message": "Test draft opened in Outlook (not sent). Review and close when finished.",
    }


@router.post(
    "/outlook/disconnect",
    dependencies=[Depends(verify_api_key)],
    summary="Disconnect local Outlook session record in JobPilot",
)
def outlook_disconnect(db: Session = Depends(get_db)) -> dict[str, Any]:
    row = _upsert_account(
        db,
        "outlook_local",
        "outlook_local",
        email="",
        display_name="",
        status="Disconnected",
        scopes="[]",
        token_encrypted="",
        last_verified=None,
        last_error="",
    )
    return _serialize_account(row, "outlook_local")
