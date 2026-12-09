"""Seed realistic demo records (resume, jobs, scores, applications, draft email, reply)."""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.agent.orchestrator import execute_daily_run  # noqa: E402
from app.agent.tools.mail import InboundMessage, LocalDraftEmailProvider  # noqa: E402
from app.agent.tools.search import FixtureSearchProvider, JobSearchHit  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.db import Base, create_db_engine, create_session_factory  # noqa: E402
from app.models import CandidateProfile, FactsLedger, Resume  # noqa: E402
from app.services.facts_ledger import copy_base_resume_to_master  # noqa: E402
from app.services.resume_parser import parse_resume_to_ledger  # noqa: E402
from app.utils.hashing import sha256_bytes  # noqa: E402
from app.utils.time_ist import format_ist, utc_now, utc_now_iso  # noqa: E402

DEMO_RESUME = """Demo Candidate
candidate@example.in | +91 98765 43210 | https://linkedin.com/in/demo-candidate

Summary
10+ years of experience leading Generative AI, GCP, Azure, Databricks, SAS, SQL, Power BI, and Alteryx initiatives.

Experience
Lead AI & Data Architect | Enterprise Analytics Pvt Ltd | Bengaluru | Jan 2022 - Present
- Leading 2 projects deploying Azure OpenAI RAG assistants and Databricks Lakehouse pipelines, cutting query latency by 38%.
- Built executive Power BI and SQL telemetry dashboards across 12 business units.

Projects
Enterprise GenAI Assistant: 5 member team delivering 38% faster insights on Azure OpenAI and Databricks.
Cloud Data Migration: Migrated legacy SAS jobs to GCP BigQuery and Alteryx.

Certifications
Databricks Certified Data Engineer Professional

Education
B.Tech Computer Science
"""


def main() -> int:
    settings = get_settings()
    engine = create_db_engine(settings.database_url)
    Base.metadata.create_all(engine)
    session_factory = create_session_factory(engine)

    with session_factory() as db:
        if db.query(CandidateProfile).count() == 0:
            db.add(
                CandidateProfile(
                    full_name="Demo Candidate",
                    email="candidate@example.in",
                    phone="+91 98765 43210",
                    linkedin_url="https://linkedin.com/in/demo-candidate",
                    city="Bengaluru",
                    total_exp_years=10.0,
                    notice_days=30,
                    expected_ctc="Confidential",
                    target_roles_json=[
                        "GenAI Solution Architect",
                        "Lead Data Scientist",
                        "Databricks Architect",
                    ],
                    excluded_companies_json=["Enterprise Analytics Pvt Ltd"],
                )
            )
        if db.query(Resume).count() == 0:
            content = DEMO_RESUME.encode("utf-8")
            path = copy_base_resume_to_master(
                settings.data_dir,
                content,
                format_ist(utc_now(), "%Y%m%d"),
                ".txt",
            )
            ledger = parse_resume_to_ledger(DEMO_RESUME)
            res = Resume(
                file_path=str(path),
                sha256=sha256_bytes(content),
                uploaded_at=utc_now_iso(),
                parsed_json={"demo": True},
                is_active=True,
            )
            db.add(res)
            db.flush()
            db.add(FactsLedger(resume_id=res.id, ledger_json=ledger, version=1))
        db.commit()

        hits = [
            JobSearchHit(
                title="GenAI Solution Architect",
                company="NexaCloud India",
                location="Bengaluru",
                work_mode="Hybrid",
                exp_min=8,
                exp_max=14,
                salary_text="45-55 LPA",
                source_portal="google_jobs",
                source_job_id="demo-101",
                url="https://nexacloud.example.in/jobs/101",
                jd_text=(
                    "We seek a GenAI Solution Architect in Bengaluru with 8-14 years experience in "
                    "Generative AI, Azure OpenAI, Databricks, GCP, SQL, and Power BI. "
                    "Recruiter: Ananya Rao. Email: ananya.rao@nexacloud.example.in"
                ),
            ),
            JobSearchHit(
                title="Lead Data Scientist",
                company="FinPulse Analytics",
                location="Hyderabad",
                work_mode="Remote India",
                exp_min=8,
                exp_max=12,
                source_portal="indeed_in",
                source_job_id="demo-102",
                url="https://finpulse.example.in/jobs/102",
                apply_method="portal",
                jd_text=(
                    "Lead Data Scientist for FinPulse Analytics (Hyderabad / Remote India). "
                    "Must have: GCP, Vertex AI, Databricks, Python, SQL, SAS, Alteryx."
                ),
            ),
        ]
        run = execute_daily_run(
            db=db,
            settings=settings,
            send_mode_override="DRAFT_ONLY",
            search_provider=FixtureSearchProvider(hits),
            mail_provider=LocalDraftEmailProvider(
                inbound_messages=[
                    InboundMessage(
                        message_id="demo-in-1",
                        thread_id="demo-thread-1",
                        from_addr="ananya.rao@nexacloud.example.in",
                        subject="Interview Request - GenAI Solution Architect",
                        body="Hi, we would love to schedule an interview call this week.",
                        received_at=utc_now_iso(),
                    )
                ]
            ),
        )
        print(f"Seeded demo run {run.id}: status={run.status}, counts={run.counts_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
