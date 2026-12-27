"""Tests for Task 24: One-Click Outlook Draft (Item.Display) & Strict Pre-Flight Guardrails."""

from __future__ import annotations

import sys
import types
from pathlib import Path
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import Settings
from app.db import Base
from app.main import create_app
from app.models import Application, CandidateProfile, Company, Job, JobScore, JobStatus, ScoreDecision

SAMPLE_RESUME = """Shashank Abhishek
shashank@example.in | +91 98765 43210

Summary
12+ years leading GenAI, Azure, GCP, Databricks, SAS, SQL, Power BI, and Alteryx.

Experience
Lead Architect | DataWorks | Bengaluru | Jan 2022 - Present
- Leading 2 projects on Azure OpenAI and Databricks cutting latency by 40%.
"""


def test_task24_one_click_outlook_draft_guardrails_and_display(tmp_path: Path, monkeypatch) -> None:
    cfg = Settings(
        _env_file=None,
        app_env="test",
        api_key=SecretStr("t24-key"),
        database_url=f"sqlite:///{(tmp_path / 't24.db').as_posix()}",
        gemini_api_key=SecretStr(""),
        gemini_model="",
        openrouter_api_key=SecretStr(""),
        data_dir=tmp_path / "data",
        send_mode="DRAFT_ONLY",
    )
    app = create_app(settings=cfg)
    Base.metadata.create_all(app.state.engine)
    headers = {"X-API-Key": "t24-key"}

    with TestClient(app) as tc:
        assert (
            tc.post(
                "/api/v1/resumes",
                headers=headers,
                files={"file": ("resume.txt", SAMPLE_RESUME.encode("utf-8"), "text/plain")},
            ).status_code
            == 201
        )

        with app.state.session_factory() as db:
            db.add(
                CandidateProfile(
                    full_name="Shashank Abhishek",
                    email="shashank@example.in",
                    phone="+91 98765 43210",
                    city="Bengaluru",
                    total_exp_years=12.0,
                    notice_days=30,
                )
            )
            comp = Company(name="OrbitData India", domain="orbitdata.in")
            db.add(comp)
            db.flush()
            j_no_email = Job(
                company_id=comp.id,
                source_portal="google_jobs",
                source_job_id="orb-1",
                url="https://orbitdata.in/j1",
                title="Data Analytics Manager",
                location="Bengaluru",
                jd_text="Need Power BI, SQL, Alteryx, GenAI, Databricks.",
                jd_hash="orb-h1",
                dedupe_key="orb-d1",
                status=JobStatus.SHORTLISTED,
            )
            db.add(j_no_email)
            db.flush()
            db.add(JobScore(job_id=j_no_email.id, total=88, matched_json=["Power BI", "SQL", "GenAI"], decision=ScoreDecision.APPLY))
            db.commit()
            job_id = j_no_email.id

        # 1. Missing HR email -> MUST block draft creation with 400 and set Needs_Email_Manual_Entry
        blocked = tc.post(f"/api/v1/jobs/{job_id}/create-outlook-draft", headers=headers)
        assert blocked.status_code == 400
        assert blocked.json()["code"] == "MISSING_RECIPIENT"

        listed = tc.get("/api/v1/jobs", headers=headers).json()["items"]
        assert listed[0]["workflow_stage"] == "Needs_Email_Manual_Entry"

        # 2. Supply verified HR email -> generates attachments, calls Save() + Display(), NEVER Send()
        mock_item = MagicMock()
        mock_item.EntryID = "AAMk-t24-display"
        mock_app = MagicMock()
        mock_app.CreateItem.return_value = mock_item
        fake_win32_client = types.SimpleNamespace(Dispatch=lambda name: mock_app)
        monkeypatch.setitem(sys.modules, "win32com", types.SimpleNamespace(client=fake_win32_client))
        monkeypatch.setitem(sys.modules, "win32com.client", fake_win32_client)

        opened = tc.post(
            f"/api/v1/jobs/{job_id}/create-outlook-draft",
            headers=headers,
            json={"to_addr": "hr@orbitdata.in"},
        )
        assert opened.status_code == 200
        body = opened.json()
        assert body["status"] == "Draft_Popup_Opened"
        assert body["opened_in_outlook"] is True
        assert body["to_addr"] == "hr@orbitdata.in"
        assert body["subject"] == "Application for Data Analytics Manager - Shashank Abhishek"
        assert len(body["attachments"]) == 2
        mock_item.Save.assert_called_once()
        mock_item.Display.assert_called_once()
        mock_item.Send.assert_not_called()

        # 3. Verify Job list reflects Draft_Popup_Opened, and Discard resets cleanly
        listed_after = tc.get("/api/v1/jobs", headers=headers).json()["items"]
        assert listed_after[0]["workflow_stage"] == "Draft_Popup_Opened"

        # 4. Verify Outlook health endpoint reports MAPI inbox stats cleanly
        mock_ns = MagicMock()
        mock_ns.CurrentUser.Name = "shashank@outlook.com"
        mock_inbox = MagicMock()
        mock_inbox.Items.Count = 42
        mock_ns.GetDefaultFolder.return_value = mock_inbox
        mock_app.GetNamespace.return_value = mock_ns

        health = tc.get("/api/v1/emails/outlook/health", headers=headers)
        assert health.status_code == 200
        hdata = health.json()
        assert hdata["status"] == "healthy" and hdata["inbox_count"] == 42

        discarded = tc.post(f"/api/v1/jobs/{job_id}/discard-draft", headers=headers)
        assert discarded.status_code == 200 and discarded.json()["status"] == "Ready_For_Draft"

        # 5. Simulate non-Windows Cloud Run environment -> returns 200 with downloadable .eml draft
        import app.api.jobs as jobs_api_mod

        monkeypatch.setattr(jobs_api_mod.sys, "platform", "linux")
        monkeypatch.setattr(
            jobs_api_mod,
            "create_outlook_draft",
            lambda **kwargs: jobs_api_mod.MailDispatchResult(
                success=False,
                provider="outlook_com",
                error="Outlook COM automation requires Windows desktop Microsoft Outlook (pywin32).",
            ),
        )
        cloud_draft = tc.post(
            f"/api/v1/jobs/{job_id}/create-outlook-draft",
            headers=headers,
            json={"to_addr": "hr@orbitdata.in"},
        )
        assert cloud_draft.status_code == 200
        cdata = cloud_draft.json()
        assert cdata["opened_in_outlook"] is False
        assert cdata["provider"] == "eml_draft"
        assert cdata["eml_path"] and Path(cdata["eml_path"]).is_file()
