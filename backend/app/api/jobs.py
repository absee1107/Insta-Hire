"""Jobs listing and detail API endpoints."""

from __future__ import annotations

import logging
import re
import sys
import traceback
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.tools.excel import sync_to_excel
from app.agent.tools.mail import (
    MailDispatchResult,
    build_email_provider,
    create_outlook_draft,
    is_allowed_smtp_recipient,
    send_smtp_via_fastapi_mail,
)
from app.api.deps import get_app_settings, get_db, verify_api_key
from app.config import Settings
from app.models import (
    Application,
    ApplicationStatus,
    AtsReport,
    CandidateProfile,
    ChangedBy,
    Company,
    CompanyBrief,
    ConfidenceLevel,
    Contact,
    Document,
    DocumentKind,
    Email,
    EmailAccount,
    EmailDirection,
    EmailStatus,
    Job,
    JobScore,
    JobStatus,
    PortalApplyStatus,
    ResponseLog,
    SalaryBenchmark,
    SuppressedAddress,
)
from app.repositories import change_context
from app.schemas.common import PaginatedResponse
from app.schemas.jobs import JobDetailRead, JobListItem, JobScoreRead
from app.services.contact_discovery import (
    build_public_contact_search,
    discover_contact_for_job,
    upsert_contact,
)
from app.services.facts_ledger import get_active_ledger
from app.services.llm_client import build_llm_client
from app.services.token_crypto import decrypt_token_payload
from app.services.tailoring import (
    build_application_email_text,
    generate_application_bundle,
    render_user_template,
)
from app.services.user_config import get_user_search_config
from app.utils.time_ist import utc_now_iso

router = APIRouter(
    prefix="/jobs",
    tags=["jobs"],
    dependencies=[Depends(verify_api_key)],
)


logger = logging.getLogger(__name__)
_VALID_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _resolve_attachment_path(file_path: str, data_dir: Path) -> Path | None:
    """Resolve stored relative or absolute artifact paths to an existing file on disk."""
    raw = Path(file_path)
    candidates = [
        raw,
        data_dir.parent / raw,
        data_dir / raw,
    ]
    for cand in candidates:
        try:
            resolved = cand.resolve()
            if resolved.exists() and resolved.is_file():
                return resolved
        except Exception:
            continue
    return None


def _latest_score(db: Session, job_id: int) -> JobScore | None:
    return db.execute(
        select(JobScore).where(JobScore.job_id == job_id).order_by(JobScore.id.desc()).limit(1)
    ).scalar_one_or_none()


