"""Pytest fixtures for JobPilot backend tests."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import Settings
from app.main import create_app


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:
    """Create isolated test settings backed by a temporary directory and SQLite file."""
    db_file = tmp_path / "jobpilot_test.db"
    data_dir = tmp_path / "data"
    return Settings(
        _env_file=None,
        app_env="test",
        api_key=SecretStr("test-secret-api-key"),
        database_url=f"sqlite:///{db_file.as_posix()}",
        gemini_api_key=SecretStr("fake-gemini-key"),
        gemini_model="gemini-test",
        gmail_credentials_file=tmp_path / "secrets" / "gmail_credentials.json",
        gmail_token_file=tmp_path / "secrets" / "gmail_token.json",
        data_dir=data_dir,
        send_mode="DRAFT_ONLY",
    )


@pytest.fixture()
def client(test_settings: Settings) -> TestClient:
    """Provide a FastAPI TestClient wired to isolated test settings."""
    app = create_app(settings=test_settings)
    with TestClient(app) as test_client:
        yield test_client
