"""Tests for ORM schema, migrations, change_log audit hooks, and DB run lock."""

from __future__ import annotations

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, select

from app.db import create_db_engine, create_session_factory
from app.models import (
    Application,
    ApplicationStatus,
    ChangeLog,
    ChangedBy,
    Company,
    Job,
    JobStatus,
)
from app.repositories import acquire_run_lock, change_context, release_run_lock
from app.utils.hashing import job_dedupe_key, sha256_text


def test_alembic_initial_schema_up_and_down(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Migration 0002 creates all 17 tables and downgrades cleanly."""
    backend_root = Path(__file__).resolve().parents[1]
    db_file = tmp_path / "schema_test.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")

    alembic_cfg = Config(str(backend_root / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_root / "alembic"))

    command.upgrade(alembic_cfg, "head")
    engine = create_db_engine(f"sqlite:///{db_file.as_posix()}")
    tables = set(inspect(engine).get_table_names())
    expected = {
        "ats_reports",
        "candidate_profile",
        "change_log",
        "companies",
        "company_briefs",
        "company_playbooks",
        "contacts",
        "critiques",
        "curriculum_roadmap",
        "daily_briefings",
        "delivery_metrics",
        "documents",
        "emails",
        "facts_ledger",
        "flashcards",
        "interview_sessions",
        "job_scores",
        "jobs",
        "response_log",
        "resumes",
        "run_events",
        "run_locks",
        "runs",
        "salary_benchmarks",
        "search_log",
        "settings",
        "skill_gaps",
        "story_bank",
        "story_variants",
        "study_packs",
        "topic_scores",
        "weekly_insights",
    }
    assert expected.issubset(tables)
    engine.dispose()

    command.downgrade(alembic_cfg, "0001_baseline")
    engine_after = create_db_engine(f"sqlite:///{db_file.as_posix()}")
    assert expected.isdisjoint(set(inspect(engine_after).get_table_names()))
    engine_after.dispose()


def test_change_log_hook_and_no_hard_delete(tmp_path: Path) -> None:
    """Updating tracked entities writes change_log rows and deletes are blocked."""
    db_file = tmp_path / "audit_test.db"
    engine = create_db_engine(f"sqlite:///{db_file.as_posix()}")
    from app.db import Base

    Base.metadata.create_all(engine)
    session_factory = create_session_factory(engine)

    with session_factory() as db:
        company = Company(name="Acme AI", domain="acme.in")
        db.add(company)
        db.flush()

        job = Job(
            source_portal="google_jobs",
            source_job_id="job-1",
            url="https://acme.in/jobs/1",
            company_id=company.id,
            title="GenAI Architect",
            location="Bengaluru",
            jd_text="Build GenAI on GCP and Databricks",
            jd_hash=sha256_text("Build GenAI on GCP and Databricks"),
            dedupe_key=job_dedupe_key("Acme AI", "GenAI Architect", "Bengaluru"),
            status=JobStatus.NEW,
        )
        db.add(job)
        db.flush()

        app = Application(job_id=job.id, status=ApplicationStatus.DRAFTED)
        db.add(app)
        db.commit()

        with change_context(db, changed_by=ChangedBy.CANDIDATE, reason="Approved in UI"):
            app.status = ApplicationStatus.APPLIED
            app.remarks = "Sent manually"
            db.commit()

        logs = db.execute(select(ChangeLog)).scalars().all()
        fields = {entry.field: entry for entry in logs}
        assert "status" in fields
        assert fields["status"].old_value == "DRAFTED"
        assert fields["status"].new_value == "APPLIED"
        assert fields["status"].changed_by == ChangedBy.CANDIDATE
        assert fields["status"].reason == "Approved in UI"

        db.delete(app)
        with pytest.raises(ValueError, match="Hard deletes are forbidden"):
            db.flush()
        db.rollback()

    engine.dispose()


def test_run_lock_prevents_concurrent_runs(tmp_path: Path) -> None:
    """DB-level run lock allows only one active run at a time."""
    db_file = tmp_path / "lock_test.db"
    engine = create_db_engine(f"sqlite:///{db_file.as_posix()}")
    from app.db import Base

    Base.metadata.create_all(engine)
    session_factory = create_session_factory(engine)

    with session_factory() as db:
        assert acquire_run_lock(db, run_id=1) is True
        assert acquire_run_lock(db, run_id=2) is False
        release_run_lock(db, run_id=1)
        assert acquire_run_lock(db, run_id=2) is True

    engine.dispose()
