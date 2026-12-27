"""Tests for configuration validation, SQLite pragmas, Alembic baseline, and utilities."""

from __future__ import annotations

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from pydantic import SecretStr, ValidationError
from sqlalchemy import text

from app.config import Settings
from app.db import create_db_engine
from app.utils.hashing import job_dedupe_key
from app.utils.paths import (
    build_artifact_filename,
    non_overwriting_path,
    resolve_under_base,
    sanitize_segment,
)
from app.utils.time_ist import format_ist


def test_settings_fail_fast_when_api_key_missing_or_blank(monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings must reject missing or whitespace-only API_KEY."""
    monkeypatch.delenv("API_KEY", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)

    with pytest.raises(ValidationError, match="API_KEY"):
        Settings(_env_file=None, api_key=SecretStr("   "))


def test_masked_summary_never_exposes_secrets(test_settings: Settings) -> None:
    """Masked settings diagnostics must never include raw secret values."""
    summary = test_settings.masked_summary()
    serialized = str(summary)
    assert "test-secret-api-key" not in serialized
    assert "fake-gemini-key" not in serialized
    assert summary["api_key_status"] == "configured"
    assert summary["gemini_api_key_status"] == "configured"
    assert summary["smtp_pass_status"] == "unset"


def test_sqlite_pragmas_enabled_on_file_db(tmp_path: Path) -> None:
    """Every SQLite connection must enable WAL mode, foreign_keys, and busy_timeout."""
    db_file = tmp_path / "nested" / "pragmas.db"
    engine = create_db_engine(f"sqlite:///{db_file.as_posix()}")
    with engine.connect() as conn:
        journal_mode = conn.execute(text("PRAGMA journal_mode;")).scalar_one()
        foreign_keys = conn.execute(text("PRAGMA foreign_keys;")).scalar_one()
        busy_timeout = conn.execute(text("PRAGMA busy_timeout;")).scalar_one()

    assert str(journal_mode).lower() == "wal"
    assert int(foreign_keys) == 1
    assert int(busy_timeout) == 30000
    engine.dispose()


def test_alembic_baseline_upgrade_and_downgrade(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Alembic baseline migration must upgrade and downgrade cleanly."""
    backend_root = Path(__file__).resolve().parents[1]
    db_file = tmp_path / "alembic_test.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")

    alembic_cfg = Config(str(backend_root / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_root / "alembic"))

    command.upgrade(alembic_cfg, "0001_baseline")
    engine = create_db_engine(f"sqlite:///{db_file.as_posix()}")
    with engine.connect() as conn:
        version = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    assert version == "0001_baseline"
    engine.dispose()

    command.downgrade(alembic_cfg, "base")


def test_path_helpers_and_traversal_protection(tmp_path: Path) -> None:
    """Filename sanitizer, versioning, and path-traversal guard behave safely."""
    assert sanitize_segment("Acme Corp! / Lead AI") == "Acme_Corp_Lead_AI"
    filename = build_artifact_filename(
        "Aarav Sharma",
        "Very Long Enterprise Technology Company Name Pvt Ltd",
        "Principal Generative AI Solution Architect",
        "20261209",
        "pdf",
    )
    assert len(filename) <= 100
    assert filename.endswith("_20261209.pdf")

    first = tmp_path / "resume.pdf"
    first.write_bytes(b"v1")
    second = non_overwriting_path(first)
    assert second.name == "resume_v2.pdf"
    second.write_bytes(b"v2")
    third = non_overwriting_path(first)
    assert third.name == "resume_v3.pdf"

    safe_child = resolve_under_base(tmp_path, "resume.pdf")
    assert safe_child == first.resolve()
    with pytest.raises(ValueError, match="escapes"):
        resolve_under_base(tmp_path, "../outside.txt")


def test_hashing_and_ist_formatting() -> None:
    """Dedupe keys normalize case/whitespace and IST timestamps format cleanly."""
    k1 = job_dedupe_key("Acme AI", "Lead Data Scientist", "Bengaluru")
    k2 = job_dedupe_key("  acme   ai ", "lead data   scientist", "bengaluru ")
    assert k1 == k2
    assert format_ist("2026-12-09T01:30:00+00:00") == "2026-12-09 07:00 IST"
