"""Tests for Task 25: Universal Multi-Profile Search, Geo Guardrail, Freelance Bidder, and User Config."""

from __future__ import annotations

import json
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.agent.orchestrator import execute_daily_run
from app.agent.tools.fetch import FetchedJobPage, WebFetcher
from app.agent.tools.mail import OutlookComProvider
from app.agent.tools.search import (
    BuiltinPublicSearchProvider,
    FixtureSearchProvider,
    JobSearchHit,
    build_query_matrix,
)
from app.config import Settings
from app.db import Base
from app.main import create_app
from app.models import (
    CandidateProfile,
    Company,
    ConfidenceLevel,
    FreelanceBid,
    Job,
    JobScore,
    JobStatus,
    ScoreDecision,
)
from app.services.contact_discovery import find_recruiter_email
from app.services.freelance import generate_bid_proposal, parse_freelance_project
from app.services.job_ingestion import filter_hit_reason, is_india_or_global_remote
from app.services.user_config import DEFAULT_ACTIVE_SOURCES, UserSearchConfig

SAMPLE_RESUME = """Shashank Abhishek
shashank@example.in | +91 98765 43210 | https://linkedin.com/in/shashank

Summary
12+ years leading GenAI, Azure, GCP, Databricks, SAS, SQL, Power BI, and Alteryx initiatives.

Experience
Principal Data & GenAI Architect | EnterpriseAI | Bengaluru | Jan 2021 - Present
- Leading 2 projects on Azure OpenAI and Databricks cutting SLA by 40%.
- Built executive Power BI and SQL analytics dashboards across India.
"""


def test_task25_multi_profile_search_and_geo_guardrail() -> None:
    cfg = UserSearchConfig()
    assert len(DEFAULT_ACTIVE_SOURCES) >= 8
    queries = build_query_matrix(
        locations=cfg.locations,
        search_profiles=[p.model_dump() for p in cfg.search_profiles],
    )
    assert len(queries) == 5
    assert any("GenAI" in q["query"] for q in queries)
    assert any("Data Analytics Manager" in q["query"] for q in queries)
    assert any("Freelance Data Consultant" in q["query"] for q in queries)

    # Geo guardrail: India + Global Remote pass; foreign on-site / country-locked remote reject
    assert is_india_or_global_remote("Bengaluru, India", "Hybrid") is True
    assert is_india_or_global_remote("Global Remote", "Remote") is True
    assert is_india_or_global_remote("Worldwide", "Remote") is True
    assert is_india_or_global_remote("London, UK (On-site)", "On-site") is False
    assert is_india_or_global_remote("New York, USA", "Hybrid") is False
    assert is_india_or_global_remote("Remote (US Only)", "Remote") is False

    foreign_hit = JobSearchHit(
        title="Data Analytics Manager",
        company="EuroCorp",
        location="Berlin, Germany (On-site)",
        work_mode="On-site",
        source_portal="linkedin",
        url="https://eurocorp.de/j1",
    )
    assert filter_hit_reason(foreign_hit, allow_global_remote=True) is not None


def test_task25_email_web_search_fallback_and_no_guess() -> None:
    found = find_recruiter_email(
        jd_text="Data Analytics Lead opening. Apply on portal.",
        company_domain="acmeanalytics.in",
        company_name="Acme Analytics India",
        fetch_company_site=False,
        web_search_fn=lambda q: {
            "text": "Public press contact: careers@acmeanalytics.in for talent queries",
            "url": "https://acmeanalytics.in/careers",
        },
        whois_lookup_fn=lambda domain: "",
    )
    assert found.status == "FOUND"
    assert found.email == "careers@acmeanalytics.in"
    assert found.contact is not None
    assert found.contact.source_url == "https://acmeanalytics.in/careers"

    missing = find_recruiter_email(
        jd_text="Apply via ATS only.",
        company_domain="quietfirm.in",
        company_name="QuietFirm",
        fetch_company_site=False,
        web_search_fn=lambda q: "No email published here.",
        whois_lookup_fn=lambda domain: "",
    )
    assert missing.email is None
    assert missing.status == "Needs_Manual_Email"

    whois = find_recruiter_email(
        jd_text="Apply via ATS only.",
        company_domain="quietfirm.in",
        fetch_company_site=False,
        whois_lookup_fn=lambda domain: "Registrant Email: contact@quietfirm.in",
    )
    assert whois.email == "contact@quietfirm.in"
    assert whois.contact is not None
    assert whois.contact.source_type == "whois"
    assert whois.contact.confidence == ConfidenceLevel.LOW
    assert whois.contact.source_url == "https://lookup.icann.org/en/lookup?name=quietfirm.in"


