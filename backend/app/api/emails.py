"""Emails, Replies inbox, and safe artifact file download routers."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, Header, HTTPException, status
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.tools.excel import sync_to_excel
from app.agent.tools.mail import (
    build_email_provider,
    check_outlook_sent_items,
    get_outlook_health,
    initialize_outlook,
)
from app.api.applications import _to_email_read, count_emails_sent_today
from app.api.deps import get_app_settings, get_db, verify_api_key
from app.config import Settings
from app.models import (
    Application,
    ApplicationStatus,
    CandidateProfile,
    ChangedBy,
    Company,
    Contact,
    Document,
    Email,
    EmailKind,
    EmailStatus,
    Job,
    ResponseLog,
    SuppressedAddress,
)
from app.repositories import change_context
from app.schemas.applications import EmailRead, EmailSendRequest, ReplyItemRead
from app.utils.paths import resolve_under_base
from app.utils.time_ist import utc_now_iso

emails_router = APIRouter(
    prefix="/emails",
    tags=["emails"],
    dependencies=[Depends(verify_api_key)],
)

replies_router = APIRouter(
    prefix="/replies",
    tags=["replies"],
    dependencies=[Depends(verify_api_key)],
)

files_router = APIRouter(
    prefix="/files",
    tags=["files"],
    dependencies=[Depends(verify_api_key)],
)


@emails_router.get("/outlook/status", summary="Inspect local Microsoft Outlook availability")
def get_outlook_status() -> dict[str, object]:
    return initialize_outlook()


@emails_router.get("/outlook/health", summary="Diagnostic MAPI health check for local Microsoft Outlook")
def outlook_health_endpoint() -> dict[str, object]:
    return get_outlook_health()


@emails_router.post("/outlook/sync-sent", summary="Detect manually sent drafts in Outlook Sent Items")
def sync_outlook_sent(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, int]:
    sent_items = check_outlook_sent_items()
    if not sent_items:
        return {"matched_sent": 0}
    sent_subjects = {s["subject"].strip().lower() for s in sent_items if s.get("subject")}
    drafts = db.execute(select(Email).where(Email.status == EmailStatus.DRAFT)).scalars().all()
    matched = 0
    now_iso = utc_now_iso()
    with change_context(db, changed_by=ChangedBy.JOBPILOT, reason="Detected sent item in Outlook Sent Items"):
        for em in drafts:
            if em.subject.strip().lower() in sent_subjects:
                em.status = EmailStatus.SENT
                em.sent_at = now_iso
                app = db.get(Application, em.application_id)
                if app and app.status == ApplicationStatus.DRAFTED:
                    app.status = ApplicationStatus.APPLIED
                matched += 1
        db.commit()
    if matched > 0:
        sync_to_excel(db, settings.data_dir)
    return {"matched_sent": matched}


class SuppressionCreateRequest(BaseModel):
    email: str
    reason: str = "manual"
    source: str = "candidate"


@emails_router.get("/suppressions", summary="List suppressed/bounced email addresses (Task 27)")
def list_suppressions(db: Session = Depends(get_db)) -> list[dict[str, object]]:
    rows = db.execute(select(SuppressedAddress).order_by(SuppressedAddress.id.desc())).scalars().all()
    return [
        {"id": r.id, "email": r.email, "reason": r.reason, "source": r.source, "ts": r.ts}
        for r in rows
    ]


@emails_router.post("/suppressions", summary="Add an email address to the suppression list")
def add_suppression(payload: SuppressionCreateRequest, db: Session = Depends(get_db)) -> dict[str, object]:
    cleaned = payload.email.strip().lower()
    if "@" not in cleaned:
        raise HTTPException(
            status_code=400,
            detail={"code": "INVALID_EMAIL", "message": "Valid email required.", "details": None},
        )
    existing = db.execute(
        select(SuppressedAddress).where(SuppressedAddress.email == cleaned).limit(1)
    ).scalar_one_or_none()
    if existing is None:
        existing = SuppressedAddress(
            email=cleaned,
            reason=payload.reason.strip() or "manual",
            source=payload.source.strip() or "candidate",
            ts=utc_now_iso(),
        )
        db.add(existing)
        db.commit()
        db.refresh(existing)
    return {"id": existing.id, "email": existing.email, "reason": existing.reason, "source": existing.source}


@emails_router.delete("/suppressions/{suppression_id}", summary="Remove an address from the suppression list")
def remove_suppression(suppression_id: int, db: Session = Depends(get_db)) -> dict[str, bool]:
    row = db.get(SuppressedAddress, suppression_id)
    if row is not None:
        db.delete(row)
        db.commit()
    return {"deleted": True}


@emails_router.get("/{email_id}", response_model=EmailRead, summary="Preview an email")
def get_email(email_id: int, db: Session = Depends(get_db)) -> EmailRead:
    """Return a single email or draft by ID."""
    email = db.get(Email, email_id)
    if email is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "Email not found.", "details": None},
        )
    return _to_email_read(email)


@emails_router.post("/{email_id}/send", response_model=EmailRead, summary="Send an email after approval")
def send_email_by_id(
    email_id: int,
    payload: EmailSendRequest | None = None,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> EmailRead:
    """Human-approved send for a specific email record."""
    _ = idempotency_key
    email = db.get(Email, email_id)
    if email is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "Email not found.", "details": None},
        )
    if email.status == EmailStatus.SENT:
        return _to_email_read(email)

    with change_context(db, changed_by=ChangedBy.CANDIDATE, reason="Approved email send"):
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
                detail={"code": "MISSING_RECIPIENT", "message": "Recipient required.", "details": None},
            )
        suppressed = db.execute(
            select(SuppressedAddress).where(SuppressedAddress.email == email.to_addr.strip().lower()).limit(1)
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

        if count_emails_sent_today(db) >= settings.max_emails_per_day:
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
        res = provider.send_email(email.to_addr, from_addr, email.subject, email.body, attachments)
        if not res.success:
            email.status = EmailStatus.FAILED
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail={"code": "MAIL_SEND_FAILED", "message": res.error, "details": None},
            )

        now_iso = utc_now_iso()
        email.status = EmailStatus.SENT
        email.sent_at = now_iso
        email.provider_message_id = res.message_id
        email.thread_id = res.thread_id

        app = db.get(Application, email.application_id)
        if app is not None:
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
                    summary=f"Sent {email.kind.value} to {email.to_addr}",
                    old_status=old_status,
                    new_status=app.status.value,
                    source="Candidate",
                    occurred_at=now_iso,
                )
            )
        db.commit()

    return _to_email_read(email)


@replies_router.get("", response_model=list[ReplyItemRead], summary="List classified recruiter replies")
def list_replies(db: Session = Depends(get_db)) -> list[ReplyItemRead]:
    """Return inbound reply/bounce events paired with suggested reply drafts."""
    logs = db.execute(
        select(ResponseLog)
        .where(ResponseLog.event_type.in_(["Reply received", "Bounce"]))
        .order_by(ResponseLog.id.desc())
    ).scalars().all()

    items: list[ReplyItemRead] = []
    for log in logs:
        app = db.get(Application, log.application_id)
        if app is None:
            continue
        job = db.get(Job, app.job_id)
        company = db.get(Company, job.company_id) if job else None
        draft = db.execute(
            select(Email)
            .where(
                Email.application_id == app.id,
                Email.kind == EmailKind.REPLY_DRAFT,
                Email.status == EmailStatus.DRAFT,
            )
            .order_by(Email.id.desc())
            .limit(1)
        ).scalar_one_or_none()
        items.append(
            ReplyItemRead(
                id=log.id,
                application_id=app.id,
                company_name=company.name if company else "",
                job_title=job.title if job else "",
                event_type=log.event_type,
                from_addr=log.from_addr,
                summary=log.summary,
                occurred_at=log.occurred_at,
                next_action=log.next_action,
                suggested_draft=_to_email_read(draft) if draft else None,
            )
        )
    return items


@replies_router.post("/{reply_id}/handled", response_model=dict, summary="Mark reply handled")
def mark_reply_handled(reply_id: int, db: Session = Depends(get_db)) -> dict[str, str]:
    """Mark a reply ResponseLog entry as handled by candidate."""
    log = db.get(ResponseLog, reply_id)
    if log is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "Reply event not found.", "details": None},
        )
    log.next_action = "Handled"
    db.commit()
    return {"status": "handled"}


@files_router.get("", summary="Download artifact file by path safely")
def download_file_by_path(
    path: str,
    settings: Settings = Depends(get_app_settings),
) -> FileResponse:
    """Serve an artifact file inside DATA_DIR by path with traversal protection (used for .eml drafts)."""
    try:
        safe_path = resolve_under_base(settings.data_dir, Path(path).resolve())
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "FORBIDDEN_PATH", "message": "Invalid file path.", "details": None},
        ) from exc

    if not safe_path.exists() or not safe_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "FILE_MISSING", "message": "File missing on disk.", "details": None},
        )
    return FileResponse(path=safe_path, filename=safe_path.name)


@files_router.get("/{doc_id}", summary="Download artifact file safely")
def download_document(
    doc_id: int,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> FileResponse:
    """Serve a tracked document inside DATA_DIR with path-traversal protection."""
    doc = db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "Document not found.", "details": None},
        )
    try:
        safe_path = resolve_under_base(settings.data_dir, Path(doc.file_path).resolve())
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "FORBIDDEN_PATH", "message": "Invalid document path.", "details": None},
        ) from exc

    if not safe_path.exists() or not safe_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "FILE_MISSING", "message": "Document file missing on disk.", "details": None},
        )
    return FileResponse(path=safe_path, filename=safe_path.name)
