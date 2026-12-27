"""Tests for Task 32: Email Account Setup (Gmail OAuth2 encrypted storage + Local Outlook Live Login)."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.agent.tools.mail import MailDispatchResult
from app.config import Settings
from app.db import Base
from app.main import create_app
from app.models import EmailAccount
from app.services.token_crypto import decrypt_token_payload, encrypt_token_payload


def test_token_crypto_roundtrip_is_encrypted() -> None:
    payload = {"token": "ya29.super-secret-access", "refresh_token": "1//secret-refresh"}
    secret = "unit-test-api-key"
    enc = encrypt_token_payload(payload, secret)
    assert enc != ""
    assert "super-secret-access" not in enc
    assert "secret-refresh" not in enc
    assert decrypt_token_payload(enc, secret) == payload


def test_email_accounts_gmail_import_encrypt_test_and_disconnect(test_settings: Settings) -> None:
    app = create_app(settings=test_settings)
    Base.metadata.create_all(app.state.engine)
    headers = {"X-API-Key": test_settings.api_key.get_secret_value()}

    with TestClient(app) as tc:
        initial = tc.get("/api/v1/email-accounts", headers=headers)
        assert initial.status_code == 200
        body = initial.json()
        assert body["gmail"]["status"] == "Disconnected"
        assert body["outlook_local"]["status"] == "Disconnected"
        assert body["auto_send"] is False

        token_payload = {
            "token": "ya29.test-token-value",
            "refresh_token": "1//test-refresh-value",
            "token_uri": "https://oauth2.googleapis.com/token",
            "client_id": "test-client-id.apps.googleusercontent.com",
            "client_secret": "test-client-secret",
            "scopes": ["https://www.googleapis.com/auth/gmail.compose"],
            "account": "shashank@example.com",
        }
        imp = tc.post(
            "/api/v1/email-accounts/gmail/import-token",
            headers=headers,
            files={"file": ("gmail_token.json", json.dumps(token_payload).encode("utf-8"), "application/json")},
        )
        assert imp.status_code == 200
        imp_json = imp.json()
        assert imp_json["status"] == "Connected"
        assert imp_json["has_token"] is True
        assert "token_encrypted" not in imp_json

        # Ensure DB stores ciphertext ONLY (never plaintext token or refresh_token).
        with app.state.session_factory() as db:
            row = db.get(EmailAccount, "gmail")
            assert row is not None
            assert row.token_encrypted
            assert "ya29.test-token-value" not in row.token_encrypted
            assert "1//test-refresh-value" not in row.token_encrypted

        # Test connection succeeds
        tested = tc.post("/api/v1/email-accounts/gmail/test", headers=headers)
        assert tested.status_code == 200
        assert tested.json()["status"] == "Connected"

        # Compose-only token flags Needs_Manual_Review on reply sync
        sync_res = tc.post("/api/v1/email-accounts/gmail/sync-replies", headers=headers)
        assert sync_res.status_code == 200
        assert sync_res.json()["status"] == "Needs_Manual_Review"

        # Disconnect clears encrypted token
        disc = tc.post("/api/v1/email-accounts/gmail/disconnect", headers=headers)
        assert disc.status_code == 200
        assert disc.json()["status"] == "Disconnected"
        assert disc.json()["has_token"] is False


def test_outlook_detect_verify_test_draft_and_disconnect(test_settings: Settings) -> None:
    app = create_app(settings=test_settings)
    Base.metadata.create_all(app.state.engine)
    headers = {"X-API-Key": test_settings.api_key.get_secret_value()}

    fake_health_ok = {
        "status": "healthy",
        "outlook_running": True,
        "logged_in": True,
        "account_name": "Shashank Abhishek",
        "account_email": "shashank@outlook.com",
        "user_email": "shashank@outlook.com",
        "inbox_count": 42,
        "drafts_count": 3,
        "accounts": [{"display_name": "Shashank Abhishek", "email": "shashank@outlook.com"}],
    }
    fake_health_down = {
        "status": "error",
        "outlook_running": False,
        "logged_in": False,
        "account_name": "",
        "account_email": "",
        "user_email": "",
        "inbox_count": 0,
        "drafts_count": 0,
        "accounts": [],
        "message": "Outlook not running",
    }

    with TestClient(app) as tc:
        with patch("app.api.email_accounts.get_outlook_health", return_value=fake_health_ok):
            det = tc.post("/api/v1/email-accounts/outlook/detect", headers=headers)
        assert det.status_code == 200
        assert det.json()["account"]["status"] == "Connected"
        assert det.json()["account"]["email"] == "shashank@outlook.com"
        assert det.json()["account"]["has_token"] is False  # Never stores passwords

        with patch(
            "app.api.email_accounts.create_outlook_draft",
            return_value=MailDispatchResult(success=True, provider="outlook_com", message_id="eid-1"),
        ) as mock_draft:
            td = tc.post("/api/v1/email-accounts/outlook/test-draft", headers=headers, json={})
        assert td.status_code == 200
        assert td.json()["opened"] is True
        assert mock_draft.call_args.kwargs.get("display") is True

        with patch("app.api.email_accounts.get_outlook_health", return_value=fake_health_down):
            down = tc.post("/api/v1/email-accounts/outlook/detect", headers=headers)
        assert down.status_code == 200
        assert down.json()["account"]["status"] == "Needs_Manual_Review"

        disc = tc.post("/api/v1/email-accounts/outlook/disconnect", headers=headers)
        assert disc.status_code == 200
        assert disc.json()["status"] == "Disconnected"


def test_direct_email_login_encrypts_credentials(test_settings: Settings) -> None:
    app = create_app(settings=test_settings)
    Base.metadata.create_all(app.state.engine)
    headers = {"X-API-Key": test_settings.api_key.get_secret_value()}

    with TestClient(app) as tc:
        resp = tc.post(
            "/api/v1/email-accounts/direct-login",
            headers=headers,
            json={
                "provider": "gmail",
                "email": "user@gmail.com",
                "app_password": "abcd efgh ijkl mnop",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "Connected"
        assert data["email"] == "user@gmail.com"
        assert data["has_token"] is True
        assert "token_encrypted" not in data

        with app.state.session_factory() as db:
            row = db.get(EmailAccount, "gmail")
            assert row is not None
            assert "abcdefghijklmnop" not in row.token_encrypted
            assert row.token_encrypted

        tested = tc.post("/api/v1/email-accounts/gmail/test", headers=headers)
        assert tested.status_code == 200
        assert tested.json()["status"] == "Connected"
