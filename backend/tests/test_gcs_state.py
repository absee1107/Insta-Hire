"""Tests for GCS Master Resume bootstrap and upload sync."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import Base, create_db_engine, create_session_factory
from app.models import FactsLedger, Resume
from app.services.gcs_state import bootstrap_master_resume_from_gcs, sync_master_resume_to_gcs


def test_gcs_sync_and_bootstrap_idempotent(
    test_settings: Settings,
    tmp_path: Path,
) -> None:
    """Master Resume syncs to GCS and bootstraps once when DB has no Resume rows."""
    cfg = test_settings.model_copy(update={"gcs_state_bucket": "demo-state-bucket"})
    engine = create_db_engine(cfg.database_url)
    Base.metadata.create_all(engine)
    SessionLocal = create_session_factory(engine)
    with SessionLocal() as db_session:
        stored: dict[str, bytes] = {}

        def handler(request: httpx.Request) -> httpx.Response:
            if request.method == "POST" and "upload/storage/v1" in str(request.url):
                name = request.url.params.get("name", "")
                stored[name] = request.content
                return httpx.Response(200, json={"name": name})
            if request.method == "GET" and "master_resume%2Flatest.json" in str(request.url):
                data = stored.get("master_resume/latest.json")
                if data is None:
                    return httpx.Response(404)
                return httpx.Response(200, content=data)
            if request.method == "GET" and "master_resume%2Flatest.bin" in str(request.url):
                data = stored.get("master_resume/latest.bin")
                if data is None:
                    return httpx.Response(404)
                return httpx.Response(200, content=data)
            return httpx.Response(404)

        transport = httpx.MockTransport(handler)

        src_resume = tmp_path / "Sample_Resume.txt"
        src_resume.write_text(
            "Shashank Abhishek\nshashank@example.com\n12+ years in GenAI, Databricks, SQL, Power BI\n",
            encoding="utf-8",
        )

        assert sync_master_resume_to_gcs(
            cfg, src_resume, "Sample_Resume.txt", token="fake-tok", transport=transport
        )
        meta = json.loads(stored["master_resume/latest.json"].decode("utf-8"))
        assert meta["filename"] == "Sample_Resume.txt"

        assert bootstrap_master_resume_from_gcs(
            db_session, cfg, token="fake-tok", transport=transport
        )
        resumes = db_session.execute(select(Resume)).scalars().all()
        assert len(resumes) == 1
        assert resumes[0].is_active is True
        ledgers = db_session.execute(select(FactsLedger)).scalars().all()
        assert len(ledgers) == 1
        assert ledgers[0].ledger_json.get("identity") is not None

        # Idempotent: calling again when a Resume already exists returns False
        assert (
            bootstrap_master_resume_from_gcs(
                db_session, cfg, token="fake-tok", transport=transport
            )
            is False
        )