def test_task25_settings_freelance_and_outlook_cc_bcc(tmp_path: Path, monkeypatch) -> None:
    cfg = Settings(
        _env_file=None,
        app_env="test",
        api_key=SecretStr("t25-key"),
        database_url=f"sqlite:///{(tmp_path / 't25.db').as_posix()}",
        gemini_api_key=SecretStr(""),
        gemini_model="",
        openrouter_api_key=SecretStr(""),
        data_dir=tmp_path / "data",
        send_mode="DRAFT_ONLY",
        mail_provider="outlook",
    )
    app = create_app(settings=cfg)
    Base.metadata.create_all(app.state.engine)
    headers = {"X-API-Key": "t25-key"}

    with TestClient(app) as tc:
        assert (
            tc.post(
                "/api/v1/resumes",
                headers=headers,
                files={"file": ("resume.txt", SAMPLE_RESUME.encode("utf-8"), "text/plain")},
            ).status_code
            == 201
        )

        # Update user-customizable settings via API & verify user_config.json sync
        settings_res = tc.get("/api/v1/settings", headers=headers)
        assert settings_res.status_code == 200
        assert len(settings_res.json()["portal_catalog"]) >= 12

        updated_cfg = settings_res.json()["user_config"]
        updated_cfg["daily_limit"] = 18
        updated_cfg["default_cc"] = "cc.lead@example.in"
        updated_cfg["default_bcc"] = "bcc.archive@example.in"
        updated_cfg["cover_letter_template"] = "Dear {salutation},\nApplying for {role} at {company} ({skills}).\n{candidate_name}"
        put_res = tc.put(
            "/api/v1/settings",
            headers=headers,
            json={"user_config": updated_cfg},
        )
        assert put_res.status_code == 200
        assert put_res.json()["user_config"]["default_cc"] == "cc.lead@example.in"
        assert (cfg.data_dir / "user_config.json").exists()
        saved_json = json.loads((cfg.data_dir / "user_config.json").read_text(encoding="utf-8"))
        assert saved_json["daily_limit"] == 18

        # Freelance Bidder endpoint
        bid_res = tc.post(
            "/api/v1/freelance/generate",
            headers=headers,
            json={
                "title": "Build GenAI RAG & Power BI Executive Dashboard",
                "platform": "upwork",
                "budget_text": "USD 2000 - 3000",
                "url": "https://upwork.com/jobs/123",
                "jd_text": "Need Azure OpenAI, Databricks, SQL, and Power BI analytics delivery.",
            },
        )
        assert bid_res.status_code == 200
        bid_data = bid_res.json()
        assert bid_data["platform"] == "upwork"
        assert bid_data["status"] == "DRAFTED"
        assert "Power BI" in bid_data["proposal_text"] or "GenAI" in bid_data["proposal_text"]

        listed_bids = tc.get("/api/v1/freelance", headers=headers)
        assert listed_bids.status_code == 200 and len(listed_bids.json()) == 1

        patched = tc.patch(
            f"/api/v1/freelance/{bid_data['id']}",
            headers=headers,
            json={"status": "SUBMITTED"},
        )
        assert patched.status_code == 200 and patched.json()["status"] == "SUBMITTED"

        # Verify CC/BCC passed into Outlook COM MailItem when drafting
        with app.state.session_factory() as db:
            comp = Company(name="ApexData India", domain="apexdata.in")
            db.add(comp)
            db.flush()
            job = Job(
                company_id=comp.id,
                source_portal="remotive_public",
                source_job_id="apex-1",
                url="https://apexdata.in/jobs/1",
                title="Data Analytics Manager",
                location="Bengaluru",
                jd_text="Need Power BI, SQL, Databricks, GenAI.",
                jd_hash="apex-h1",
                dedupe_key="apex-d1",
                status=JobStatus.SHORTLISTED,
            )
            db.add(job)
            db.flush()
            db.add(JobScore(job_id=job.id, total=90, matched_json=["Power BI", "SQL", "GenAI"], decision=ScoreDecision.APPLY))
            db.commit()
            job_id = job.id

        mock_item = MagicMock()
        mock_item.EntryID = "AAMk-t25-cc-bcc"
        mock_app = MagicMock()
        mock_app.CreateItem.return_value = mock_item
        fake_win32_client = types.SimpleNamespace(Dispatch=lambda name: mock_app)
        monkeypatch.setitem(sys.modules, "win32com", types.SimpleNamespace(client=fake_win32_client))
        monkeypatch.setitem(sys.modules, "win32com.client", fake_win32_client)

        draft_res = tc.post(
            f"/api/v1/jobs/{job_id}/create-outlook-draft",
            headers=headers,
            json={"to_addr": "hr@apexdata.in"},
        )
        assert draft_res.status_code == 200
        assert mock_item.CC == "cc.lead@example.in"
        assert mock_item.BCC == "bcc.archive@example.in"
        mock_item.Display.assert_called_once()
        mock_item.Send.assert_not_called()


