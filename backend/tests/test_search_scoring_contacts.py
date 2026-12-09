"""Tests for job filtering, dedupe, 0-100 scoring rubric, and contact confidence."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.agent.tools.search import JobSearchHit, build_query_matrix
from app.config import Settings
from app.db import Base, create_db_engine, create_session_factory
from app.models import Company, ConfidenceLevel, JobScore, ScoreDecision
from app.services.contact_discovery import discover_contact_for_job
from app.services.job_ingestion import filter_hit_reason, ingest_job_hit
from app.services.resume_parser import parse_resume_to_ledger
from app.services.scoring import score_job_against_ledger
from app.main import create_app

SAMPLE_RESUME = """Aarav Sharma
aarav@example.in | +91 98765 43210

Summary
10+ years of experience in Generative AI, GCP, Azure, Databricks, SAS, SQL, Power BI, Alteryx.

Experience
Lead Data Architect | TechCorp | Bengaluru | Jan 2022 - Present
- Leading 2 projects on Azure OpenAI and Databricks Delta Lake reducing latency by 35%.
"""


def test_query_matrix_and_filters() -> None:
    """Query matrix targets India and filter catches excluded/junior/non-India hits."""
    queries = build_query_matrix()
    assert len(queries) >= 4
    assert any("India" in q["query"] for q in queries)

    excluded = JobSearchHit(
        title="GenAI Architect",
        company="CurrentEmployer Pvt Ltd",
        location="Bengaluru",
        source_portal="google_jobs",
        url="https://example.com/1",
    )
    assert filter_hit_reason(excluded, excluded_companies=["CurrentEmployer Pvt Ltd"]) is not None

    non_india = JobSearchHit(
        title="GenAI Architect",
        company="US Tech",
        location="Austin, TX",
        work_mode="Onsite",
        source_portal="google_jobs",
        url="https://example.com/2",
    )
    assert filter_hit_reason(non_india) is not None

    junior = JobSearchHit(
        title="Junior Data Analyst",
        company="India Corp",
        location="Pune",
        source_portal="google_jobs",
        url="https://example.com/3",
    )
    assert filter_hit_reason(junior) is not None


def test_job_dedupe_prevents_duplicates(tmp_path: Path) -> None:
    """Duplicate portal+id, URL, jd_hash, or company+title+location must not insert twice."""
    engine = create_db_engine(f"sqlite:///{(tmp_path / 'dedupe.db').as_posix()}")
    Base.metadata.create_all(engine)
    session_factory = create_session_factory(engine)

    hit1 = JobSearchHit(
        title="GenAI Solution Architect",
        company="FinTech India",
        location="Bengaluru",
        source_portal="google_jobs",
        source_job_id="gj-101",
        url="https://fintech.in/jobs/101",
        jd_text="Need GenAI, Azure, Databricks, SQL, Power BI in Bengaluru.",
    )
    hit2_same_role_other_portal = JobSearchHit(
        title="GenAI Solution Architect",
        company="FinTech India",
        location="Bengaluru",
        source_portal="indeed_in",
        source_job_id="ind-999",
        url="https://indeed.co.in/view/999",
        jd_text="Different text wrapper for same role.",
    )

    with session_factory() as db:
        j1 = ingest_job_hit(db, hit1, hit1.jd_text, ["GenAI", "Azure", "Databricks"])
        j2 = ingest_job_hit(db, hit2_same_role_other_portal, hit2_same_role_other_portal.jd_text, [])
        db.commit()
        assert j1 is not None
        assert j2 is None

    engine.dispose()


def test_scoring_and_contact_discovery() -> None:
    """Scoring rewards matching senior India roles and grades JD emails HIGH."""
    ledger = parse_resume_to_ledger(SAMPLE_RESUME)
    strong = score_job_against_ledger(
        title="GenAI Solution Architect",
        company_name="Enterprise AI India",
        location="Bengaluru",
        work_mode="Hybrid",
        jd_text=(
            "Must have: Generative AI, Azure, Databricks, SQL, Power BI. "
            "8-12 years experience building enterprise data platforms. "
            "Send CV to talent@enterpriseai.in"
        ),
        ledger=ledger,
        exp_min=8,
        exp_max=12,
    )
    assert strong.total >= 70
    assert strong.decision == ScoreDecision.APPLY
    assert strong.gaps == []

    weak = score_job_against_ledger(
        title="Junior Intern",
        company_name="Unknown",
        location="Mumbai",
        work_mode="Onsite",
        jd_text="AWS Kubernetes Terraform Snowflake dbt",
        ledger=ledger,
    )
    assert weak.decision == ScoreDecision.SKIP
    assert weak.total < 70

    comp = Company(name="Enterprise AI India", domain="enterpriseai.in", website="https://enterpriseai.in")
    contact = discover_contact_for_job(
        jd_text="Recruiter: Priya Nair\nApply at priya.nair@enterpriseai.in",
        job_url="https://enterpriseai.in/jobs/1",
        company=comp,
        fetch_company_site=False,
    )
    assert contact is not None
    assert contact.confidence == ConfidenceLevel.HIGH
    assert contact.email == "priya.nair@enterpriseai.in"


def test_jobs_api_endpoints(test_settings: Settings) -> None:
    """GET /api/v1/jobs and GET /api/v1/jobs/{id} return paginated jobs & score details."""
    app = create_app(settings=test_settings)
    Base.metadata.create_all(app.state.engine)
    with app.state.session_factory() as db:
        hit = JobSearchHit(
            title="Lead Data Scientist",
            company="CloudData India",
            location="Hyderabad",
            source_portal="google_jobs",
            source_job_id="gj-55",
            url="https://clouddata.in/jobs/55",
            jd_text="GCP, Databricks, GenAI, Python, SQL.",
        )
        job = ingest_job_hit(db, hit, hit.jd_text, ["GCP", "Databricks"])
        assert job is not None
        db.add(
            JobScore(
                job_id=job.id,
                total=86,
                skills=36,
                seniority=22,
                domain=12,
                location=9,
                quality=7,
                penalties_json=[],
                matched_json=["GCP", "Databricks"],
                gaps_json=[],
                decision=ScoreDecision.APPLY,
                reason="Strong match",
            )
        )
        db.commit()
        job_id = job.id

    headers = {"X-API-Key": "test-secret-api-key"}
    with TestClient(app) as client:
        listing = client.get("/api/v1/jobs?min_score=80", headers=headers)
        assert listing.status_code == 200
        assert listing.json()["total"] == 1
        assert listing.json()["items"][0]["fit_score"] == 86

        detail = client.get(f"/api/v1/jobs/{job_id}", headers=headers)
        assert detail.status_code == 200
        assert detail.json()["score"]["matched"] == ["GCP", "Databricks"]
