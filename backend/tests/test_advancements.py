"""Tests for Advancements A1-A5: Feedback, Recon, ATS A/B, Salary Intel, and Critic Loop."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from app.agent.critic_agent import (
    critique_cover_letter_artifact,
    critique_email_artifact,
    critique_resume_artifact,
)
from app.agent.orchestrator import execute_daily_run
from app.agent.tools.fetch import FetchedJobPage, WebFetcher
from app.agent.tools.mail import LocalDraftEmailProvider
from app.agent.tools.search import FixtureSearchProvider, JobSearchHit
from app.config import Settings
from app.db import Base
from app.main import create_app
from app.models import Application, CandidateProfile, Email, EmailDirection, EmailKind, EmailStatus, Job
from app.services.feedback_engine import mark_stale_no_response_jobs
from app.services.llm_client import GeminiClient
from app.services.resume_parser import parse_resume_to_ledger
from app.services.salary_intel import extract_salary_benchmark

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

Education
B.Tech Computer Science
"""


def test_critic_rubrics_catch_cliches_and_missing_company() -> None:
    """A5 Critic scores cover letter, email, and resume against versioned rubrics."""
    ledger = parse_resume_to_ledger(SAMPLE_RESUME)
    bad_cover = critique_cover_letter_artifact(
        "I am writing to apply for the role as a team player.",
        company_name="Acme India",
    )
    assert bad_cover.passed is False
    assert any("company" in f.lower() for f in bad_cover.failures)
    assert any("cliche" in f.lower() for f in bad_cover.failures)

    bad_email = critique_email_artifact(
        subject="Hello",
        body="Body without role or company",
        company_name="Acme India",
        job_title="GenAI Architect",
    )
    assert bad_email.passed is False

    good_resume = critique_resume_artifact(
        resume_text=SAMPLE_RESUME,
        ledger=ledger,
        ats_score=88.0,
        truthful_keywords=["Azure", "Databricks", "SQL"],
    )
    assert good_resume.passed is True