def _job_workflow_meta(db: Session, job: Job) -> tuple[int | None, str | None, str]:
    app_row = db.execute(
        select(Application).where(Application.job_id == job.id).limit(1)
    ).scalar_one_or_none()
    if app_row is None:
        return None, None, "Ready_For_Draft" if job.status == JobStatus.SHORTLISTED else "Discovered"

    contact = db.get(Contact, app_row.contact_id) if app_row.contact_id else None
    email = db.execute(
        select(Email)
        .where(Email.application_id == app_row.id, Email.direction == EmailDirection.OUT)
        .order_by(Email.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    rec_email = (contact.email if contact else None) or (email.to_addr if email and email.to_addr else None)
    if (email and email.status == EmailStatus.SENT) or app_row.status in {
        ApplicationStatus.APPLIED,
        ApplicationStatus.RESPONDED,
        ApplicationStatus.INTERVIEW,
        ApplicationStatus.OFFER,
    }:
        return app_row.id, rec_email, "Sent"
    if not rec_email or "Needs_Email_Manual_Entry" in (app_row.remarks or ""):
        return app_row.id, rec_email, "Needs_Email_Manual_Entry"
    if "Draft_Popup_Opened" in (app_row.remarks or ""):
        return app_row.id, rec_email, "Draft_Popup_Opened"
    if email and email.status == EmailStatus.DRAFT:
        return app_row.id, rec_email, "Ready_For_Draft"
    return app_row.id, rec_email, "Ready_For_Draft"


def _job_email_source(
    db: Session,
    job: Job,
) -> tuple[str | None, str | None, str | None, str]:
    application = db.execute(
        select(Application).where(Application.job_id == job.id).limit(1)
    ).scalar_one_or_none()
    contact = db.get(Contact, application.contact_id) if application and application.contact_id else None
    if application is None:
        return None, None, None, "Needs_Manual_Email"

    source_names = {
        "jd": "JD",
        "company_site": "career_page",
        "generic_company": "career_page",
        "public_web_search": "web_search",
        "whois": "whois",
        "manual_entry": "manual_entry",
    }
    raw_source = application.email_source or (contact.source_type if contact else "")
    source = source_names.get(raw_source.lower(), raw_source or None)
    raw_url = application.source_email_url or (contact.source_url if contact else "")
    source_url = raw_url if source != "manual_entry" and raw_url else None
    raw_confidence = application.email_confidence or (contact.confidence if contact else None)
    confidence = (
        raw_confidence.value
        if isinstance(raw_confidence, ConfidenceLevel)
        else str(raw_confidence) if raw_confidence else None
    )
    verified_sources = {"JD", "career_page", "web_search", "whois"}
    discovery_status = "FOUND" if source in verified_sources and source_url else "Needs_Manual_Email"
    return source, source_url, confidence, discovery_status


@router.get("", response_model=PaginatedResponse[JobListItem], summary="List and filter jobs")
def list_jobs(
    status_filter: JobStatus | None = Query(default=None, alias="status"),
    min_score: int | None = Query(default=None, ge=0, le=100),
    q: str | None = Query(default=None),
    source: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> PaginatedResponse[JobListItem]:
    """Return paginated jobs filtered by status, min_score, text query, and source."""
    stmt = select(Job, Company.name).join(Company, Job.company_id == Company.id)

    if status_filter is not None:
        stmt = stmt.where(Job.status == status_filter)
    if source:
        stmt = stmt.where(Job.source_portal == source)
    if q:
        like_q = f"%{q.strip()}%"
        stmt = stmt.where(
            Job.title.ilike(like_q) | Company.name.ilike(like_q) | Job.location.ilike(like_q)
        )

    rows = db.execute(stmt.order_by(Job.id.desc())).all()
    items: list[JobListItem] = []
    for job, company_name in rows:
        score = _latest_score(db, job.id)
        if min_score is not None and (score is None or score.total < min_score):
            continue
        app_id, rec_email, stage = _job_workflow_meta(db, job)
        email_source, source_email_url, email_confidence, email_discovery_status = _job_email_source(db, job)
        items.append(
            JobListItem(
                id=job.id,
                source_portal=job.source_portal,
                source_job_id=job.source_job_id,
                url=job.url,
                company_id=job.company_id,
                company_name=company_name,
                title=job.title,
                location=job.location,
                work_mode=job.work_mode,
                exp_min=job.exp_min,
                exp_max=job.exp_max,
                salary_text=job.salary_text,
                posted_at=job.posted_at,
                apply_method=job.apply_method,
                status=job.status.value,
                fit_score=score.total if score else None,
                ats_score=job.ats_score,
                resume_variant=job.resume_variant,
                benchmark_p50=job.benchmark_p50,
                outcome=job.outcome,
                decision=score.decision.value if score else None,
                application_id=app_id,
                recruiter_email=rec_email,
                source_job_url=job.url,
                source_job_date=job.posted_at,
                email_source=email_source,
                source_email_url=source_email_url,
                email_confidence=email_confidence,
                email_discovery_status=email_discovery_status,
                workflow_stage=stage,
                created_at=job.created_at,
            )
        )

    total = len(items)
    start = (page - 1) * size
    paged = items[start : start + size]
    return PaginatedResponse[JobListItem](items=paged, total=total, page=page, size=size)


@router.get("/{job_id}", response_model=JobDetailRead, summary="Get job detail and score")
def get_job_detail(job_id: int, db: Session = Depends(get_db)) -> JobDetailRead:
    """Return full JD, extracted keywords, and latest score breakdown."""
    row = db.execute(
        select(Job, Company.name).join(Company, Job.company_id == Company.id).where(Job.id == job_id)
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": f"Job {job_id} not found.", "details": None},
        )
    job, company_name = row
    score = _latest_score(db, job.id)
    app_id, rec_email, stage = _job_workflow_meta(db, job)
    email_source, source_email_url, email_confidence, email_discovery_status = _job_email_source(db, job)
    brief = db.get(CompanyBrief, job.id)
    bench = db.execute(
        select(SalaryBenchmark).where(SalaryBenchmark.job_id == job.id).limit(1)
    ).scalar_one_or_none()
    ats_rows = db.execute(
        select(AtsReport).where(AtsReport.job_id == job.id).order_by(AtsReport.id.asc())
    ).scalars().all()

    score_read = (
        JobScoreRead(
            id=score.id,
            total=score.total,
            skills=score.skills,
            seniority=score.seniority,
            domain=score.domain,
            location=score.location,
            quality=score.quality,
            penalties=score.penalties_json,
            matched=score.matched_json,
            gaps=score.gaps_json,
            decision=score.decision.value,
            reason=score.reason,
        )
        if score
        else None
    )

    return JobDetailRead(
        id=job.id,
        source_portal=job.source_portal,
        source_job_id=job.source_job_id,
        url=job.url,
        company_id=job.company_id,
        company_name=company_name,
        title=job.title,
        location=job.location,
        work_mode=job.work_mode,
        exp_min=job.exp_min,
        exp_max=job.exp_max,
        salary_text=job.salary_text,
        posted_at=job.posted_at,
        apply_method=job.apply_method,
        status=job.status.value,
        fit_score=score.total if score else None,
        ats_score=job.ats_score,
        resume_variant=job.resume_variant,
        benchmark_p50=job.benchmark_p50,
        outcome=job.outcome,
        decision=score.decision.value if score else None,
        application_id=app_id,
        recruiter_email=rec_email,
        source_job_url=job.url,
        source_job_date=job.posted_at,
        email_source=email_source,
        source_email_url=source_email_url,
        email_confidence=email_confidence,
        email_discovery_status=email_discovery_status,
        workflow_stage=stage,
        created_at=job.created_at,
        jd_text=job.jd_text,
        keywords=job.keywords_json,
        score=score_read,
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
    )


class JobOutlookDraftRequest(BaseModel):
    to_addr: str | None = None


class JobSmtpSendRequest(BaseModel):
    to_addr: str | None = None
    confirm_send: bool = False
    subject_override: str | None = None
    body_override: str | None = None


def _find_doc(docs: list[Document], kind: DocumentKind, data_dir: Path) -> Path | None:
    for d in docs:
        if d.kind == kind:
            resolved = _resolve_attachment_path(d.file_path, data_dir)
            if resolved is not None:
                return resolved
    return None


def _prepare_job_outreach_context(
    job_id: int,
    override_to: str | None,
    db: Session,
    settings: Settings,
) -> dict[str, object]:
    """Validate score/ledger/attachments/recipient cleanly for both Outlook Draft & SMTP Send."""
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail={"code": "NOT_FOUND", "message": "Job not found.", "details": None})
    company = db.get(Company, job.company_id)
    assert company is not None
    score = _latest_score(db, job.id)
    if score is None:
        raise HTTPException(
            status_code=400,
            detail={"code": "MISSING_SCORE", "message": "Score this job before creating a draft.", "details": None},
        )

    profile = db.execute(select(CandidateProfile).limit(1)).scalar_one_or_none()
    cand_name = (profile.full_name if profile and profile.full_name else "Shashank Abhishek").strip()
    active = get_active_ledger(db)
    if active is None:
        raise HTTPException(
            status_code=400,
            detail={"code": "NO_ACTIVE_LEDGER", "message": "Upload a resume first.", "details": None},
        )
    _, ledger_row = active

    app_row = db.execute(select(Application).where(Application.job_id == job.id).limit(1)).scalar_one_or_none()
    if app_row is None:
        discovered = discover_contact_for_job(
            job.jd_text,
            job.url,
            company,
            fetch_company_site=(
                settings.app_env != "test" and bool(company.website or company.domain)
            ),
            web_search_fn=build_public_contact_search(
                settings.search_provider,
                settings.search_api_key.get_secret_value(),
                settings.google_cse_cx,
            ),
            enable_whois=settings.app_env != "test",
        )
        contact = upsert_contact(db, company.id, discovered) if discovered else None
        app_row = Application(
            job_id=job.id,
            contact_id=contact.id if contact else None,
            status=ApplicationStatus.DRAFTED,
            portal_apply=PortalApplyStatus.NOT_NEEDED if contact else PortalApplyStatus.MANUAL_NEEDED,
            email_source=discovered.source_type if discovered else None,
            source_email_url=discovered.source_url if discovered else None,
            email_confidence=discovered.confidence if discovered else None,
        )
        db.add(app_row)
        db.commit()
    else:
        contact = db.get(Contact, app_row.contact_id) if app_row.contact_id else None

    override_email = (override_to or "").strip()
    if override_email and _VALID_EMAIL_RE.match(override_email):
        if contact is None or contact.email.lower() != override_email.lower():
            existing_c = db.execute(
                select(Contact).where(Contact.email == override_email.lower())
            ).scalar_one_or_none()
            if existing_c is None:
                existing_c = Contact(
                    company_id=company.id,
                    name="Hiring Contact",
                    title="Recruiter",
                    email=override_email.lower(),
                    source_url="",
                    source_type="manual_entry",
                    confidence=ConfidenceLevel.NONE,
                    is_valid=True,
                )
                db.add(existing_c)
                db.flush()
            contact = existing_c
            app_row.contact_id = contact.id
            app_row.email_source = "manual_entry"
            app_row.source_email_url = None
            app_row.email_confidence = ConfidenceLevel.NONE
            db.commit()

    docs = db.execute(select(Document).where(Document.application_id == app_row.id)).scalars().all()
    resume_doc = _find_doc(docs, DocumentKind.RESUME_DOCX, settings.data_dir)
    cover_doc = _find_doc(docs, DocumentKind.COVER_DOCX, settings.data_dir)
    if resume_doc is None or cover_doc is None:
        try:
            generate_application_bundle(
                db=db,
                application=app_row,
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
                gemini=build_llm_client(settings),
            )
            db.flush()
        except Exception as exc:
            logger.error("[OUTLOOK BUNDLE ERROR] job_id=%s\n%s", job_id, traceback.format_exc())
            raise HTTPException(
                status_code=400,
                detail={"code": "BUNDLE_GENERATION_FAILED", "message": f"Draft bundle error: {exc}", "details": None},
            ) from exc
        docs = db.execute(select(Document).where(Document.application_id == app_row.id)).scalars().all()
        resume_doc = _find_doc(docs, DocumentKind.RESUME_DOCX, settings.data_dir)
        cover_doc = _find_doc(docs, DocumentKind.COVER_DOCX, settings.data_dir)

    if resume_doc is None or cover_doc is None:
        raise HTTPException(
            status_code=400,
            detail={
                "code": "MISSING_ATTACHMENTS",
                "message": "Missing tailored Resume or Cover Letter attachments on disk.",
                "details": None,
            },
        )

    email_row = db.execute(
        select(Email)
        .where(Email.application_id == app_row.id, Email.direction == EmailDirection.OUT)
        .order_by(Email.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    to_email = override_email or (contact.email if contact else "") or (email_row.to_addr if email_row else "")

    if not to_email or not _VALID_EMAIL_RE.match(to_email):
        with change_context(db, changed_by=ChangedBy.JOBPILOT, reason="Blocked outreach: missing HR email"):
            app_row.remarks = "Needs_Email_Manual_Entry"
            db.commit()
        sync_to_excel(db, settings.data_dir)
        raise HTTPException(
            status_code=400,
            detail={
                "code": "MISSING_RECIPIENT",
                "message": "Missing recipient email. Updated status to Needs_Email_Manual_Entry.",
                "details": None,
            },
        )

    expected_subject = f"Application for {job.title} - {cand_name}"
    brief = db.get(CompanyBrief, job.id)
    outreach_angle = str((brief.brief_json or {}).get("outreach_angle", "")) if brief else ""
    _, regen_body = build_application_email_text(
        job=job,
        company=company,
        ledger=ledger_row.ledger_json,
        profile=profile,
        contact=contact,
        matched_skills=score.matched_json,
        outreach_angle=outreach_angle,
    )
    user_cfg = get_user_search_config(db)
    body = email_row.body if (email_row and company.name.lower() in email_row.body.lower()) else regen_body
    if user_cfg.email_body_template.strip() and not (email_row and email_row.body.strip()):
        body = render_user_template(
            user_cfg.email_body_template,
            {
                "company": company.name,
                "role": job.title,
                "candidate_name": cand_name,
                "skills": ", ".join(score.matched_json[:6]) or "Generative AI, Databricks, Power BI, SQL",
                "notice_days": str(profile.notice_days if profile else 30),
                "salutation": contact.name.strip() if contact and contact.name.strip() else "Hiring Team",
                "hook": outreach_angle or f"Applying for {job.title} at {company.name}.",
            },
        )
    return {
        "job": job,
        "company": company,
        "profile": profile,
        "app_row": app_row,
        "contact": contact,
        "email_row": email_row,
        "to_email": to_email,
        "subject": expected_subject,
        "body": body,
        "attachments": [resume_doc.resolve(), cover_doc.resolve()],
        "user_cfg": user_cfg,
    }


@router.post(
    "/{job_id}/create-outlook-draft",
    summary="Task 24: Validate recipient + tailored attachments and open Outlook Draft (Item.Display)",
)
def create_job_outlook_draft(
    job_id: int,
    payload: JobOutlookDraftRequest | None = None,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, object]:
    """Enforce strict Task 24 guardrails and display composed draft in local Outlook without sending."""
    prep = _prepare_job_outreach_context(job_id, payload.to_addr if payload else None, db, settings)
    app_row: Application = prep["app_row"]  # type: ignore[assignment]
    email_row: Email | None = prep["email_row"]  # type: ignore[assignment]
    to_email = str(prep["to_email"])
    subject = str(prep["subject"])
    body = str(prep["body"])
    attachments: list[Path] = prep["attachments"]  # type: ignore[assignment]
    user_cfg = prep["user_cfg"]

    try:
        res = create_outlook_draft(
            to_email=to_email,
            subject=subject,
            body_html=body,
            attachments=attachments,
            display=True,
            cc=user_cfg.default_cc,  # type: ignore[attr-defined]
            bcc=user_cfg.default_bcc,  # type: ignore[attr-defined]
        )
    except Exception as exc:
        logger.error("[OUTLOOK ERROR] job_id=%s\n%s", job_id, traceback.format_exc())
        raise HTTPException(
            status_code=400,
            detail={
                "code": "OUTLOOK_ERROR",
                "message": f"Outlook Error: {exc}. Check backend logs for details.",
                "details": None,
            },
        ) from exc

    eml_path_str = ""
    if not res.success and sys.platform == "win32" and settings.mail_provider == "outlook":
        logger.error("[OUTLOOK COM ERROR] job_id=%s err=%s", job_id, res.error)
        raise HTTPException(
            status_code=400,
            detail={
                "code": "OUTLOOK_COM_ERROR",
                "message": f"Outlook Error: {res.error}. Ensure desktop Outlook is open and pywin32 is installed.",
                "details": None,
            },
        )

    if not res.success:
        # On Linux/Cloud Run, fall back to Gmail Draft (if OAuth configured) or a downloadable .eml draft with attachments
        from app.agent.tools.mail import GmailEmailProvider, save_email_eml_and_txt

        gmail_tok = settings.effective_gmail_token_file
        if (
            (settings.mail_provider == "gmail" or sys.platform != "win32")
            and gmail_tok.exists()
        ):
            profile_for_from: CandidateProfile | None = prep["profile"]  # type: ignore[assignment]
            gmail_from = (
                profile_for_from.email
                if profile_for_from and profile_for_from.email
                else settings.smtp_user or ""
            )
            gmail_res = GmailEmailProvider(
                gmail_tok, verify_refresh=(settings.app_env != "test")
            ).create_draft(
                to_addr=to_email,
                from_addr=gmail_from,
                subject=subject,
                body=body,
                attachments=attachments,
            )
            if gmail_res.success:
                res = gmail_res

        if not res.success:
            profile: CandidateProfile | None = prep["profile"]  # type: ignore[assignment]
            from_addr = (profile.email if profile and profile.email else settings.smtp_user or "")
            draft_folder = Path(app_row.folder_path) if app_row.folder_path else (settings.applications_dir / "Drafts" / f"job_{job_id}")
            eml_file, _ = save_email_eml_and_txt(
                job_folder=draft_folder,
                base_name="04_Email_Draft_or_Sent",
                to_addr=to_email,
                from_addr=from_addr,
                subject=subject,
                body=body,
                attachments=attachments,
            )
            eml_path_str = str(eml_file)
            res = MailDispatchResult(success=False, provider="eml_draft", message_id=f"eml-{job_id}")

    with change_context(db, changed_by=ChangedBy.CANDIDATE, reason="Opened or exported email draft"):
        if email_row is not None:
            email_row.to_addr = to_email
            email_row.subject = subject
            email_row.body = body
            email_row.attachments_json = [str(p) for p in attachments]
            if res.message_id:
                email_row.provider_message_id = res.message_id
        app_row.remarks = "Draft_Popup_Opened"
        db.add(
            ResponseLog(
                application_id=app_row.id,
                event_type="Draft Popup Opened",
                summary=f"Email draft prepared ({res.provider}) for {to_email} (not sent)",
                old_status=app_row.status.value,
                new_status="Draft_Popup_Opened",
                source="Candidate",
                occurred_at=utc_now_iso(),
            )
        )
        db.commit()

    sync_to_excel(db, settings.data_dir)
    return {
        "status": "Draft_Popup_Opened",
        "workflow_stage": "Draft_Popup_Opened",
        "opened_in_outlook": res.success,
        "provider": res.provider,
        "application_id": app_row.id,
        "email_id": email_row.id if email_row else None,
        "to_addr": to_email,
        "subject": subject,
        "attachments": [str(p) for p in attachments],
        "eml_path": eml_path_str,
        "message": (
            "Outlook Draft Opened. Please review and send."
            if res.success
            else "Cloud draft prepared! Downloading .eml draft (open it in Outlook/Mail to review & send)."
        ),
    }


@router.post(
    "/{job_id}/send-smtp",
    summary="Task 27: Directly send application with Resume & Cover Letter via SMTP after confirmation",
)
async def send_job_via_smtp(
    job_id: int,
    payload: JobSmtpSendRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, object]:
    """Enforce Task 27 safeguards (domain check, daily cap, confirmation, suppression list) & send via fastapi-mail."""
    if not payload.confirm_send:
        raise HTTPException(
            status_code=400,
            detail={
                "code": "CONFIRMATION_REQUIRED",
                "message": "Explicit user confirmation (`confirm_send: true`) is required before sending via SMTP.",
                "details": None,
            },
        )

    prep = _prepare_job_outreach_context(job_id, payload.to_addr, db, settings)
    app_row: Application = prep["app_row"]  # type: ignore[assignment]
    contact: Contact | None = prep["contact"]  # type: ignore[assignment]
    email_row: Email | None = prep["email_row"]  # type: ignore[assignment]
    profile: CandidateProfile | None = prep["profile"]  # type: ignore[assignment]
    to_email = str(prep["to_email"])
    subject = (payload.subject_override or "").strip() or str(prep["subject"])
    body = (payload.body_override or "").strip() or str(prep["body"])
    attachments: list[Path] = prep["attachments"]  # type: ignore[assignment]
    user_cfg = prep["user_cfg"]

    suppressed = db.execute(
        select(SuppressedAddress).where(SuppressedAddress.email == to_email.lower()).limit(1)
    ).scalar_one_or_none()
    if suppressed is not None:
        raise HTTPException(
            status_code=400,
            detail={
                "code": "SUPPRESSED_RECIPIENT",
                "message": f"Recipient '{to_email}' is on the suppression list ({suppressed.reason}).",
                "details": None,
            },
        )

    allowed_ok, allowed_reason = is_allowed_smtp_recipient(
        to_email,
        source_type=contact.source_type if contact else "",
        is_valid=contact.is_valid if contact else True,
    )
    if not allowed_ok:
        raise HTTPException(
            status_code=400,
            detail={"code": "INVALID_RECRUITER_DOMAIN", "message": allowed_reason, "details": None},
        )

    today_prefix = utc_now_iso()[:10]
    daily_sent_count = len(
        db.execute(
            select(Email).where(
                Email.direction == EmailDirection.OUT,
                Email.status == EmailStatus.SENT,
                Email.sent_at.like(f"{today_prefix}%"),
            )
        ).scalars().all()
    )
    cap = min(settings.max_emails_per_day, max(1, user_cfg.daily_limit))  # type: ignore[attr-defined]
    if daily_sent_count >= cap:
        raise HTTPException(
            status_code=429,
            detail={
                "code": "DAILY_SEND_CAP_REACHED",
                "message": f"Daily SMTP send cap reached ({daily_sent_count}/{cap}).",
                "details": None,
            },
        )

    smtp_host = settings.mail_server or settings.smtp_host
    smtp_port = settings.smtp_port
    smtp_user = settings.mail_username or settings.smtp_user
    smtp_pass = settings.mail_password.get_secret_value() or settings.smtp_pass.get_secret_value()
    from_addr = settings.mail_from or (profile.email if profile and profile.email else smtp_user)

    # Prefer the user's connected encrypted account from Settings -> Email & Account (Gmail first).
    for acct_id in ("gmail", "outlook_local"):
        acct = db.get(EmailAccount, acct_id)
        if acct is not None and acct.status == "Connected" and acct.token_encrypted:
            try:
                tok = decrypt_token_payload(
                    acct.token_encrypted, settings.api_key.get_secret_value()
                )
                if tok.get("mode") == "direct_app_password" and tok.get("app_password"):
                    smtp_host = str(tok["smtp_host"])
                    smtp_port = int(tok["smtp_port"])
                    smtp_user = str(tok["email"])
                    smtp_pass = str(tok["app_password"])
                    from_addr = str(tok["email"])
                    break
            except Exception as exc:
                logger.warning("Could not decrypt %s credentials for SMTP send: %s", acct_id, exc)

    if not (smtp_host and smtp_user and smtp_pass) and settings.app_env != "test" and sys.platform == "win32":
        from app.agent.tools.mail import OutlookComProvider, get_outlook_health

        o_health = get_outlook_health()
        if o_health.get("outlook_running") and o_health.get("logged_in"):
            res = OutlookComProvider().send_email(
                to_addr=to_email,
                from_addr=str(o_health.get("account_email") or from_addr),
                subject=subject,
                body=body,
                attachments=attachments,
            )
        else:
            res = MailDispatchResult(
                success=False,
                provider="none",
                error=(
                    "No email credentials connected. Open Settings → Email & Account to connect "
                    "Gmail (App Password) or sign into Local Outlook Desktop."
                ),
            )
    else:
        res = await send_smtp_via_fastapi_mail(
            to_addr=to_email,
            subject=subject,
            html_body=body,
            attachments=attachments,
            smtp_host=smtp_host,
            smtp_port=smtp_port,
            smtp_user=smtp_user,
            smtp_pass=smtp_pass,
            from_addr=from_addr,
            cc=[user_cfg.default_cc] if user_cfg.default_cc else None,  # type: ignore[attr-defined]
            bcc=[user_cfg.default_bcc] if user_cfg.default_bcc else None,  # type: ignore[attr-defined]
        )
    if not res.success:
        raise HTTPException(
            status_code=400,
            detail={
                "code": "SMTP_SEND_FAILED",
                "message": f"SMTP send failed: {res.error}",
                "details": None,
            },
        )

    now_iso = utc_now_iso()
    with change_context(db, changed_by=ChangedBy.CANDIDATE, reason="Confirmed direct SMTP send (Task 27)"):
        if email_row is None:
            email_row = Email(
                application_id=app_row.id,
                direction=EmailDirection.OUT,
                kind=EmailKind.APPLICATION,
                to_addr=to_email,
                subject=subject,
                body=body,
                attachments_json=[str(p) for p in attachments],
                status=EmailStatus.SENT,
                provider_message_id=res.message_id,
                sent_at=now_iso,
            )
            db.add(email_row)
        else:
            email_row.to_addr = to_email
            email_row.subject = subject
            email_row.body = body
            email_row.attachments_json = [str(p) for p in attachments]
            email_row.status = EmailStatus.SENT
            email_row.provider_message_id = res.message_id
            email_row.sent_at = now_iso

        old_status = app_row.status.value
        app_row.status = ApplicationStatus.APPLIED
        app_row.remarks = "Sent_Via_SMTP"
        if contact is not None:
            contact.last_contacted_at = now_iso
        db.add(
            ResponseLog(
                application_id=app_row.id,
                event_type="Email sent",
                summary=f"Sent directly via SMTP to {to_email}",
                old_status=old_status,
                new_status=app_row.status.value,
                source="Candidate",
                occurred_at=now_iso,
            )
        )
        db.commit()

    sync_to_excel(db, settings.data_dir)
    return {
        "status": "Sent",
        "workflow_stage": "Sent",
        "provider": res.provider,
        "to_addr": to_email,
        "subject": subject,
        "attachments": [p.name for p in attachments],
        "daily_sent_count": daily_sent_count + 1,
        "daily_cap": cap,
        "message": f"Email sent directly via SMTP to {to_email}.",
    }


@router.post("/{job_id}/discard-draft", summary="Task 24: Discard an unreviewed Outlook draft")
def discard_job_draft(
    job_id: int,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, str]:
    app_row = db.execute(select(Application).where(Application.job_id == job_id).limit(1)).scalar_one_or_none()
    if app_row is None:
        raise HTTPException(status_code=404, detail={"code": "NOT_FOUND", "message": "Application not found.", "details": None})
    with change_context(db, changed_by=ChangedBy.CANDIDATE, reason="Candidate discarded Outlook draft"):
        app_row.remarks = "Ready_For_Draft (Prior draft discarded)"
        db.commit()
    sync_to_excel(db, settings.data_dir)
    return {"status": "Ready_For_Draft", "workflow_stage": "Ready_For_Draft"}


@router.post(
    "/{job_id}/find-contact",
    summary="Search JD, company website, and public web for verified HR/recruiter email",
)
def find_job_contact(
    job_id: int,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, object]:
    """Discover a real, source-verified recruiter/HR email (never guesses firstname.lastname)."""
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "Job not found.", "details": None},
        )
    company = db.get(Company, job.company_id)
    company_name = company.name if company else ""
    company_domain = (company.domain if company else "") or ""

    query_text = f'"{company_name}" ("hr@" OR "careers@" OR "recruiter" OR "talent acquisition") email'
    google_search_url = f"https://www.google.com/search?q={quote(query_text)}"
    if company_domain:
        site_query = f'site:{company_domain} ("careers" OR "hr" OR "recruiting" OR "contact") email'
        google_search_url = f"https://www.google.com/search?q={quote(site_query)}"

    discovered = None
    if company is not None:
        try:
            web_search_fn = build_public_contact_search(
                settings.search_provider,
                settings.search_api_key.get_secret_value(),
                settings.google_cse_cx,
            )
            discovered = discover_contact_for_job(
                db,
                job,
                company,
                web_search_fn=web_search_fn,
                enable_whois=(settings.app_env != "test"),
            )
        except Exception as exc:
            logger.warning("Contact discovery failed for job %s: %s", job_id, exc)

    if discovered is None:
        return {
            "found": False,
            "email": "",
            "source_type": "",
            "source_url": "",
            "confidence": "NONE",
            "search_url": google_search_url,
            "message": (
                f"No public verified HR email found automatically for {company_name}. "
                "Use the Search Google button to locate a public recruiter address."
            ),
        }

    saved = upsert_contact(db, company.id, discovered) if company is not None else None
    app_row = db.execute(select(Application).where(Application.job_id == job.id).limit(1)).scalar_one_or_none()
    if app_row is not None and saved is not None:
        with change_context(db, changed_by=ChangedBy.JOBPILOT, reason="Discovered verified recruiter email"):
            app_row.contact_id = saved.id
            app_row.email_source = discovered.source_type
            app_row.source_email_url = discovered.source_url
            app_row.email_confidence = discovered.confidence
            db.commit()

    return {
        "found": True,
        "email": discovered.email,
        "source_type": discovered.source_type,
        "source_url": discovered.source_url,
        "confidence": discovered.confidence.value,
        "search_url": google_search_url,
        "message": f"Found {discovered.email} ({discovered.source_type}, {discovered.confidence.value}).",
    }
