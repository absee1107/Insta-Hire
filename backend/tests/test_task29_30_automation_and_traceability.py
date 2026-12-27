from __future__ import annotations

import base64
from email import message_from_bytes
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.agent.tools.mail import GmailEmailProvider
from app.config import Settings
from app.db import Base
from app.main import create_app
from app.models import (
    Application,
    Company,
    ConfidenceLevel,
    Contact,
    Email,
    EmailDirection,
    EmailKind,
    Job,
    JobStatus,
)


def _test_app(tmp_path: Path):
    settings = Settings(
        _env_file=None,
        app_env="test",
        api_key=SecretStr("automation-key"),
        database_url=f"sqlite:///{(tmp_path / 'automation.db').as_posix()}",
        gemini_api_key=SecretStr(""),
        gemini_model="",
        openrouter_api_key=SecretStr(""),
        data_dir=tmp_path / "data",
    )
    app = create_app(settings=settings)
    Base.metadata.create_all(app.state.engine)
    return app


def test_task29_scheduler_approval_pause_resume_and_schedule(tmp_path: Path) -> None:
    app = _test_app(tmp_path)
    headers = {"X-API-Key": "automation-key"}
    with TestClient(app) as client:
        initial = client.get("/api/v1/automation", headers=headers)
        assert initial.status_code == 200
        assert initial.json()["scheduler_state"] == "PAUSED"
        assert initial.json()["approved"] is False

        rejected_resume = client.post("/api/v1/automation/resume", headers=headers)
        assert rejected_resume.status_code == 409

        invalid_schedule = client.put(
            "/api/v1/automation/schedule",
            headers=headers,
            json={"schedule_cron": "not a cron"},
        )
        assert invalid_schedule.status_code == 422

        saved = client.put(
            "/api/v1/automation/schedule",
            headers=headers,
            json={"schedule_cron": "15 9 * * *"},
        )
        assert saved.status_code == 200
        assert saved.json()["schedule_cron"] == "15 9 * * *"

        with (
            patch(
                "app.api.automation.ensure_paused_job",
                return_value={"state": "PAUSED"},
            ) as create,
            patch("app.api.automation.resume_job", return_value={"state": "ENABLED"}) as resume,
            patch("app.api.automation.read_job", return_value={"state": "ENABLED"}),
        ):
            activated = client.post("/api/v1/automation/activate", headers=headers)
        assert activated.status_code == 200
        assert activated.json()["active"] is True
        create.assert_called_once()
        resume.assert_called_once()

        with patch("app.api.automation.pause_job", return_value={"state": "PAUSED"}):
            paused = client.post("/api/v1/automation/pause", headers=headers)
        assert paused.status_code == 200
        assert paused.json()["active"] is False

        with patch("app.api.automation.resume_job", return_value={"state": "ENABLED"}):
            resumed = client.post("/api/v1/automation/resume", headers=headers)
        assert resumed.status_code == 200
        assert resumed.json()["active"] is True


def test_task30_job_api_includes_per_job_email_source_and_email_preview(tmp_path: Path) -> None:
    app = _test_app(tmp_path)
    with app.state.session_factory() as db:
        company = Company(name="Traceable Co", domain="traceable.example")
        db.add(company)
        db.flush()
        job = Job(
            source_portal="company_careers",
            source_job_id="trace-1",
            url="https://traceable.example/jobs/1",
            company_id=company.id,
            title="Analytics Lead",
            posted_at="2026-12-10",
            jd_text="Contact careers@traceable.example",
            jd_hash="trace-jd-hash",
            dedupe_key="trace-dedupe-key",
            status=JobStatus.SHORTLISTED,
        )
        db.add(job)
        db.flush()
        contact = Contact(
            company_id=company.id,
            email="careers@traceable.example",
            source_url="https://traceable.example/careers",
            source_type="company_site",
            confidence=ConfidenceLevel.HIGH,
        )
        db.add(contact)
        db.flush()
        second_job = Job(
            source_portal="naukri",
            source_job_id="trace-2",
            url="https://traceable.example/jobs/2",
            company_id=company.id,
            title="Data Platform Manager",
            jd_text="",
            jd_hash="trace-jd-hash-2",
            dedupe_key="trace-dedupe-key-2",
        )
        db.add(second_job)
        db.flush()
        application = Application(
            job_id=job.id,
            contact_id=contact.id,
            email_source="company_site",
            source_email_url="https://traceable.example/careers",
            email_confidence=ConfidenceLevel.HIGH,
        )
        db.add(application)
        db.add(
            Application(
                job_id=second_job.id,
                contact_id=contact.id,
                email_source="jd",
                source_email_url=second_job.url,
                email_confidence=ConfidenceLevel.HIGH,
            )
        )
        db.flush()
        db.add(
            Email(
                application_id=application.id,
                direction=EmailDirection.OUT,
                kind=EmailKind.APPLICATION,
                to_addr="careers@traceable.example",
                subject="Application for Analytics Lead",
                body="Hello hiring team.",
                attachments_json=["Applications/Traceable/Resume.docx", "Cover.docx"],
            )
        )
        db.commit()

    headers = {"X-API-Key": "automation-key"}
    with TestClient(app) as client:
        jobs = client.get("/api/v1/jobs", headers=headers)
        assert jobs.status_code == 200
        item = next(row for row in jobs.json()["items"] if row["title"] == "Analytics Lead")
        assert item["source_job_url"] == "https://traceable.example/jobs/1"
        assert item["source_job_date"] == "2026-12-10"
        assert item["email_source"] == "career_page"
        assert item["source_email_url"] == "https://traceable.example/careers"
        assert item["email_confidence"] == "HIGH"
        assert item["email_discovery_status"] == "FOUND"
        second = next(
            row for row in jobs.json()["items"] if row["title"] == "Data Platform Manager"
        )
        assert second["email_source"] == "JD"
        assert second["source_email_url"] == "https://traceable.example/jobs/2"

        preview = client.get("/api/v1/automation", headers=headers)
        assert preview.status_code == 200
        assert preview.json()["email_preview"] == {
            "job_title": "Analytics Lead",
            "company_name": "Traceable Co",
            "recipient": "careers@traceable.example",
            "subject": "Application for Analytics Lead",
            "body": "Hello hiring team.",
            "attachments": ["Resume.docx", "Cover.docx"],
            "status": "DRAFT",
        }


