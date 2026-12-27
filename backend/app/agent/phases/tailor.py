"""Phases 5-8: Tailored resume, cover letter, cover sheet, email draft/send, and artifact saving."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.agent.phases import RunContext
from app.models import (
    Application,
    ApplicationStatus,
    ChangedBy,
    Company,
    Contact,
    EmailStatus,
    Job,
    JobScore,
    ResponseLog,
)
from app.repositories import change_context
from app.services.tailoring import generate_application_bundle
from app.utils.time_ist import utc_now_iso


def run_application_bundles(
    ctx: RunContext,
    app_pairs: list[tuple[Application, Contact | None]],
) -> None:
    """Execute Phases 5-8 per shortlisted application with per-job error isolation (Rule R7)."""
    excluded = ctx.profile.excluded_companies_json if ctx.profile else []
    score_by_job = {job.id: sc for job, sc in ctx.shortlisted}

    with change_context(ctx.db, changed_by=ChangedBy.JOBPILOT, reason="Phases 5-8 bundle generation"):
        for app, contact in app_pairs:
            job = ctx.db.get(Job, app.job_id)
            if job is None:
                continue
            company = ctx.db.get(Company, job.company_id)
            score = score_by_job.get(job.id)
            if company is None or score is None:
                continue

            try:
                email_row, warnings = generate_application_bundle(
                    db=ctx.db,
                    application=app,
                    job=job,
                    company=company,
                    score=score,
                    ledger=ctx.ledger,
                    profile=ctx.profile,
                    contact=contact,
                    data_dir=ctx.settings.data_dir,
                    mail_provider=ctx.mail_provider,
                    send_mode=ctx.send_mode,
                    max_emails_per_day=ctx.settings.max_emails_per_day,
                    excluded_companies=excluded,
                    gemini=ctx.gemini,
                )
                ctx.errors.extend(warnings)
                ctx.counts["docs_ready"] += 1

                old_status = app.status.value
                if email_row.status == EmailStatus.SENT:
                    app.status = ApplicationStatus.APPLIED
                    app.follow_up_due = (datetime.now(UTC) + timedelta(days=7)).isoformat()
                    ctx.counts["sent"] += 1
                    ev_type = "Email sent"
                else:
                    app.status = ApplicationStatus.DRAFTED
                    ctx.counts["drafts"] += 1
                    ev_type = "Draft created"

                ctx.db.add(
                    ResponseLog(
                        application_id=app.id,
                        event_type=ev_type,
                        summary=f"{ev_type} for {company.name} ({job.title})",
                        old_status=old_status,
                        new_status=app.status.value,
                        source="JobPilot",
                        occurred_at=utc_now_iso(),
                    )
                )
                ctx.db.commit()
            except Exception as exc:
                ctx.db.rollback()
                if app is not None and app.id is not None:
                    try:
                        persisted_app = ctx.db.get(Application, app.id)
                        if persisted_app is not None:
                            persisted_app.needs_manual_review = True
                    except Exception:
                        pass
                err = f"Failed generating bundle for {company.name} - {job.title}: {exc}"
                ctx.errors.append(err)
                ctx.log_event("PHASE_5_8", err, level="ERROR", payload={"job_id": job.id})
                ctx.db.commit()
