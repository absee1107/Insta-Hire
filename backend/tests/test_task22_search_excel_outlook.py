"""Tests for Task 22: Universal Data/Analytics Search, Date-Wise Master Excel, Compliant Email Discovery & Outlook Drafts."""

from __future__ import annotations

import builtins
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
from openpyxl import load_workbook
from pydantic import SecretStr

from app.agent.tools.excel import sync_to_excel
from app.agent.tools.mail import (
    OutlookComProvider,
    check_outlook_sent_items,
    create_outlook_draft,
    initialize_outlook,
    open_outlook_draft,
)
from app.agent.tools.search import (
    BuiltinPublicSearchProvider,
    JobSearchHit,
    build_query_matrix,
)
from app.config import Settings
from app.db import Base
from app.main import create_app
from app.models import (
    Application,
    ApplicationStatus,
    ChangedBy,
    Company,
    Contact,
    ConfidenceLevel,
    Document,
    DocumentKind,
    Email,
    EmailDirection,
    EmailKind,
    EmailStatus,
    Job,
    JobScore,
    JobStatus,
    ScoreDecision,
)
from app.repositories import change_context
from app.services.contact_discovery import find_recruiter_email
from app.services.job_ingestion import is_within_recency


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        app_env="test",
        api_key=SecretStr("task22-key"),
        database_url=f"sqlite:///{(tmp_path / 'task22.db').as_posix()}",
        gemini_api_key=SecretStr(""),
        gemini_model="",
        openrouter_api_key=SecretStr(""),
        mail_provider="outlook",
        data_dir=tmp_path / "data",
        send_mode="DRAFT_ONLY",
    )


def test_task22_expanded_data_analytics_search_and_recency(monkeypatch) -> None:
    queries = build_query_matrix()
    joined = " ".join(q["query"] for q in queries).lower()
    for term in ("data analytics manager", "reporting analyst", "power bi", "sql", "alteryx"):
        assert term in joined

    provider = BuiltinPublicSearchProvider()
    monkeypatch.setattr(
        provider,
        "_fetch_remotive",
        lambda: [
            JobSearchHit("Senior Data Analyst", "Alpha Analytics", "Remote India", "remotive_public", "https://ex/1", posted_at="1 day ago", jd_text="SQL Power BI"),
        ],
    )
    monkeypatch.setattr(
        provider,
        "_fetch_remoteok",
        lambda: [
            JobSearchHit("BI Developer", "Beta Data", "Remote India", "remoteok_data", "https://ex/2", posted_at="today", jd_text="Power BI SQL"),
        ],
    )
    monkeypatch.setattr(
        provider,
        "_fetch_arbeitnow",
        lambda: [
            JobSearchHit("Data & Reporting Lead", "Gamma AI", "Remote India", "arbeitnow_public", "https://ex/3", posted_at="2 days ago", jd_text="Alteryx SQL"),
        ],
    )
    monkeypatch.setattr(
        provider,
        "_fetch_jobicy",
        lambda: [
            JobSearchHit("Power BI Developer", "Delta BI", "Remote India", "jobicy_data", "https://ex/4", posted_at="today", jd_text="Power BI DAX"),
        ],
    )
    monkeypatch.setattr(
        provider,
        "_fetch_indeed_rss",
        lambda q, loc: [
            JobSearchHit("Data Analytics Manager", "Epsilon Tech", "Bengaluru", "indeed_rss", "https://ex/5", posted_at="today", jd_text="Tableau SQL"),
        ],
    )

    attempts = provider.search_multi_source_audited(
        "Data Analytics Power BI SQL",
        "Data Analytics",
        "India",
        recency_days=3,
        sources_enabled=["remotive_public", "remoteok_data", "arbeitnow_public", "jobicy_data", "indeed_rss"],
    )
    sources_with_hits = {a.source for a in attempts if a.hits}
    assert len(sources_with_hits) == 5

    old_hit = JobSearchHit("BI Lead", "OldCo", "Pune", "indeed_rss", "https://ex/old", posted_at="21 days ago")
    fresh_hit = JobSearchHit("BI Lead", "NewCo", "Pune", "indeed_rss", "https://ex/new", posted_at="2 days ago")
    assert is_within_recency(old_hit, recency_days=7) is False
    assert is_within_recency(fresh_hit, recency_days=3) is True


