"""Applications API: list, detail, patch (with change_log), send-draft, regenerate."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.tools.excel import sync_to_excel
from app.agent.tools.mail import (
    build_email_provider,
    create_outlook_draft,
    open_outlook_draft,
)
from app.api.deps import get_app_settings, get_db, verify_api_key
from app.config import Settings
from app.models import (
    Application,
    ApplicationStatus,
    AtsReport,
    CandidateProfile,
    ChangeLog,
    ChangedBy,
    Company,
    CompanyBrief,
    Contact,
    Critique,
    Document,
    DocumentKind,
    Email,
    EmailDirection,
    EmailStatus,
    Job,
    JobScore,
    ResponseLog,
    SalaryBenchmark,
    SuppressedAddress,
)
from app.repositories import change_context


def count_emails_sent_today(db: Session) -> int:
    """Return the count of outbound emails sent today (UTC date prefix)."""
    today_prefix = utc_now_iso()[:10]
    return len(
        db.execute(
            select(Email.id).where(
                Email.direction == EmailDirection.OUT,
                Email.status == EmailStatus.SENT,
                Email.sent_at.like(f"{today_prefix}%"),
            )
        ).scalars().all()
    )
from app.schemas.applications import (
    ApplicationDetailRead,
    ApplicationListItem,
    ApplicationPatchRequest,
    ChangeLogRead,
    DocumentRead,
    EmailRead,
    EmailSendRequest,
)
from app.schemas.common import PaginatedResponse
from app.services.facts_ledger import get_active_ledger
from app.services.llm_client import build_llm_client
from app.services.resume_parser import extract_resume_text
from app.services.salary_intel import generate_negotiation_prep
from app.services.tailoring import generate_application_bundle
from app.services.user_config import get_user_search_config
from app.utils.time_ist import utc_now_iso

router = APIRouter(
    prefix="/applications",
    tags=["applications"],
    dependencies=[Depends(verify_api_key)],
)


def _to_email_read(email: Email) -> EmailRead:
    return EmailRead(
        id=email.id,
        application_id=email.application_id,
        direction=email.direction.value,
        kind=email.kind.value,
        to_addr=email.to_addr,
        cc=email.cc,
        subject=email.subject,
        body=email.body,
        attachments=email.attachments_json,
        status=email.status.value,
        gate_results=email.gate_results_json,
        sent_at=email.sent_at,
    )


def _latest_email_for_app(db: Session, app_id: int) -> Email | None:
    return db.execute(
        select(Email)
        .where(Email.application_id == app_id, Email.direction == EmailDirection.OUT)
        .order_by(Email.id.desc())
        .limit(1)
    ).scalar_one_or_none()


def _compute_workflow_stage(app: Application, contact: Contact | None, latest_email: Email | None) -> str:
    if (latest_email and latest_email.status == EmailStatus.SENT) or app.status in {
        ApplicationStatus.APPLIED,
        ApplicationStatus.RESPONDED,
        ApplicationStatus.INTERVIEW,
        ApplicationStatus.OFFER,
    }:
        return "Sent"
    if not contact or not contact.email:
        return "Needs HR Email"
    if latest_email and latest_email.status == EmailStatus.DRAFT:
        return "Draft Ready in Outlook"
    return "Discovered"


@router.get("", response_model=PaginatedResponse[ApplicationListItem], summary="List applications")
def list_applications(
    status_filter: ApplicationStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> PaginatedResponse[ApplicationListItem]:
    """Return paginated applications joined with job, company, contact, and score."""
    stmt = (
        select(Application, Job, Company)
        .join(Job, Application.job_id == Job.id)
        .join(Company, Job.company_id == Company.id)
    )
    if status_filter is not None:
        stmt = stmt.where(Application.status == status_filter)

    rows = db.execute(stmt.order_by(Application.id.desc())).all()
    items: list[ApplicationListItem] = []
    for app, job, company in rows:
        contact = db.get(Contact, app.contact_id) if app.contact_id else None
        score = db.execute(
            select(JobScore).where(JobScore.job_id == job.id).order_by(JobScore.id.desc()).limit(1)
        ).scalar_one_or_none()
        latest_email = _latest_email_for_app(db, app.id)
        items.append(
            ApplicationListItem(
                id=app.id,
                job_id=job.id,
                job_title=job.title,
                company_name=company.name,
                location=job.location,
                job_url=job.url,
                fit_score=score.total if score else None,
                status=app.status.value,
                portal_apply=app.portal_apply.value,
                contact_email=contact.email if contact else None,
                contact_confidence=contact.confidence.value if contact else None,
                email_status=latest_email.status.value if latest_email else None,
                follow_up_due=app.follow_up_due,
                folder_path=app.folder_path,
                remarks=app.remarks,
                needs_manual_review=app.needs_manual_review,
                negotiation_flag=app.negotiation_flag,
                ats_score=job.ats_score,
                resume_variant=job.resume_variant,
                workflow_stage=_compute_workflow_stage(app, contact, latest_email),
                updated_at=app.updated_at,
            )
        )

    total = len(items)
    start = (page - 1) * size
    return PaginatedResponse[ApplicationListItem](
        items=items[start : start + size],
        total=total,
        page=page,
        size=size,
    )


@router.get("/{application_id}", response_model=ApplicationDetailRead, summary="Get application detail")
def get_application_detail(application_id: int, db: Session = Depends(get_db)) -> ApplicationDetailRead:
    """Return full application artifacts, emails, resume diff text, and change timeline."""
    app = db.get(Application, application_id)
    if app is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "Application not found.", "details": None},
        )
    job = db.get(Job, app.job_id)
    assert job is not None
    company = db.get(Company, job.company_id)
    assert company is not None
    contact = db.get(Contact, app.contact_id) if app.contact_id else None
    score = db.execute(
        select(JobScore).where(JobScore.job_id == job.id).order_by(JobScore.id.desc()).limit(1)
    ).scalar_one_or_none()

    docs = db.execute(
        select(Document).where(Document.application_id == app.id).order_by(Document.id.asc())
    ).scalars().all()
    emails = db.execute(
        select(Email).where(Email.application_id == app.id).order_by(Email.id.desc())
    ).scalars().all()
    timeline_rows = db.execute(
        select(ChangeLog)
        .where(ChangeLog.entity_table == "applications", ChangeLog.entity_id == app.id)
        .order_by(ChangeLog.id.desc())
    ).scalars().all()

    active = get_active_ledger(db)
    base_text = ""
    if active is not None:
        base_text = str(active[1].ledger_json.get("raw_text", ""))

    tailored_text = ""
    cover_text = ""
    for doc in docs:
        p = Path(doc.file_path)
        if not p.exists():
            continue
        if doc.kind == DocumentKind.RESUME_DOCX:
            tailored_text = extract_resume_text(p)
        elif doc.kind == DocumentKind.COVER_DOCX:
            cover_text = extract_resume_text(p)

    latest_out = next((e for e in emails if e.direction == EmailDirection.OUT), None)
    brief = db.get(CompanyBrief, job.id)
    bench = db.execute(
        select(SalaryBenchmark).where(SalaryBenchmark.job_id == job.id).limit(1)
    ).scalar_one_or_none()
    ats_rows = db.execute(
        select(AtsReport).where(AtsReport.job_id == job.id).order_by(AtsReport.id.asc())
    ).scalars().all()
    critique_rows = db.execute(
        select(Critique).where(Critique.job_id == job.id).order_by(Critique.id.asc())
    ).scalars().all()

    return ApplicationDetailRead(
        id=app.id,
        job_id=job.id,
        job_title=job.title,
        company_name=company.name,
        location=job.location,
        job_url=job.url,
        fit_score=score.total if score else None,
        status=app.status.value,
        portal_apply=app.portal_apply.value,
        contact_email=contact.email if contact else None,
        contact_confidence=contact.confidence.value if contact else None,
        email_status=latest_out.status.value if latest_out else None,
        follow_up_due=app.follow_up_due,
        folder_path=app.folder_path,
        remarks=app.remarks,
        needs_manual_review=app.needs_manual_review,
        negotiation_flag=app.negotiation_flag,
        ats_score=job.ats_score,
        resume_variant=job.resume_variant,
        workflow_stage=_compute_workflow_stage(app, contact, latest_out),
        updated_at=app.updated_at,
        jd_text=job.jd_text,
        matched_skills=score.matched_json if score else [],
        gaps=score.gaps_json if score else [],
        base_resume_text=base_text,
        tailored_resume_text=tailored_text,
        cover_letter_text=cover_text,
        documents=[
            DocumentRead(
                id=d.id,
                kind=d.kind.value,
                file_path=d.file_path,
                sha256=d.sha256,
                version=d.version,
            )
            for d in docs
        ],
        emails=[_to_email_read(e) for e in emails],
        timeline=[
            ChangeLogRead(
                id=c.id,
                entity_table=c.entity_table,
                entity_id=c.entity_id,
                field=c.field,
                old_value=c.old_value,
                new_value=c.new_value,
                changed_by=c.changed_by.value,
                reason=c.reason,
                changed_at=c.changed_at,
            )
            for c in timeline_rows
        ],
        tailoring_diff=app.tailoring_diff_json or {},
        interview_prep=app.interview_prep_json or {},
        company_brief=brief.brief_json if brief else {},
        salary_benchmark=(
            {
                "status": bench.status,
                "p25": bench.p25,
                "p50": bench.p50,
                "p75": bench.p75,
                "p90": bench.p90,
                "currency": bench.currency,
                "source": bench.source,
                "source_url": bench.source_url,
            }
            if bench
            else {}
        ),
        ats_reports=[
            {
                "variant": r.variant,
                "score": r.score,
                "keyword_score": r.keyword_score,
                "format_score": r.format_score,
                "section_score": r.section_score,
                "quantification_score": r.quantification_score,
                "gaps": r.gaps_json,
            }
            for r in ats_rows
        ],
        critiques=[
            {
                "artifact": cr.artifact,
                "score": cr.score,
                "rubric_version": cr.rubric_version,
                "failures": cr.failures_json,
                "loop_count": cr.loop_count,
                "passed": cr.passed,
            }
            for cr in critique_rows
        ],
        negotiation_prep=app.negotiation_prep_json or {},
    )


@router.patch("/{application_id}", response_model=ApplicationListItem, summary="Update application status/remarks")
def patch_application(
    application_id: int,
    payload: ApplicationPatchRequest,
    db: Session = Depends(get_db),
) -> ApplicationListItem:
    """Update status, portal_apply, follow_up_due, or remarks and record change_log."""
    app = db.get(Application, application_id)
    if app is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "Application not found.", "details": None},
        )
    job = db.get(Job, app.job_id)
    assert job is not None
    company = db.get(Company, job.company_id)
    assert company is not None

    old_status = app.status.value
    with change_context(db, changed_by=ChangedBy.CANDIDATE, reason=payload.reason):
        if payload.status is not None:
            app.status = payload.status
        if payload.portal_apply is not None:
            app.portal_apply = payload.portal_apply
        if payload.remarks is not None:
            app.remarks = payload.remarks
        if payload.follow_up_due is not None:
            app.follow_up_due = payload.follow_up_due

        if payload.status is not None:
            outcome_map = {
                ApplicationStatus.INTERVIEW: "Interview",
                ApplicationStatus.REJECTED: "Rejected",
                ApplicationStatus.OFFER: "Offer",
                ApplicationStatus.RESPONDED: "Responded",
            }
            if payload.status in outcome_map:
                job.outcome = outcome_map[payload.status]
                job.outcome_date = utc_now_iso()

        if app.status == ApplicationStatus.OFFER or payload.offer_amount is not None:
            active = get_active_ledger(db)
            ledger = active[1].ledger_json if active else {}
            generate_negotiation_prep(
                db=db,
                application=app,
                job=job,
                company=company,
                ledger=ledger,
                offer_amount=payload.offer_amount,
            )

        if payload.status is not None and payload.status.value != old_status:
            db.add(
                ResponseLog(
                    application_id=app.id,
                    event_type="Status change",
                    summary=payload.reason,
                    old_status=old_status,
                    new_status=payload.status.value,
                    source="Candidate",
                    occurred_at=utc_now_iso(),
                )
            )
        db.commit()
    contact = db.get(Contact, app.contact_id) if app.contact_id else None
    score = db.execute(
        select(JobScore).where(JobScore.job_id == job.id).order_by(JobScore.id.desc()).limit(1)
    ).scalar_one_or_none()
    latest_email = _latest_email_for_app(db, app.id)

    return ApplicationListItem(
        id=app.id,
        job_id=job.id,
        job_title=job.title,
        company_name=company.name,
        location=job.location,
        job_url=job.url,
        fit_score=score.total if score else None,
        status=app.status.value,
        portal_apply=app.portal_apply.value,
        contact_email=contact.email if contact else None,
        contact_confidence=contact.confidence.value if contact else None,
        email_status=latest_email.status.value if latest_email else None,
        follow_up_due=app.follow_up_due,
        folder_path=app.folder_path,
        remarks=app.remarks,
        needs_manual_review=app.needs_manual_review,
        negotiation_flag=app.negotiation_flag,
        ats_score=job.ats_score,
        resume_variant=job.resume_variant,
        workflow_stage=_compute_workflow_stage(app, contact, latest_email),
        updated_at=app.updated_at,
    )


@router.post("/{application_id}/send-draft", response_model=EmailRead, summary="Approve and send draft email")
def send_application_draft(
    application_id: int,
    payload: EmailSendRequest | None = None,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> EmailRead:
    """Human-approved send of the latest draft email for an application."""
    _ = idempotency_key
    app = db.get(Application, application_id)
    if app is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "Application not found.", "details": None},
        )
    email = _latest_email_for_app(db, app.id)
    if email is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "No draft email found for application.", "details": None},
        )

    if email.status == EmailStatus.SENT:
        return _to_email_read(email)

    with change_context(db, changed_by=ChangedBy.CANDIDATE, reason="Candidate approved draft send"):
        if payload:
            if payload.to_addr is not None:
                email.to_addr = payload.to_addr
            if payload.subject is not None:
                email.subject = payload.subject
            if payload.body is not None:
                email.body = payload.body

        if not email.to_addr.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "MISSING_RECIPIENT",
                    "message": "Recipient email address is required before sending.",
                    "details": None,
                },
            )

        suppressed = db.execute(
            select(SuppressedAddress)
            .where(SuppressedAddress.email == email.to_addr.strip().lower())
            .limit(1)
        ).scalar_one_or_none()
        if suppressed is not None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "SUPPRESSED_RECIPIENT",
                    "message": f"Recipient '{email.to_addr}' is on suppression list ({suppressed.reason}).",
                    "details": None,
                },
            )

        sent_today = count_emails_sent_today(db)
        if sent_today >= settings.max_emails_per_day:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail={
                    "code": "DAILY_SEND_CAP_REACHED",
                    "message": f"Daily email send cap ({settings.max_emails_per_day}) reached.",
                    "details": None,
                },
            )

        provider = build_email_provider(settings)
        profile = db.execute(select(CandidateProfile).limit(1)).scalar_one_or_none()
        from_addr = profile.email if profile else ""
        attachments = [Path(p) for p in email.attachments_json]
        result = provider.send_email(email.to_addr, from_addr, email.subject, email.body, attachments)
        if not result.success:
            email.status = EmailStatus.FAILED
            db.commit()
            err_msg = result.error
            if "invalid_client" in err_msg or "invalid_grant" in err_msg:
                err_msg = (
                    f"{err_msg} Replace the placeholder/expired gmail_token.json by creating a "
                    "Desktop OAuth Client ID in Google Cloud Console (credentials.json), running "
                    "`python scripts/authorize_gmail.py`, and uploading backend/secrets/gmail_token.json."
                )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail={"code": "MAIL_SEND_FAILED", "message": err_msg, "details": None},
            )

        now_iso = utc_now_iso()
        email.status = EmailStatus.SENT
        email.sent_at = now_iso
        email.provider_message_id = result.message_id
        email.thread_id = result.thread_id

        old_status = app.status.value
        if app.status == ApplicationStatus.DRAFTED:
            app.status = ApplicationStatus.APPLIED
        if app.contact_id:
            contact = db.get(Contact, app.contact_id)
            if contact:
                contact.last_contacted_at = now_iso

        db.add(
            ResponseLog(
                application_id=app.id,
                event_type="Email sent",
                summary=f"Approved draft sent to {email.to_addr}",
                old_status=old_status,
                new_status=app.status.value,
                source="Candidate",
                occurred_at=now_iso,
            )
        )
        db.commit()

    return _to_email_read(email)


@router.post("/{application_id}/regenerate", response_model=EmailRead, summary="Regenerate tailored bundle")
def regenerate_application(
    application_id: int,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> EmailRead:
    """Regenerate resume, cover letter, cover sheet, and email draft using active Facts Ledger."""
    app = db.get(Application, application_id)
    if app is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "Application not found.", "details": None},
        )
    active = get_active_ledger(db)
    if active is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "NO_ACTIVE_LEDGER", "message": "Upload a resume first.", "details": None},
        )
    _, ledger_row = active
    job = db.get(Job, app.job_id)
    assert job is not None
    company = db.get(Company, job.company_id)
    assert company is not None
    score = db.execute(
        select(JobScore).where(JobScore.job_id == job.id).order_by(JobScore.id.desc()).limit(1)
    ).scalar_one_or_none()
    if score is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "NO_SCORE", "message": "Job score missing.", "details": None},
        )
    contact = db.get(Contact, app.contact_id) if app.contact_id else None
    profile = db.execute(select(CandidateProfile).limit(1)).scalar_one_or_none()
    gemini = build_llm_client(settings)

    with change_context(db, changed_by=ChangedBy.CANDIDATE, reason="Regenerated application bundle"):
        email_row, _ = generate_application_bundle(
            db=db,
            application=app,
            job=job,
            company=company,
            score=score,
            ledger=ledger_row.ledger_json,
            profile=profile,
            contact=contact,
            data_dir=settings.data_dir,
            mail_provider=build_email_provider(settings),
            send_mode="DRAFT_ONLY",
            max_emails_per_day=settings.max_emails_per_day,
            excluded_companies=profile.excluded_companies_json if profile else [],
            gemini=gemini,
        )
        db.commit()

    return _to_email_read(email_row)


@router.post("/{application_id}/create-outlook-draft", summary="Create draft in local Microsoft Outlook (Draft-Only)")
def create_app_outlook_draft(
    application_id: int,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, object]:
    """Attach Resume, Cover Letter, and JD DOCX into local Outlook Drafts without sending."""
    app = db.get(Application, application_id)
    if app is None:
        raise HTTPException(status_code=404, detail={"code": "NOT_FOUND", "message": "Application not found.", "details": None})
    email = _latest_email_for_app(db, application_id)
    if email is None:
        raise HTTPException(status_code=404, detail={"code": "NOT_FOUND", "message": "Draft email not found.", "details": None})
    docs = db.execute(select(Document).where(Document.application_id == application_id)).scalars().all()
    attach_paths = [
        Path(d.file_path)
        for d in docs
        if d.kind in {DocumentKind.RESUME_DOCX, DocumentKind.RESUME_PDF, DocumentKind.COVER_DOCX, DocumentKind.JD}
    ]
    user_cfg = get_user_search_config(db)
    res = create_outlook_draft(
        to_email=email.to_addr,
        subject=email.subject,
        body_html=email.body,
        attachments=attach_paths or [Path(p) for p in email.attachments_json],
        cc=user_cfg.default_cc,
        bcc=user_cfg.default_bcc,
    )
    if res.success and res.message_id:
        email.provider_message_id = res.message_id
        db.commit()
    sync_to_excel(db, settings.data_dir)
    return {
        "created_in_outlook": res.success,
        "provider": res.provider,
        "message_id": res.message_id or email.provider_message_id or "",
        "error": res.error,
        "workflow_stage": "Draft Ready in Outlook" if email.to_addr else "Needs HR Email",
    }


@router.post("/{application_id}/open-outlook-draft", summary="Display saved draft inside local Microsoft Outlook")
def open_app_outlook_draft(
    application_id: int,
    db: Session = Depends(get_db),
) -> dict[str, object]:
    app = db.get(Application, application_id)
    if app is None:
        raise HTTPException(status_code=404, detail={"code": "NOT_FOUND", "message": "Application not found.", "details": None})
    email = _latest_email_for_app(db, application_id)
    if email is None:
        raise HTTPException(status_code=404, detail={"code": "NOT_FOUND", "message": "Draft email not found.", "details": None})
    return open_outlook_draft(subject=email.subject, entry_id=email.provider_message_id or "")


@router.post("/{application_id}/mark-sent", summary="Manually mark application & draft as Sent")
def mark_app_sent(
    application_id: int,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, object]:
    """Update status to Sent after the user clicks Send manually in Outlook."""
    app = db.get(Application, application_id)
    if app is None:
        raise HTTPException(status_code=404, detail={"code": "NOT_FOUND", "message": "Application not found.", "details": None})
    email = _latest_email_for_app(db, application_id)
    now_iso = utc_now_iso()
    with change_context(db, changed_by=ChangedBy.CANDIDATE, reason="Candidate marked Outlook draft as Sent"):
        old_status = app.status.value
        app.status = ApplicationStatus.APPLIED
        if email is not None:
            email.status = EmailStatus.SENT
            email.sent_at = email.sent_at or now_iso
        if app.contact_id:
            contact = db.get(Contact, app.contact_id)
            if contact:
                contact.last_contacted_at = now_iso
        db.add(
            ResponseLog(
                application_id=app.id,
                event_type="Manual Send Confirmed",
                summary=f"Candidate confirmed sent via Outlook to {email.to_addr if email else 'portal/email'}",
                old_status=old_status,
                new_status=app.status.value,
                source="Candidate",
                occurred_at=now_iso,
            )
        )
        db.commit()
    sync_to_excel(db, settings.data_dir)
    return {"status": app.status.value, "workflow_stage": "Sent", "sent_at": now_iso}