def test_task25_pipeline_auto_drafts_freelance_gig_and_filters_sources(tmp_path: Path) -> None:
    cfg = Settings(
        _env_file=None,
        app_env="test",
        api_key=SecretStr("t25-run-key"),
        database_url=f"sqlite:///{(tmp_path / 't25_run.db').as_posix()}",
        gemini_api_key=SecretStr(""),
        gemini_model="",
        openrouter_api_key=SecretStr(""),
        data_dir=tmp_path / "data",
        send_mode="DRAFT_ONLY",
    )
    app = create_app(settings=cfg)
    Base.metadata.create_all(app.state.engine)
    headers = {"X-API-Key": "t25-run-key"}

    with TestClient(app) as tc:
        tc.post(
            "/api/v1/resumes",
            headers=headers,
            files={"file": ("resume.txt", SAMPLE_RESUME.encode("utf-8"), "text/plain")},
        )

    freelance_hit = JobSearchHit(
        title="Freelance Power BI & GenAI Analytics Consultant",
        company="Freelancer Client",
        location="Global Remote",
        work_mode="Remote",
        source_portal="freelance_feeds",
        source_job_id="fl-9001",
        url="https://www.freelancer.com/projects/python/9001",
        salary_text="USD 1500",
        apply_method="freelance_bid",
        jd_text="Need SQL, Power BI, Azure OpenAI, Databricks consulting.",
        extra={"is_freelance": True, "platform": "freelancer", "budget_text": "USD 1500"},
    )
    fetcher = MagicMock(spec=WebFetcher)
    fetcher.fetch_jd.return_value = FetchedJobPage(url=freelance_hit.url, jd_text=freelance_hit.jd_text)

    with app.state.session_factory() as db:
        run = execute_daily_run(
            db=db,
            settings=cfg,
            search_provider=FixtureSearchProvider([freelance_hit]),
            fetcher=fetcher,
        )
        assert run.status == "COMPLETED"
        bids = db.query(FreelanceBid).all()
        assert len(bids) == 1
        assert bids[0].platform == "freelancer"
        assert bids[0].status == "DRAFTED"

    # Also verify sources_enabled filtering works on BuiltinPublicSearchProvider
    pub = BuiltinPublicSearchProvider()
    assert pub.search_multi_source_audited("GenAI", "GenAI", sources_enabled=[]) == []
