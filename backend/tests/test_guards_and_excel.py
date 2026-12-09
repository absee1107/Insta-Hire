"""Tests for send gates G1-G8, placeholder checker, and 6-sheet Excel tracker export."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from openpyxl import load_workbook

from app.agent.guards import evaluate_send_gates, find_placeholders
from app.agent.tools.excel import export_tracker_xlsx
from app.db import Base, create_db_engine, create_session_factory
from app.models import (
    Application,
    ApplicationStatus,
    Company,
    ConfidenceLevel,
    Contact,
    Email,
    EmailDirection,
    EmailKind,
    EmailStatus,
    Job,
    JobScore,
    JobStatus,
    ResponseLog,
    Run,
    ScoreDecision,
    SkillGap,
)
from app.utils.hashing import job_dedupe_key, sha256_text
from app.utils.time_ist import utc_now_iso


def test_placeholder_checker() -> None:
    """Rule R10 placeholder checker catches mustache, bracket, TBD, and Lorem tokens."""
    assert find_placeholders("Hello {{Name}} and [[FILL]] TBD Lorem ipsum") != []
    assert find_placeholders("Application for GenAI Architect at Acme India") == []


def test_send_gates_g1_through_g8(tmp_path: Path) -> None:
    """Every AUTO_SEND gate (G1..G8) individually fails when violated and passes when valid."""
    att = tmp_path / "resume.pdf"
    att.write_bytes(b"%PDF-1.4 fake")

    base_kwargs = dict(
        email_confidence=ConfidenceLevel.HIGH,
        fit_score=85,
        last_contacted_at=None,
        already_emailed_for_job=False,
        daily_sent_count=2,
        max_emails_per_day=10,
        company_name="Acme India",
        job_title="GenAI Architect",
        email_subject="Application for GenAI Architect | Acme India",
        email_body="Applying for GenAI Architect at Acme India.",
        attachment_paths=[att],
        excluded_companies=["CurrentEmployer"],
    )
    ok = evaluate_send_gates(**base_kwargs)
    assert ok.all_passed is True
    assert ok.failed_gates == []

    # G1 fails on MEDIUM confidence
    assert "G1_email_confidence_high" in evaluate_send_gates(
        **{**base_kwargs, "email_confidence": ConfidenceLevel.MEDIUM}
    ).failed_gates

    # G2 fails on score < 80
    assert "G2_fit_score_80_plus" in evaluate_send_gates(
        **{**base_kwargs, "fit_score": 75}
    ).failed_gates

    # G3 fails when contacted within 7 days or duplicate job
    recent = (datetime.now(UTC) - timedelta(days=2)).isoformat()
    assert "G3_not_contacted_7_days" in evaluate_send_gates(
        **{**base_kwargs, "last_contacted_at": recent}
    ).failed_gates
    assert "G3_not_contacted_7_days" in evaluate_send_gates(
        **{**base_kwargs, "already_emailed_for_job": True}
    ).failed_gates

    # G4 fails at daily cap
    assert "G4_daily_send_cap" in evaluate_send_gates(
        **{**base_kwargs, "daily_sent_count": 10}
    ).failed_gates

    # G5 fails on company/role mismatch
    assert "G5_company_role_match" in evaluate_send_gates(
        **{**base_kwargs, "email_body": "Applying for wrong role", "email_subject": "Hello"}
    ).failed_gates

    # G6 fails on placeholders
    assert "G6_no_placeholders" in evaluate_send_gates(
        **{**base_kwargs, "email_body": "Applying for GenAI Architect at Acme India [[FILL]]"}
    ).failed_gates

    # G7 fails on missing attachment
    assert "G7_attachments_valid" in evaluate_send_gates(
        **{**base_kwargs, "attachment_paths": [tmp_path / "missing.pdf"]}
    ).failed_gates

    # G8 fails on excluded company
    assert "G8_not_excluded_company" in evaluate_send_gates(
        **{**base_kwargs, "excluded_companies": ["Acme India"]}
    ).failed_gates


def test_excel_export_generates_all_six_sheets(tmp_path: Path) -> None:
    """Tracker.xlsx contains all 6 Phase 9 sheets generated from SQLite."""
    db_file = tmp_path / "excel_test.db"
    engine = create_db_engine(f"sqlite:///{db_file.as_posix()}")
    Base.metadata.create_all(engine)
    session_factory = create_session_factory(engine)

    with session_factory() as db:
        comp = Company(name="Acme India", domain="acme.in")
        db.add(comp)
        db.flush()
        contact = Contact(
            company_id=comp.id,
            name="Priya",
            email="priya@acme.in",
            confidence=ConfidenceLevel.HIGH,
        )
        db.add(contact)
        db.flush()
        job = Job(
            source_portal="google_jobs",
            source_job_id="gj-1",
            url="https://acme.in/jobs/1",
            company_id=comp.id,
            title="GenAI Architect",
            location="Bengaluru",
            jd_text="GenAI, Azure, Databricks",
            jd_hash=sha256_text("GenAI, Azure, Databricks"),
            dedupe_key=job_dedupe_key("Acme India", "GenAI Architect", "Bengaluru"),
            status=JobStatus.SHORTLISTED,
        )
        db.add(job)
        db.flush()
        db.add(
            JobScore(
                job_id=job.id,
                total=88,
                skills=36,
                seniority=22,
                domain=12,
                location=10,
                quality=8,
                decision=ScoreDecision.APPLY,
                reason="Strong match",
            )
        )
        app = Application(job_id=job.id, contact_id=contact.id, status=ApplicationStatus.DRAFTED)
        db.add(app)
        db.flush()
        db.add(
            Email(
                application_id=app.id,
                direction=EmailDirection.OUT,
                kind=EmailKind.APPLICATION,
                to_addr="priya@acme.in",
                subject="App",
                body="Body",
                status=EmailStatus.DRAFT,
            )
        )
        db.add(ResponseLog(application_id=app.id, event_type="Draft created", occurred_at=utc_now_iso()))
        run = Run(started_at=utc_now_iso(), finished_at=utc_now_iso(), status="COMPLETED", counts_json={"found": 1})
        db.add(run)
        db.flush()
        db.add(SkillGap(run_id=run.id, skill="Kubernetes", frequency=1, example_job_ids_json=[job.id]))
        db.commit()

        out_path = export_tracker_xlsx(db, tmp_path / "data")
        assert out_path.exists()
        wb = load_workbook(str(out_path))
        assert set(wb.sheetnames) == {
            "Applications",
            "Response_Log",
            "Change_Log",
            "Rejected_Jobs",
            "Run_Summary",
            "Skill_Gaps",
        }
        assert wb["Applications"].max_row == 2
        assert wb["Applications"].cell(row=2, column=4).value == "Acme India"

    engine.dispose()
