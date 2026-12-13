"""Tests for Task 23: HTML Sanitization, Strict Role Filtering (Camunda Test), & Complete Drafts."""

from __future__ import annotations

import sys
import types
from pathlib import Path
from unittest.mock import MagicMock

from openpyxl import load_workbook
from pydantic import SecretStr

from app.agent.orchestrator import execute_daily_run
from app.agent.tools.fetch import FetchedJobPage, WebFetcher, parse_jd, sanitize_html_text
from app.agent.tools.mail import OutlookComProvider
from app.agent.tools.search import FixtureSearchProvider, JobSearchHit
from app.config import Settings
from app.db import Base
from app.main import create_app
from app.models import Application, CandidateProfile, JobScore, ScoreDecision
from app.services.llm_client import GeminiClient
from app.services.resume_parser import parse_resume_to_ledger
from app.services.scoring import score_job_against_ledger

CAMUNDA_RAW_HTML = """
<p style="min-height:1.5em"><strong>About Camunda:</strong></p>
<p style="min-height:1.5em">We build enterprise orchestration &amp; Agentic AI process automation.</p>
<script>console.log("tracking");</script>
<style>.hidden{display:none;}</style>
<ul>
  <li>Lead enterprise Sales quota across EMEA territories</li>
  <li>Executive forecasting and contract negotiation</li>
</ul>
<p>Please apply via our ATS link only. Beware of recruitment scams.</p>
"""

DATA_MANAGER_HTML = """
<p style="min-height:1.5em"><strong>Role: Data Analytics Manager (India Remote)</strong></p>
<ul>
  <li>Own Power BI, SQL, Alteryx, SAS, and Databricks reporting pipelines</li>
  <li>Drive Agentic AI and GenAI analytics workflows with 10+ years leadership experience</li>
</ul>
"""

SAMPLE_RESUME = """Shashank Abhishek
shashank@example.in | +91 98765 43210 | https://linkedin.com/in/shashank

Summary
12+ years delivering GenAI, Databricks, Azure, GCP, SAS, SQL, Power BI, and Alteryx analytics solutions.

Experience
Lead Data & GenAI Architect | EnterpriseCo | Bengaluru | Jan 2021 - Present
- Leading 2 concurrent GenAI and analytics projects on Azure OpenAI and Databricks reducing report SLA by 40%.
- Built executive Power BI, SQL, and Alteryx pipelines for 500 business users.
"""


def test_task23_html_sanitization_and_parse_jd() -> None:
    clean = sanitize_html_text(CAMUNDA_RAW_HTML)
    assert "<p" not in clean
    assert "min-height" not in clean
    assert "<strong>" not in clean
    assert "tracking" not in clean
    assert "- Lead enterprise Sales quota" in clean

    parsed = parse_jd(
        CAMUNDA_RAW_HTML,
        company="Camunda",
        role="Director of Sales",
        location="Remote India",
        url="https://camunda.com/careers/sales",
    )
    assert parsed["company"] == "Camunda"
    assert parsed["role"] == "Director of Sales"
    assert parsed["application_email"] is None
    assert parsed["email_status"] == "Needs_Manual_Apply_URL"


def test_task23_camunda_sales_rejection_and_complete_outlook_draft(tmp_path: Path, monkeypatch) -> None:
    ledger = parse_resume_to_ledger(SAMPLE_RESUME)

    sales_score = score_job_against_ledger(
        title="Director, Sales - EMEA North",
        company_name="Camunda",
        location="Remote India",
        work_mode="Remote",
        jd_text=sanitize_html_text(CAMUNDA_RAW_HTML),
        ledger=ledger,
    )
    assert sales_score.total == 0
    assert sales_score.decision == ScoreDecision.SKIP
    assert "Role Mismatch" in sales_score.reason

    cfg = Settings(
        _env_file=None,
        app_env="test",
        api_key=SecretStr("t23-key"),
        database_url=f"sqlite:///{(tmp_path / 't23.db').as_posix()}",
        gemini_api_key=SecretStr(""),
        gemini_model="",
        openrouter_api_key=SecretStr(""),
        data_dir=tmp_path / "data",
        send_mode="DRAFT_ONLY",
    )
    app = create_app(settings=cfg)
    Base.metadata.create_all(app.state.engine)

    # Seed resume + profile
    from fastapi.testclient import TestClient

    with TestClient(app) as tc:
        assert (
            tc.post(
                "/api/v1/resumes",
                headers={"X-API-Key": "t23-key"},
                files={"file": ("resume.txt", SAMPLE_RESUME.encode("utf-8"), "text/plain")},
            ).status_code
            == 201
        )

    mock_item = MagicMock()
    mock_item.EntryID = "AAMk-t23-blank-to"
    mock_app = MagicMock()
    mock_app.CreateItem.return_value = mock_item
    fake_win32_client = types.SimpleNamespace(Dispatch=lambda name: mock_app)
    monkeypatch.setitem(sys.modules, "win32com", types.SimpleNamespace(client=fake_win32_client))
    monkeypatch.setitem(sys.modules, "win32com.client", fake_win32_client)

    class _OfflineFetcher(WebFetcher):
        def fetch_jd(self, url: str, fallback_text: str = "") -> FetchedJobPage:
            clean = sanitize_html_text(fallback_text)
            return FetchedJobPage(url=url, jd_text=clean)

    hits = [
        JobSearchHit(
            title="Director of Sales",
            company="Camunda",
            location="Remote India",
            work_mode="Remote",
            source_portal="arbeitnow_public",
            source_job_id="cam-sales-1",
            url="https://camunda.example/sales",
            jd_text=CAMUNDA_RAW_HTML,
        ),
        JobSearchHit(
            title="Data Analytics Manager",
            company="Analytica India",
            location="Bengaluru",
            work_mode="Hybrid",
            source_portal="google_jobs",
            source_job_id="da-mgr-1",
            url="https://analytica.example/mgr",
            jd_text=DATA_MANAGER_HTML,
        ),
    ]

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
        db.commit()

        run = execute_daily_run(
            db=db,
            settings=cfg,
            send_mode_override="DRAFT_ONLY",
            search_provider=FixtureSearchProvider(hits),
            mail_provider=OutlookComProvider(),
            fetcher=_OfflineFetcher(),
            gemini=GeminiClient(api_key="", model=""),
        )
        assert run.status == "COMPLETED"
        assert run.counts_json["shortlisted"] == 1
        assert run.counts_json["drafts"] == 1

        # Verify Outlook Draft was saved (never sent), even with blank To, and attached Resume+Cover+JD
        mock_item.Save.assert_called_once()
        mock_item.Send.assert_not_called()
        assert mock_item.Attachments.Add.call_count >= 3

        # Verify Agentic AI truthful adjacency in tailored resume summary
        app_row = db.query(Application).first()
        assert app_row is not None
        assert "agentic" in (app_row.tailoring_diff_json or {}).get("summary_rewrite", {}).get("after", "").lower()

        # Verify Camunda Director of Sales logged as Skipped Role Mismatch in Archive sheet
        master_wb = load_workbook(cfg.data_dir / "Applications" / "Job_Master_Tracker.xlsx")
        archive_rows = list(master_wb["Archive"].iter_rows(min_row=2, values_only=True))
        assert any(
            row[1] == "Camunda" and row[2] == "Director of Sales" and "Role Mismatch" in str(row[11])
            for row in archive_rows
        )
        master_wb.close()

        # Verify skipped score is 0
        cam_score = db.query(JobScore).filter(JobScore.decision == ScoreDecision.SKIP).first()
        assert cam_score is not None and cam_score.total == 0