def test_all_five_advancements_end_to_end(test_settings: Settings) -> None:
    """E2E check for A2 recon, A3 ATS A/B, A4 salary + offer negotiation, A5 critic, and A1 insights."""
    app = create_app(settings=test_settings)
    Base.metadata.create_all(app.state.engine)
    headers = {"X-API-Key": "test-secret-api-key"}

    with TestClient(app) as client:
        up = client.post(
            "/api/v1/resumes",
            headers=headers,
            files={"file": ("resume.txt", SAMPLE_RESUME.encode("utf-8"), "text/plain")},
        )
        assert up.status_code == 201

    class _OfflineFetcher(WebFetcher):
        def fetch_jd(self, url: str, fallback_text: str = "") -> FetchedJobPage:
            return FetchedJobPage(url=url, jd_text=fallback_text)

    hits = [
        JobSearchHit(
            title="GenAI Solution Architect",
            company="NexaAI India",
            location="Bengaluru",
            work_mode="Hybrid",
            exp_min=8,
            exp_max=14,
            salary_text="40-50 LPA",
            source_portal="google_jobs",
            source_job_id="nexa-1",
            url="https://nexaai.example.in/jobs/1",
            jd_text=(
                "GenAI Solution Architect in Bengaluru (8-14 years). Compensation 40-50 LPA. "
                "Must have: Generative AI, Azure, Databricks, GCP, SQL, Power BI. "
                "Recruiter: Riya Sen - riya.sen@nexaai.example.in"
            ),
        )
    ]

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

        run = execute_daily_run(
            db=db,
            settings=test_settings,
            send_mode_override="DRAFT_ONLY",
            search_provider=FixtureSearchProvider(hits),
            mail_provider=LocalDraftEmailProvider(),
            fetcher=_OfflineFetcher(),
            gemini=GeminiClient(api_key="", model=""),
        )
        assert run.status == "COMPLETED"

        job = db.query(Job).first()
        assert job is not None
        assert job.ats_score is not None and job.ats_score >= 70
        assert job.resume_variant in {"A", "B"}
        assert job.benchmark_p50 == 45.0

        # A4 Insufficient_Data when JD has no salary figures
        job_no_sal = Job(
            source_portal="indeed",
            source_job_id="ns-1",
            url="https://example.in/ns",
            company_id=job.company_id,
            title="Lead Scientist",
            location="Pune",
            jd_text="No compensation disclosed",
            jd_hash="hash-ns-1",
            dedupe_key="dedupe-ns-1",
        )
        db.add(job_no_sal)
        db.flush()
        bench_none = extract_salary_benchmark(db, job_no_sal)
        assert bench_none.status == "Insufficient_Data"
        db.commit()

    with TestClient(app) as client:
        apps = client.get("/api/v1/applications", headers=headers).json()["items"]
        app_id = apps[0]["id"]

        detail = client.get(f"/api/v1/applications/{app_id}", headers=headers).json()
        assert detail["company_brief"]["company"] == "NexaAI India"
        assert len(detail["ats_reports"]) == 2
        assert len(detail["critiques"]) >= 4
        assert "NexaAI India" in detail["emails"][0]["body"]

        # A4 Offer evaluation (< P50=45.0 -> NEGOTIATE + NegotiationPrep DOCX)
        patched = client.patch(
            f"/api/v1/applications/{app_id}",
            headers=headers,
            json={"status": "OFFER", "offer_amount": 38.0, "reason": "Received offer"},
        )
        assert patched.status_code == 200
        assert patched.json()["negotiation_flag"] == "NEGOTIATE"

        after_offer = client.get(f"/api/v1/applications/{app_id}", headers=headers).json()
        assert after_offer["negotiation_prep"]["negotiation_flag"] == "NEGOTIATE"
        assert any(d["kind"] == "NEGOTIATION_PREP" for d in after_offer["documents"])

        # A1 Weekly Insights generation + human approval
        gen_ins = client.post("/api/v1/insights/generate", headers=headers)
        assert gen_ins.status_code == 200
        ins_data = gen_ins.json()
        assert ins_data["approved"] is False
        assert ins_data["report"]["auto_applied"] is False

        app_ins = client.post(f"/api/v1/insights/{ins_data['id']}/approve", headers=headers)
        assert app_ins.status_code == 200
        assert app_ins.json()["approved"] is True

        dash = client.get("/api/v1/stats/dashboard", headers=headers).json()
        assert dash["critic_summary"]["total_critiques"] >= 4
        assert dash["latest_weekly_insight"]["approved"] is True


def test_stale_no_response_after_14d_tagging(test_settings: Settings) -> None:
    """A1 tags sent applications with no reply after 14 days as No_Response_After_14d."""
    app = create_app(settings=test_settings)
    Base.metadata.create_all(app.state.engine)
    with app.state.session_factory() as db:
        from app.models import ApplicationStatus, Company

        comp = Company(name="OldCo", domain="old.in")
        db.add(comp)
        db.flush()
        job = Job(
            source_portal="google_jobs",
            source_job_id="old-1",
            url="https://old.in/1",
            company_id=comp.id,
            title="AI Lead",
            location="Bengaluru",
            jd_text="GenAI",
            jd_hash="h-old",
            dedupe_key="d-old",
        )
        db.add(job)
        db.flush()
        application = Application(job_id=job.id, status=ApplicationStatus.APPLIED)
        db.add(application)
        db.flush()
        db.add(
            Email(
                application_id=application.id,
                direction=EmailDirection.OUT,
                kind=EmailKind.APPLICATION,
                to_addr="hr@old.in",
                subject="App",
                body="Body",
                status=EmailStatus.SENT,
                sent_at=(datetime.now(UTC) - timedelta(days=16)).isoformat(),
            )
        )
        db.commit()

        count = mark_stale_no_response_jobs(db, days=14)
        db.commit()
        assert count == 1
        assert db.get(Job, job.id).outcome == "No_Response_After_14d"
