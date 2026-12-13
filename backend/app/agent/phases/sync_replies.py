"""Phase 1: Sync recruiter replies, classify, create draft replies, and 7-day follow-ups."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select

from app.agent.phases import RunContext
from app.agent.tools.mail import classify_reply_text
from app.models import (
    Application,
    ApplicationStatus,
    ChangedBy,
    Company,
    ConfidenceLevel,
    Contact,
    Document,
    DocumentKind,
    Email,
    EmailDirection,
    EmailKind,
    EmailStatus,
    Job,
    ResponseLog,
    SuppressedAddress,
)
from app.repositories import change_context
from app.services.feedback_engine import mark_stale_no_response_jobs
from app.utils.hashing import sha256_file
from app.utils.paths import non_overwriting_path, sanitize_segment
from app.utils.time_ist import format_ist, utc_now, utc_now_iso


def _draft_reply_body(classification: str, company: str, job_title: str, full_name: str) -> str:
    if classification in {"Interested", "Interview_Request"}:
        return (
            f"Thank you for reaching out regarding the {job_title} role at {company}. "
            f"I remain very interested and would be glad to speak.\n\n"
            f"CANDIDATE TO CONFIRM AVAILABILITY SLOTS:\n"
            f"- Option 1: [Day/Time IST]\n"
            f"- Option 2: [Day/Time IST]\n\n"
            f"Please let me know what works best.\n\nRegards,\n{full_name}"
        )
    if classification == "Info_Request":
        return (
            f"CANDIDATE TO CONFIRM ANY UNLISTED DETAILS BEFORE SENDING.\n\n"
            f"Thank you for your note regarding the {job_title} position at {company}. "
            f"Please find the requested details below:\n- [Confirm item from Facts Ledger]\n\n"
            f"Regards,\n{full_name}"
        )
    return (
        f"Thank you for the update regarding the {job_title} opportunity at {company}. "
        f"I appreciate your time and consideration, and hope we can stay connected for future openings.\n\n"
        f"Regards,\n{full_name}"
    )


def run_sync_replies(ctx: RunContext) -> None:
    """Scan mailbox for replies/bounces and draft 7-day follow-ups (never auto-sent)."""
    db = ctx.db
    full_name = (
        ctx.profile.full_name
        if ctx.profile and ctx.profile.full_name
        else ctx.ledger.get("identity", {}).get("full_name") or "Candidate"
    )

    try:
        inbound = ctx.mail_provider.fetch_recent_messages(max_results=30)
    except Exception as exc:
        ctx.errors.append(f"Phase 1 mailbox sync failed: {exc}")
        ctx.log_event("PHASE_1", str(exc), level="WARNING")
        inbound = []

    apps = db.execute(select(Application)).scalars().all()
    out_emails = db.execute(
        select(Email).where(Email.direction == EmailDirection.OUT)
    ).scalars().all()

    with change_context(db, changed_by=ChangedBy.JOBPILOT, reason="Phase 1 reply & follow-up sync"):
        for msg in inbound:
            already_logged = db.execute(
                select(Email).where(Email.provider_message_id == msg.message_id).limit(1)
            ).scalar_one_or_none()
            if already_logged is not None and msg.message_id:
                continue

            matched_app: Application | None = None
            for out in out_emails:
                if msg.thread_id and out.thread_id == msg.thread_id:
                    matched_app = db.get(Application, out.application_id)
                    break
                if out.to_addr and out.to_addr.lower() in msg.from_addr.lower():
                    matched_app = db.get(Application, out.application_id)
                    break

            if matched_app is None:
                continue

            job = db.get(Job, matched_app.job_id)
            company = db.get(Company, job.company_id) if job else None
            comp_name = company.name if company else "Company"
            job_title = job.title if job else "Role"

            classification = classify_reply_text(msg.subject, msg.body, msg.from_addr)
            ctx.counts["replies_processed"] += 1

            # Save reply text to 06_Replies/
            if matched_app.folder_path:
                replies_dir = Path(matched_app.folder_path) / "06_Replies"
                replies_dir.mkdir(parents=True, exist_ok=True)
                ts_slug = format_ist(utc_now(), "%Y%m%d_%H%M%S")
                from_slug = sanitize_segment(msg.from_addr, max_length=32)
                reply_file = non_overwriting_path(replies_dir / f"{ts_slug}_{from_slug}.txt")
                reply_file.write_text(
                    f"From: {msg.from_addr}\nSubject: {msg.subject}\nClassification: {classification}\n\n{msg.body}",
                    encoding="utf-8",
                )
                db.add(
                    Document(
                        application_id=matched_app.id,
                        kind=DocumentKind.REPLY,
                        file_path=str(reply_file),
                        sha256=sha256_file(reply_file),
                        version=1,
                    )
                )

            db.add(
                Email(
                    application_id=matched_app.id,
                    direction=EmailDirection.IN,
                    kind=EmailKind.REPLY_IN,
                    to_addr="",
                    subject=msg.subject,
                    body=msg.body,
                    status=EmailStatus.RECEIVED,
                    provider_message_id=msg.message_id,
                    thread_id=msg.thread_id,
                    sent_at=utc_now_iso(),
                )
            )

            old_status = matched_app.status.value
            if classification == "Bounce":
                if matched_app.contact_id:
                    contact = db.get(Contact, matched_app.contact_id)
                    if contact:
                        contact.is_valid = False
                        contact.confidence = ConfidenceLevel.NONE
                        existing_sup = db.execute(
                            select(SuppressedAddress).where(SuppressedAddress.email == contact.email.lower()).limit(1)
                        ).scalar_one_or_none()
                        if existing_sup is None:
                            db.add(
                                SuppressedAddress(
                                    email=contact.email.lower(),
                                    reason="bounce",
                                    source="Mailbox",
                                    ts=utc_now_iso(),
                                )
                            )
                db.add(
                    ResponseLog(
                        application_id=matched_app.id,
                        event_type="Bounce",
                        from_addr=msg.from_addr,
                        summary=msg.subject,
                        old_status=old_status,
                        new_status=old_status,
                        next_action="Find alternate contact or apply via portal",
                        source="Mailbox",
                        occurred_at=utc_now_iso(),
                    )
                )
                continue

            if classification == "Rejection":
                matched_app.status = ApplicationStatus.REJECTED
                if job is not None:
                    job.outcome = "Rejected"
                    job.outcome_date = utc_now_iso()
                    job.outcome_detail = {"classification": classification, "reason": msg.body[:300]}
            elif classification in {"Interested", "Interview_Request", "Info_Request"}:
                matched_app.status = (
                    ApplicationStatus.INTERVIEW
                    if classification == "Interview_Request"
                    else ApplicationStatus.RESPONDED
                )
                if job is not None:
                    job.outcome = "Interview" if classification == "Interview_Request" else "Responded"
                    job.outcome_date = utc_now_iso()
                    job.outcome_detail = {"classification": classification, "summary": msg.subject}

            db.add(
                ResponseLog(
                    application_id=matched_app.id,
                    event_type="Reply received",
                    from_addr=msg.from_addr,
                    summary=f"[{classification}] {msg.subject}",
                    old_status=old_status,
                    new_status=matched_app.status.value,
                    next_action="Review drafted reply" if classification != "Auto_Reply" else "None",
                    source="Mailbox",
                    occurred_at=utc_now_iso(),
                )
            )

            if classification in {"Interested", "Interview_Request", "Info_Request", "Rejection"}:
                draft_body = _draft_reply_body(classification, comp_name, job_title, full_name)
                db.add(
                    Email(
                        application_id=matched_app.id,
                        direction=EmailDirection.OUT,
                        kind=EmailKind.REPLY_DRAFT,
                        to_addr=msg.from_addr,
                        subject=f"Re: {msg.subject}",
                        body=draft_body,
                        status=EmailStatus.DRAFT,
                        thread_id=msg.thread_id,
                    )
                )
                if classification in {"Interested", "Interview_Request", "Info_Request"}:
                    ctx.urgent_replies.append(
                        {
                            "company": comp_name,
                            "title": job_title,
                            "classification": classification,
                            "summary": msg.subject,
                        }
                    )

        # Follow-ups after 7 days (max 1 per application, DRAFT only)
        cutoff = datetime.now(UTC) - timedelta(days=7)
        for app in apps:
            if app.status != ApplicationStatus.APPLIED:
                continue
            has_followup = db.execute(
                select(Email)
                .where(Email.application_id == app.id, Email.kind == EmailKind.FOLLOW_UP)
                .limit(1)
            ).scalar_one_or_none()
            if has_followup is not None:
                continue
            sent_email = db.execute(
                select(Email)
                .where(
                    Email.application_id == app.id,
                    Email.kind == EmailKind.APPLICATION,
                    Email.status == EmailStatus.SENT,
                )
                .order_by(Email.id.desc())
                .limit(1)
            ).scalar_one_or_none()
            if sent_email is None or not sent_email.sent_at:
                continue
            try:
                sent_dt = datetime.fromisoformat(sent_email.sent_at)
                if sent_dt.tzinfo is None:
                    sent_dt = sent_dt.replace(tzinfo=UTC)
            except ValueError:
                continue
            if sent_dt <= cutoff and sent_email.to_addr:
                job = db.get(Job, app.job_id)
                comp = db.get(Company, job.company_id) if job else None
                subject = f"Following up - {job.title if job else 'Application'} | {full_name}"
                body = (
                    f"Dear Hiring Team,\n\n"
                    f"I am following up on my application sent on {sent_email.sent_at[:10]} for the "
                    f"{job.title if job else 'open'} role at {comp.name if comp else 'your team'}. "
                    f"Given my experience leading GenAI, GCP, Azure, and Databricks initiatives, I would "
                    f"welcome an update on the hiring status.\n\nThank you,\n{full_name}"
                )
                db.add(
                    Email(
                        application_id=app.id,
                        direction=EmailDirection.OUT,
                        kind=EmailKind.FOLLOW_UP,
                        to_addr=sent_email.to_addr,
                        subject=subject,
                        body=body,
                        status=EmailStatus.DRAFT,
                        thread_id=sent_email.thread_id,
                    )
                )
                ctx.counts["follow_ups"] += 1
                ctx.follow_ups_created.append(
                    {"company": comp.name if comp else "", "title": job.title if job else ""}
                )

    stale_count = mark_stale_no_response_jobs(db, days=14)
    db.commit()
    ctx.log_event(
        "PHASE_1",
        f"Synced replies={ctx.counts['replies_processed']}, follow_ups={ctx.counts['follow_ups']}, stale_14d={stale_count}",
    )
