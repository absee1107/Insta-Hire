"""Tests for /api/v1/auth endpoints, dotenv extraction, passcode login, and session tokens."""

from __future__ import annotations

from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import Settings
from app.main import create_app


def test_login_with_api_key_and_session_token_access(
    client: TestClient,
    test_settings: Settings,
) -> None:
    """POST /api/v1/auth/login accepts API_KEY, sets cookie, and returns a usable session token."""
    raw_key = test_settings.api_key.get_secret_value()
    resp = client.post("/api/v1/auth/login", json={"credential": raw_key})
    assert resp.status_code == 200
    body = resp.json()
    assert body["authenticated"] is True
    assert body["auth_method"] == "api_key"
    token = body["token"]
    assert token.startswith("jp_sess_")

    # Signed token works via X-API-Key, Bearer header, or session cookie
    assert (
        client.get("/api/v1/auth/verify", headers={"X-API-Key": token}).status_code == 200
    )
    assert (
        client.get(
            "/api/v1/auth/verify",
            headers={"Authorization": f"Bearer {token}"},
        ).status_code
        == 200
    )
    assert client.get("/api/v1/auth/verify").status_code == 200  # cookie persisted in client


def test_login_accepts_full_dotenv_text_and_passcode(test_settings: Settings) -> None:
    """POST /api/v1/auth/login extracts API_KEY from pasted dotenv blocks and supports DASHBOARD_PASSCODE."""
    custom_settings = test_settings.model_copy(
        update={"dashboard_passcode": SecretStr("pilot-2026")}
    )
    app = create_app(custom_settings)
    with TestClient(app) as c:
        dotenv_block = (
            "# Header\n"
            "OPENAI_API_KEY=sk-or-wrong-line-15\n"
            f"API_KEY={custom_settings.api_key.get_secret_value()}\n"
            "GEMINI_API_KEY=gem-wrong-line-16\n"
        )
        r1 = c.post("/api/v1/auth/login", json={"credential": dotenv_block})
        assert r1.status_code == 200
        assert r1.json()["auth_method"] == "api_key"

        r2 = c.post("/api/v1/auth/login", json={"credential": "pilot-2026"})
        assert r2.status_code == 200
        assert r2.json()["auth_method"] == "passcode"

        r_bad = c.post("/api/v1/auth/login", json={"credential": "wrong-passcode"})
        assert r_bad.status_code == 401
