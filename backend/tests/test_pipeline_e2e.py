"""End-to-end integration tests: Phases 0-10 pipeline, idempotency, and API workflow."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.agent.orchestrator import execute_daily_run
from app.agent.tools.fetch import FetchedJobPage, WebFetcher
from app.agent.tools.mail import InboundMessage, LocalDraftEmailProvider
from app.agent.tools.search import FixtureSearchProvider, JobSearchHit
from app.config import Settings
from app.db import Base
from app.main import create_app
from app.models import Application, CandidateProfile, Document, Email, EmailStatus, Job, SearchLog
from app.services.llm_client import GeminiClient


SAMPLE_RESUME = """Aarav Sharma
aarav.sharma@example.in | +91 98765 43210 | https://linkedin.com/in/aarav-sharma

Summary
10+ years of experience leading Generative AI, GCP, Azure, Databricks, SAS, SQL, Power BI, and Alteryx.

Experience
Lead Data Architect | TechCorp India | Bengaluru | Jan 2022 - Present
- Leading 2 projects on Azure OpenAI and Databricks Delta Lake reducing query latency by 35%.
- Built Power BI and SQL dashboards for 500 enterprise users.

Projects
Enterprise RAG Copilot: 6 member team delivering 40% faster retrieval on Vertex AI and Databricks.

Certifications
Databricks Certified Data Engineer Professional

Education
B.Tech Computer Science
"""


def test_full_pipeline_draft_only_and_idempotency(test_settings: Settings) -> None:
    """Running the full pipeline twice on identical hits produces zero duplicate jobs/apps/emails."""
    app = create_app(settings=test_settings)
    Base.metadata.create_all(app.state.engine)
    headers = {"X-API-Key": "test-secret-api-key"}

    with TestClient(app) as client:
        upload = client.post(
            "/api/v1/resumes",
            headers=headers,
            files={"file": ("resume.txt", SAMPLE_RESUME.encode("utf-8"), "text/plain")},
        )
        assert upload.status_code == 201

    hits = [
        JobSearchHit(
            title="GenAI Solution Architect",
            company="AlphaAI India",
            location="Bengaluru",
            work_mode="Hybrid",
            exp_min=8,
            exp_max=14,
            source_portal="google_jobs",
            source_job_id="alpha-1",
            url="https://alphaai.example.in/jobs/1",
            jd_text=(
                "GenAI Solution Architect in Bengaluru (8-14 years). "
                "Must have: Generative AI, Azure, Databricks, GCP, SQL, Power BI. "
                "Recruiter: Neha Verma - neha.verma@alphaai.example.in"
            ),
        ),
        JobSearchHit(
            title="Junior Intern",
            company="BetaWorks",
            location="Mumbai",
            source_portal="google_jobs",
            source_job_id="beta-2",
            url="https://betaworks.example.in/jobs/2",
            jd_text="Junior intern AWS Terraform",
        ),
    ]

    class _OfflineFetcher(WebFetcher):
        def fetch_jd(self, url: str, fallback_text: str = "") -> FetchedJobPage:
            return FetchedJobPage(url=url, jd_text=fallback_text)

    search = FixtureSearchProvider(hits)
    mail = LocalDraftEmailProvider()
    offline_llm = GeminiClient(api_key="", model="")

    with app.state.session_factory() as db:
        db.add(
            CandidateProfile(
                full_name="Aarav Sharma",
                email="aarav.sharma@example.in",
                phone="+91 98765 43210",
                linkedin_url="https://linkedin.com/in/aarav-sharma",
                city="Bengaluru",
                total_exp_years=10.0,
                notice_days=30,
            )
        )
        db.commit()

        run1 = execute_daily_run(
            db=db,
            settings=test_settings,
            send_mode_override="DRAFT_ONLY",
            search_provider=search,
            mail_provider=mail,
            fetcher=_OfflineFetcher(),
            gemini=offline_llm,
        )
        assert run1.errors_json == []
        assert run1.status == "COMPLETED"
        assert run1.counts_json["shortlisted"] == 1
        assert run1.counts_json["drafts"] == 1
        assert run1.counts_json["sent"] == 0
        assert (test_settings.applications_dir / "Tracker.xlsx").exists()
        assert len(list((test_settings.applications_dir / "Run_Logs").glob("*_run_log.md"))) == 1

        # Second run with identical search hits must not duplicate jobs, applications, or drafts
        run2 = execute_daily_run(
            db=db,
            settings=test_settings,
            send_mode_override="DRAFT_ONLY",
            search_provider=search,
            mail_provider=mail,
            fetcher=_OfflineFetcher(),
            gemini=offline_llm,
        )
        assert run2.status == "COMPLETED"
        assert db.execute(select(Job)).scalars().all().__len__() == 1
        assert db.execute(select(Application)).scalars().all().__len__() == 1
        assert db.execute(select(Email)).scalars().all().__len__() == 1
        docs = db.execute(select(Document)).scalars().all()
        assert len(docs) >= 8
        assert len(db.execute(select(SearchLog)).scalars().all()) >= 1

    # Verify approval send + dashboard + excel export + file download + reply sync via API
    with TestClient(app) as client:
        apps_resp = client.get("/api/v1/applications", headers=headers)
        assert apps_resp.status_code == 200
        app_id = apps_resp.json()["items"][0]["id"]

        detail = client.get(f"/api/v1/applications/{app_id}", headers=headers)
        assert detail.status_code == 200
        detail_json = detail.json()
        assert detail_json["tailoring_diff"]["fabrication_guard"] == "PASS"
        assert len(detail_json["interview_prep"]["technical_questions"]) >= 10
        assert len(detail_json["interview_prep"]["questions_to_ask"]) == 5
        doc_id = detail_json["documents"][0]["id"]

        search_log_resp = client.get("/api/v1/stats/search-log", headers=headers)
        assert search_log_resp.status_code == 200
        assert len(search_log_resp.json()) >= 1

        file_dl = client.get(f"/api/v1/files/{doc_id}", headers=headers)
        assert file_dl.status_code == 200

        send_resp = client.post(f"/api/v1/applications/{app_id}/send-draft", headers=headers)
        assert send_resp.status_code == 200
        assert send_resp.json()["status"] == "SENT"

        xlsx_resp = client.get("/api/v1/exports/tracker.xlsx", headers=headers)
        assert xlsx_resp.status_code == 200

        dash_resp = client.get("/api/v1/stats/dashboard", headers=headers)
        assert dash_resp.status_code == 200
        dash_json = dash_resp.json()
        assert dash_json["kpis"]["sent"] == 1
        assert len(dash_json["source_health"]) >= 1
        assert "jobs" in dash_json["empty_state_reasons"]