def test_task22_compliant_email_discovery_no_guessing() -> None:
    direct = find_recruiter_email(
        jd_text="Contact Priya Sharma at priya.sharma@dataco.in for BI Lead.",
        company_domain="dataco.in",
        job_url="https://dataco.in/jobs/1",
        fetch_company_site=False,
    )
    assert direct.email == "priya.sharma@dataco.in"
    assert direct.confidence == ConfidenceLevel.HIGH
    assert direct.status == "FOUND"

    # Recruiter name given without published email -> MUST NOT guess firstname.lastname@domain
    missing = find_recruiter_email(
        jd_text="Contact Jane Doe for Data Analytics Manager role.",
        company_domain="secretcorp.in",
        job_url="https://secretcorp.in/jobs/2",
        fetch_company_site=False,
    )
    assert missing.email is None
    assert missing.confidence == ConfidenceLevel.NONE
    assert missing.status == "Needs_Manual_Review_Email"


def test_task22_outlook_com_draft_only_and_fallback(monkeypatch, tmp_path: Path) -> None:
    # 1. Mock win32com.client -> Draft saved ONLY, Send never called
    mock_item = MagicMock()
    mock_item.EntryID = "AAMk-mock-entry-123"
    mock_item.Subject = "Application for Senior Data Analyst - Shashank"

    mock_drafts_folder = MagicMock()
    mock_drafts_folder.Items = [mock_item]
    mock_sent_folder = MagicMock()
    mock_sent_item = MagicMock()
    mock_sent_item.Subject = "Application for Senior Data Analyst - Shashank"
    mock_sent_item.To = "hr@apex.in"
    mock_sent_item.SentOn = "2026-12-12"
    mock_sent_folder.Items = MagicMock(__iter__=lambda self: iter([mock_sent_item]))

    mock_account = MagicMock()
    mock_account.SmtpAddress = "shashank@outlook.com"
    mock_accounts = MagicMock()
    mock_accounts.Count = 1
    mock_accounts.Item.return_value = mock_account

    mock_session = MagicMock()
    mock_session.Accounts = mock_accounts
    mock_session.GetItemFromID.return_value = mock_item
    mock_session.GetDefaultFolder.side_effect = lambda folder_id: (
        mock_drafts_folder if folder_id == 16 else mock_sent_folder
    )

    mock_app = MagicMock()
    mock_app.Session = mock_session
    mock_app.CreateItem.return_value = mock_item

    fake_win32_client = types.SimpleNamespace(Dispatch=lambda name: mock_app)
    fake_win32 = types.SimpleNamespace(client=fake_win32_client)
    monkeypatch.setitem(sys.modules, "win32com", fake_win32)
    monkeypatch.setitem(sys.modules, "win32com.client", fake_win32_client)

    info = initialize_outlook()
    assert info["available"] is True and info["account"] == "shashank@outlook.com"

    att1 = tmp_path / "Resume.docx"
    att1.write_bytes(b"docx")
    res = create_outlook_draft("hr@apex.in", mock_item.Subject, "Dear Team,\n\nAttached.", [att1])
    assert res.success is True and res.message_id == "AAMk-mock-entry-123"
    mock_item.Save.assert_called_once()
    mock_item.Send.assert_not_called()
    mock_item.Attachments.Add.assert_called_once()

    assert open_outlook_draft(entry_id="AAMk-mock-entry-123")["opened"] is True
    mock_item.Display.assert_called_once()
    assert len(check_outlook_sent_items("Senior Data Analyst")) == 1

    # 2. Simulate missing win32com -> graceful fallback without crash
    orig_import = builtins.__import__

    def _no_win32(name, *args, **kwargs):
        if name.startswith("win32com"):
            raise ImportError("no win32com")
        return orig_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _no_win32)
    monkeypatch.delitem(sys.modules, "win32com.client", raising=False)
    monkeypatch.delitem(sys.modules, "win32com", raising=False)

    provider = OutlookComProvider()
    assert provider.verify_access() is False
    fallback_res = provider.create_draft("hr@apex.in", "me@in", "Subj", "Body", [])
    assert fallback_res.success is True and fallback_res.provider == "outlook_local_fallback"