def test_task29_gmail_send_includes_resume_and_cover_attachments(tmp_path: Path) -> None:
    resume = tmp_path / "Resume.docx"
    cover = tmp_path / "Cover.docx"
    resume.write_bytes(b"resume bytes")
    cover.write_bytes(b"cover bytes")

    send_request = Mock()
    send_request.execute.return_value = {"id": "gmail-message"}
    messages = Mock()
    messages.send.return_value = send_request
    users = Mock()
    users.messages.return_value = messages
    service = Mock()
    service.users.return_value = users
    provider = GmailEmailProvider(tmp_path / "token.json")

    with patch.object(provider, "_get_service", return_value=service):
        result = provider.send_email(
            to_addr="hr@example.com",
            from_addr="candidate@example.com",
            subject="Application",
            body="Please find my resume attached.",
            attachments=[resume, cover],
        )

    assert result.success is True
    assert result.message_id == "gmail-message"
    raw_message = messages.send.call_args.kwargs["body"]["raw"]
    parsed = message_from_bytes(base64.urlsafe_b64decode(raw_message))
    assert {part.get_filename() for part in parsed.walk() if part.get_filename()} == {
        "Resume.docx",
        "Cover.docx",
    }


def test_task29_upload_gmail_token_validates_scope_and_enables_automation(tmp_path: Path) -> None:
    import json

    app = _test_app(tmp_path)
    headers = {"X-API-Key": "automation-key"}
    with TestClient(app) as client:
        bad_scope = {
            "token": "ya29.test",
            "refresh_token": "1//test-refresh",
            "client_id": "cid.apps.googleusercontent.com",
            "client_secret": "csec",
            "scopes": ["https://www.googleapis.com/auth/userinfo.email"],
        }
        r_bad = client.post(
            "/api/v1/automation/gmail-token",
            headers=headers,
            files={"file": ("gmail_token.json", json.dumps(bad_scope).encode(), "application/json")},
        )
        assert r_bad.status_code == 400

        good_token = {
            "token": "ya29.test",
            "refresh_token": "1//test-refresh",
            "token_uri": "https://oauth2.googleapis.com/token",
            "client_id": "cid.apps.googleusercontent.com",
            "client_secret": "csec",
            "scopes": ["https://www.googleapis.com/auth/gmail.compose"],
        }
        r_ok = client.post(
            "/api/v1/automation/gmail-token",
            headers=headers,
            files={"file": ("gmail_token.json", json.dumps(good_token).encode(), "application/json")},
        )
        assert r_ok.status_code == 200
        assert r_ok.json()["gmail_configured"] is True

        status_resp = client.get("/api/v1/automation", headers=headers)
        assert status_resp.status_code == 200
        assert status_resp.json()["gmail_configured"] is True


def test_gmail_verify_access_returns_false_when_live_refresh_fails(tmp_path: Path) -> None:
    import json

    tok = tmp_path / "gmail_token.json"
    tok.write_text(
        json.dumps(
            {
                "token": "bad",
                "refresh_token": "1//bad",
                "token_uri": "https://oauth2.googleapis.com/token",
                "client_id": "missing.apps.googleusercontent.com",
                "client_secret": "bad",
                "scopes": ["https://www.googleapis.com/auth/gmail.compose"],
            }
        ),
        encoding="utf-8",
    )
    provider = GmailEmailProvider(tok, verify_refresh=True)
    with patch("google.auth.transport.requests.Request", return_value=object()):
        with patch("google.oauth2.credentials.Credentials.refresh", side_effect=RuntimeError("invalid_client")):
            assert provider.verify_access() is False
