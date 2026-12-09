"""Emails, Replies inbox, and safe artifact file download routers."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, Header, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.tools.mail import build_email_provider
from app.api.applications import _to_email_read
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