def test_task22_master_excel_sync_and_api_workflow(tmp_path: Path, monkeypatch) -> None:
    cfg = _settings(tmp_path)
    app = create_app(settings=cfg)
    Base.metadata.create_all(app.state.engine)
    headers = {"X-API-Key": "task22-key"}

    with app.state.session_factory() as db:
        comp = Company(name="DataPulse India", domain="datapulse.in", website="https://datapulse.in")
        db.add(comp)
        db.flush()

        contact = Contact(
            company_id=comp.id,
            name="Ritu",
            title="HR",
            email="ritu@datapulse.in",
            confidence=ConfidenceLevel.HIGH,
        )
        db.add(contact)
        db.flush()

        j1 = Job(
            company_id=comp.id,
            source_portal="indeed_rss",
            source_job_id="dp-1",
            title="Senior Data Analyst",
            location="Bengaluru",
            url="https://datapulse.in/j1",
            jd_text="SQL Power BI",
            jd_hash="h1",
            dedupe_key="d1",
            status=JobStatus.SHORTLISTED,
        )
        j2 = Job(
            company_id=comp.id,
            source_portal="remotive_public",
            source_job_id="dp-2",
            title="BI Manager",
            location="Remote India",
            url="https://datapulse.in/j2",
            jd_text="No email",
            jd_hash="h2",
            dedupe_key="d2",
            status=JobStatus.SHORTLISTED,
        )
        db.add_all([j1, j2])
        db.flush()

        db.add_all([
            JobScore(job_id=j1.id, total=85, decision=ScoreDecision.APPLY),
            JobScore(job_id=j2.id, total=80, decision=ScoreDecision.APPLY),
        ])

        a1 = Application(job_id=j1.id, contact_id=contact.id, status=ApplicationStatus.DRAFTED)
        a2 = Application(job_id=j2.id, contact_id=None, status=ApplicationStatus.CLOSED)
        db.add_all([a1, a2])
        db.flush()

        resume_f = tmp_path / "r.docx"
        resume_f.write_bytes(b"r")
        db.add(Document(application_id=a1.id, kind=DocumentKind.RESUME_DOCX, file_path=str(resume_f), sha256="s1"))
        db.add(
            Email(
                application_id=a1.id,
                direction=EmailDirection.OUT,
                kind=EmailKind.APPLICATION,
                to_addr="ritu@datapulse.in",
                subject="Application for Senior Data Analyst - Shashank",
                body="Dear Ritu",
                attachments_json=[str(resume_f)],
                status=EmailStatus.DRAFT,
            )
        )
        with change_context(db, changed_by=ChangedBy.JOBPILOT, reason="Initial seed"):
            a1.remarks = "Draft prepared"
        db.commit()

        # First Excel sync
        master = sync_to_excel(db, cfg.data_dir)
        assert master.exists() and master.name == "Job_Master_Tracker.xlsx"
        wb = load_workbook(master)
        assert set(wb.sheetnames) == {"Summary", "Active_Applications", "Archive", "History_Log"}
        assert wb["Active_Applications"].max_row == 2  # header + a1
        assert wb["Archive"].max_row == 2  # header + a2 CLOSED
        first_hist_count = wb["History_Log"].max_row
        wb.close()

        # Locked file PermissionError fallback
        orig_save = load_workbook

        def _fake_lock(self, filename, *args, **kwargs):
            if Path(filename).name == "Job_Master_Tracker.xlsx":
                raise PermissionError("Locked by Excel")
            return orig_save if False else type(self).save(self, filename)

        from openpyxl.workbook.workbook import Workbook

        real_save = Workbook.save

        def _save_locked(self, filename):
            if Path(filename).name == "Job_Master_Tracker.xlsx":
                raise PermissionError("Locked")
            return real_save(self, filename)

        monkeypatch.setattr(Workbook, "save", _save_locked)
        fallback_path = sync_to_excel(db, cfg.data_dir)
        assert "Job_Master_Tracker_" in fallback_path.name and fallback_path.exists()
        monkeypatch.setattr(Workbook, "save", real_save)
        assert first_hist_count >= 1

    fake_win32_client = types.SimpleNamespace(Dispatch=lambda name: MagicMock())
    monkeypatch.setitem(sys.modules, "win32com", types.SimpleNamespace(client=fake_win32_client))
    monkeypatch.setitem(sys.modules, "win32com.client", fake_win32_client)

    with TestClient(app) as tc:
        apps_resp = tc.get("/api/v1/applications", headers=headers)
        assert apps_resp.status_code == 200
        stages = {item["job_title"]: item["workflow_stage"] for item in apps_resp.json()["items"]}
        assert stages["Senior Data Analyst"] == "Draft Ready in Outlook"
        assert stages["BI Manager"] == "Needs HR Email"

        a1_id = next(i["id"] for i in apps_resp.json()["items"] if i["job_title"] == "Senior Data Analyst")
        assert tc.get("/api/v1/emails/outlook/status", headers=headers).status_code == 200
        assert tc.post(f"/api/v1/applications/{a1_id}/create-outlook-draft", headers=headers).status_code == 200
        marked = tc.post(f"/api/v1/applications/{a1_id}/mark-sent", headers=headers)
        assert marked.status_code == 200 and marked.json()["workflow_stage"] == "Sent"
        assert tc.get("/api/v1/exports/master-tracker.xlsx", headers=headers).status_code == 200
