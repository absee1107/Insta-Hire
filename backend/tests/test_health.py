"""Tests for /api/v1/health, error formatting, and X-API-Key dependency."""

from __future__ import annotations

from fastapi import Depends
from fastapi.testclient import TestClient

from app.api.deps import verify_api_key
from app.config import Settings
from app.main import create_app


def test_health_endpoint_returns_ok(client: TestClient) -> None:
    """GET /api/v1/health works without auth and reports SQLite WAL & readiness."""
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["db_reachable"] is True
    assert data["db_journal_mode"].lower() == "wal"
    assert data["db_foreign_keys"] is True
    assert data["gemini_key_present"] is True
    assert data["mail_auth_valid"] is False
    assert data["last_run_at"] is None
    assert data["send_mode"] == "DRAFT_ONLY"
    assert data["timestamp_ist"].endswith("IST")


def test_openapi_docs_served(client: TestClient) -> None:
    """FastAPI serves OpenAPI schema and /docs."""
    assert client.get("/openapi.json").status_code == 200
    assert client.get("/docs").status_code == 200


def test_protected_route_requires_valid_api_key(test_settings: Settings) -> None:
    """Routes protected by verify_api_key enforce X-API-Key with standard error shape."""
    app = create_app(settings=test_settings)

    @app.get("/api/v1/_protected-probe", dependencies=[Depends(verify_api_key)])
    def protected_probe() -> dict[str, bool]:
        return {"ok": True}

    with TestClient(app) as client:
        missing = client.get("/api/v1/_protected-probe")
        assert missing.status_code == 401
        assert missing.json() == {
            "code": "UNAUTHORIZED",
            "message": "Invalid or missing X-API-Key header.",
            "details": None,
        }

        wrong = client.get("/api/v1/_protected-probe", headers={"X-API-Key": "wrong"})
        assert wrong.status_code == 401

        valid = client.get(
            "/api/v1/_protected-probe",
            headers={"X-API-Key": "test-secret-api-key"},
        )
        assert valid.status_code == 200
        assert valid.json() == {"ok": True}
