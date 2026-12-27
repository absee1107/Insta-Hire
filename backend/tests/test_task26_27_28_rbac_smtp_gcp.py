"""Tests for Tasks 26, 27, and 28: Profile RBAC Ownership, Direct SMTP Safeguards, & GCP Cloud Deploy."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.agent.tools.mail import MailDispatchResult, is_allowed_smtp_recipient
from app.config import Settings
from app.db import Base
from app.main import create_app
from app.models import CandidateProfile, Company, Job, JobScore, JobStatus, ScoreDecision, SuppressedAddress
from app.services.gcp_deploy import CLOUDDEPLOY_BASE_URL, REQUIRED_EXECUTION_ROLES, REQUIRED_GCP_APIS, CloudDeployConfig

SAMPLE_RESUME = """Shashank Abhishek
shashank@example.in | +91 98765 43210 | https://linkedin.com/in/shashank

Summary
12+ years leading GenAI, Azure, GCP, Databricks, SAS, SQL, Power BI, and Alteryx initiatives.

Experience
Principal Data & GenAI Architect | EnterpriseAI | Bengaluru | Jan 2021 - Present
- Leading 2 projects on Azure OpenAI and Databricks cutting SLA by 40%.
"""


def test_task26_profile_rbac_ownership_and_whitelist(tmp_path: Path) -> None:
    cfg = Settings(
        _env_file=None,
        app_env="test",
        api_key=SecretStr("t26-key"),
        database_url=f"sqlite:///{(tmp_path / 't26.db').as_posix()}",
        gemini_api_key=SecretStr(""),
        gemini_model="",
        openrouter_api_key=SecretStr(""),
        data_dir=tmp_path / "data",
    )
    app = create_app(settings=cfg)
    Base.metadata.create_all(app.state.engine)
    with app.state.session_factory() as db:
        db.add(CandidateProfile(user_id="user-a", role="candidate", full_name="User A", email="a@example.in"))
        db.add(CandidateProfile(user_id="user-b", role="candidate", full_name="User B", email="b@example.in"))
        db.add(CandidateProfile(user_id="admin-1", role="admin", full_name="Admin User", email="admin@example.in"))
        db.commit()

    with TestClient(app) as tc:
        headers_a = {"X-API-Key": "t26-key", "X-User-Id": "user-a"}
        headers_admin = {"X-API-Key": "t26-key", "X-User-Id": "admin-1"}

        # Own profile returns can_edit=True
        own = tc.get("/api/v1/settings", headers=headers_a)
        assert own.status_code == 200
        assert own.json()["can_edit"] is True
        assert own.json()["user_id"] == "user-a"
        assert own.json()["role"] == "candidate"

        # Non-admin cannot view or edit user-b profile
        cross_read = tc.get("/api/v1/settings/profiles/user-b", headers=headers_a)
        assert cross_read.status_code == 403
        cross_write = tc.put(
            "/api/v1/settings/profiles/user-b",
            headers=headers_a,
            json={"profile": {"full_name": "Hacked"}},
        )
        assert cross_write.status_code == 403

        # Attempt to escalate privilege or mutate protected RBAC fields is rejected (403)
        esc1 = tc.put(
            "/api/v1/settings",
            headers=headers_a,
            json={"role": "admin"},
        )
        assert esc1.status_code == 403
        esc2 = tc.put(
            "/api/v1/settings",
            headers=headers_a,
            json={"profile": {"full_name": "User A", "permissions": ["*"]}},
        )
        assert esc2.status_code == 403
        esc3 = tc.put(
            "/api/v1/settings",
            headers=headers_a,
            json={"profile": {"full_name": "User A", "user_id": "admin-1"}},
        )
        assert esc3.status_code == 403

        # Whitelist rejects non-whitelisted profile attribute
        bad_field = tc.put(
            "/api/v1/settings",
            headers=headers_a,
            json={"profile": {"full_name": "User A", "secret_token": "abc"}},
        )
        assert bad_field.status_code == 422

        # Valid self-edit succeeds
        ok_edit = tc.put(
            "/api/v1/settings",
            headers=headers_a,
            json={"profile": {"full_name": "User A Updated", "phone": "+91 99999 00000", "target_roles": ["GenAI Architect"]}},
        )
        assert ok_edit.status_code == 200
        assert ok_edit.json()["profile"]["full_name"] == "User A Updated"

        # DB-backed admin can access cross-user view
        adm = tc.get("/api/v1/settings/profiles/user-b", headers=headers_admin)
        assert adm.status_code == 200 and adm.json()["can_edit"] is True


def test_task27_smtp_direct_send_and_safeguards(tmp_path: Path) -> None:
    assert is_allowed_smtp_recipient("hr@acmecorp.in", source_type="jd")[0] is True
    assert is_allowed_smtp_recipient("random@gmail.com", source_type="")[0] is False
    assert is_allowed_smtp_recipient("bounced@acmecorp.in", source_type="jd", is_valid=False)[0] is False

    cfg = Settings(
        _env_file=None,
        app_env="test",
        api_key=SecretStr("t27-key"),
        database_url=f"sqlite:///{(tmp_path / 't27.db').as_posix()}",
        gemini_api_key=SecretStr(""),
        gemini_model="",
        openrouter_api_key=SecretStr(""),
        data_dir=tmp_path / "data",
        smtp_host="smtp.office365.com",
        smtp_port=587,
        smtp_user="sender@outlook.com",
        smtp_pass=SecretStr("app-pass"),
        max_emails_per_day=1,
    )
    app = create_app(settings=cfg)
    Base.metadata.create_all(app.state.engine)
    headers = {"X-API-Key": "t27-key"}

    with TestClient(app) as tc:
        tc.post(
            "/api/v1/resumes",
            headers=headers,
            files={"file": ("resume.txt", SAMPLE_RESUME.encode("utf-8"), "text/plain")},
        )
        with app.state.session_factory() as db:
            db.add(CandidateProfile(full_name="Shashank Abhishek", email="sender@outlook.com"))
            comp = Company(name="AcmeData India", domain="acmedata.in")
            db.add(comp)
            db.flush()
            j1 = Job(
                company_id=comp.id,
                source_portal="google_jobs",
                source_job_id="acme-1",
                url="https://acmedata.in/j1",
                title="Data Analytics Manager",
                location="Bengaluru",
                jd_text="Need Power BI, SQL, Databricks. Contact hr@acmedata.in.",
                jd_hash="acme-h1",
                dedupe_key="acme-d1",
                status=JobStatus.SHORTLISTED,
            )
            j2 = Job(
                company_id=comp.id,
                source_portal="google_jobs",
                source_job_id="acme-2",
                url="https://acmedata.in/j2",
                title="GenAI Solution Architect",
                location="Hyderabad",
                jd_text="Need GenAI, Azure OpenAI, Databricks. Contact careers@acmedata.in.",
                jd_hash="acme-h2",
                dedupe_key="acme-d2",
                status=JobStatus.SHORTLISTED,
            )
            db.add_all([j1, j2])
            db.flush()
            db.add_all([
                JobScore(job_id=j1.id, total=90, matched_json=["Power BI", "SQL"], decision=ScoreDecision.APPLY),
                JobScore(job_id=j2.id, total=88, matched_json=["GenAI", "Azure"], decision=ScoreDecision.APPLY),
            ])
            db.add(SuppressedAddress(email="blocked@acmedata.in", reason="bounce", source="test"))
            db.commit()
            j1_id, j2_id = j1.id, j2.id

        # 1. Requires confirm_send=True
        unconfirmed = tc.post(f"/api/v1/jobs/{j1_id}/send-smtp", headers=headers, json={"confirm_send": False})
        assert unconfirmed.status_code == 400 and unconfirmed.json()["code"] == "CONFIRMATION_REQUIRED"

        # 2. Blocks suppressed recipient
        suppressed = tc.post(
            f"/api/v1/jobs/{j1_id}/send-smtp",
            headers=headers,
            json={"confirm_send": True, "to_addr": "blocked@acmedata.in"},
        )
        assert suppressed.status_code == 400 and suppressed.json()["code"] == "SUPPRESSED_RECIPIENT"

        # 3. Direct SMTP send via fastapi-mail succeeds & attaches DOCX files
        mock_send = AsyncMock(return_value=MailDispatchResult(success=True, provider="fastapi_mail_smtp", message_id="smtp-ok"))
        with patch("app.api.jobs.send_smtp_via_fastapi_mail", mock_send):
            sent = tc.post(
                f"/api/v1/jobs/{j1_id}/send-smtp",
                headers=headers,
                json={"confirm_send": True, "to_addr": "hr@acmedata.in"},
            )
        assert sent.status_code == 200
        body = sent.json()
        assert body["status"] == "Sent"
        assert len(body["attachments"]) == 2
        mock_send.assert_awaited_once()

        # 4. Daily send cap (max_emails_per_day=1) rejects 2nd send cleanly with 429
        capped = tc.post(
            f"/api/v1/jobs/{j2_id}/send-smtp",
            headers=headers,
            json={"confirm_send": True, "to_addr": "careers@acmedata.in"},
        )
        assert capped.status_code == 429 and capped.json()["code"] == "DAILY_SEND_CAP_REACHED"


def test_task28_gcp_cloud_deploy_config_and_endpoints(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[2]
    assert (repo_root / "deploy" / "clouddeploy.yaml").exists()
    assert (repo_root / "deploy" / "skaffold.yaml").exists()
    assert (repo_root / "deploy" / "cloudbuild.yaml").exists()
    assert "project-5a8ddd45-8003-48cf-807" in (repo_root / "deploy" / "clouddeploy.yaml").read_text(encoding="utf-8")

    cfg = Settings(
        _env_file=None,
        app_env="test",
        api_key=SecretStr("t28-key"),
        database_url=f"sqlite:///{(tmp_path / 't28.db').as_posix()}",
        gemini_api_key=SecretStr(""),
        gemini_model="",
        openrouter_api_key=SecretStr(""),
        data_dir=tmp_path / "data",
    )
    app = create_app(settings=cfg)
    Base.metadata.create_all(app.state.engine)
    headers = {"X-API-Key": "t28-key"}

    cd_cfg = CloudDeployConfig(project_id="project-5a8ddd45-8003-48cf-807", project_number="650717918111")
    assert len(REQUIRED_GCP_APIS) == 5
    assert "roles/clouddeploy.jobRunner" in REQUIRED_EXECUTION_ROLES
    assert cd_cfg.build_delivery_pipeline_payload()["serialPipeline"]["stages"][0]["targetId"] == "dev-env"

    with TestClient(app) as tc:
        res = tc.get("/api/v1/deploy/gcp-config", headers=headers)
        assert res.status_code == 200
        d = res.json()
        assert d["project_id"] == "project-5a8ddd45-8003-48cf-807"
        assert d["project_number"] == "650717918111"
        assert d["endpoints"]["clouddeploy_base"] == CLOUDDEPLOY_BASE_URL
