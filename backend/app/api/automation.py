"""User-finalized Cloud Scheduler automation controls and email preview."""

from __future__ import annotations

from pathlib import PurePath
from typing import Annotated
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from apscheduler.triggers.cron import CronTrigger
from fastapi import APIRouter, Depends, HTTPException, status
from googleapiclient.errors import HttpError
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.tools.mail import GmailEmailProvider
from app.api.deps import get_app_settings, get_db, verify_api_key
from app.config import Settings
from app.models import Application, Company, Email, EmailDirection, EmailStatus, Job
from app.repositories import get_setting, upsert_setting
from app.services.cloud_scheduler import (
    SchedulerConfigurationError,
    ensure_paused_job,
    pause_job,
    read_job,
    resume_job,
    scheduler_job_name,
    update_job_schedule,
)

router = APIRouter(
    prefix="/automation",
    tags=["automation"],
    dependencies=[Depends(verify_api_key)],
)


class ScheduleUpdate(BaseModel):
    schedule_cron: str = Field(min_length=9, max_length=100)


def _validate_schedule(schedule: str, timezone: str) -> None:
    try:
        CronTrigger.from_crontab(schedule, timezone=ZoneInfo(timezone))
    except (ValueError, ZoneInfoNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "INVALID_SCHEDULE",
                "message": "Provide a valid five-field cron expression and IANA timezone.",
                "details": str(exc),
            },
        ) from exc


def _cloud_error(exc: Exception) -> HTTPException:
    if isinstance(exc, SchedulerConfigurationError):
        return HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "GCP_CREDENTIALS_UNAVAILABLE",
                "message": str(exc),
                "details": None,
            },
        )
    if isinstance(exc, HttpError):
        return HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={
                "code": "CLOUD_SCHEDULER_ERROR",
                "message": "Google Cloud Scheduler request failed.",
                "details": {"status": exc.resp.status, "reason": str(exc)[:500]},
            },
        )
    raise exc


def _email_preview(db: Session) -> dict[str, object] | None:
    row = db.execute(
        select(Email, Job.title, Company.name)
        .join(Application, Email.application_id == Application.id)
        .join(Job, Application.job_id == Job.id)
        .join(Company, Job.company_id == Company.id)
        .where(Email.direction == EmailDirection.OUT, Email.status == EmailStatus.DRAFT)
        .order_by(Email.id.desc())
        .limit(1)
    ).first()
    if row is None:
        return None

    email, job_title, company_name = row
    return {
        "job_title": job_title,
        "company_name": company_name,
        "recipient": email.to_addr,
        "subject": email.subject,
        "body": email.body,
        "attachments": [PurePath(path).name for path in email.attachments_json or []],
        "status": email.status.value,
    }


@router.get("", summary="Read scheduler approval and sample outbound email")
def get_automation_status(
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> dict[str, object]:
    approved = bool(get_setting(db, "CLOUD_SCHEDULER_APPROVED", False))
    active = bool(get_setting(db, "CLOUD_SCHEDULER_ACTIVE", False))
    remote_state = "PAUSED" if not active else "ENABLED"
    if approved:
        try:
            remote_state = str(read_job(settings).get("state", "UNKNOWN"))
        except (SchedulerConfigurationError, HttpError) as exc:
            raise _cloud_error(exc) from exc
        active = remote_state == "ENABLED"
        if active != bool(get_setting(db, "CLOUD_SCHEDULER_ACTIVE", False)):
            upsert_setting(db, "CLOUD_SCHEDULER_ACTIVE", active)
            db.commit()

    return {
        "approved": approved,
        "active": active,
        "scheduler_state": remote_state,
        "schedule_cron": str(get_setting(db, "SCHEDULE_CRON", settings.schedule_cron)),
        "timezone": settings.tz,
        "scheduler_job": scheduler_job_name(settings),
        "run_job": settings.gcp_run_job_name,
        "gmail_configured": (
            settings.mail_provider == "gmail"
            and GmailEmailProvider(settings.gmail_token_file).verify_access()
        ),
        "email_preview": _email_preview(db),
    }


@router.put("/schedule", summary="Save daily schedule in the configured timezone")
def update_schedule(
    payload: ScheduleUpdate,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> dict[str, object]:
    _validate_schedule(payload.schedule_cron, settings.tz)
    approved = bool(get_setting(db, "CLOUD_SCHEDULER_APPROVED", False))
    if approved:
        try:
            update_job_schedule(settings, payload.schedule_cron)
        except (SchedulerConfigurationError, HttpError) as exc:
            raise _cloud_error(exc) from exc

    upsert_setting(db, "SCHEDULE_CRON", payload.schedule_cron)
    db.commit()
    return {"schedule_cron": payload.schedule_cron, "timezone": settings.tz}


@router.post("/activate", summary="Create paused scheduler, then activate after user approval")
def activate_scheduler(
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> dict[str, object]:
    schedule = str(get_setting(db, "SCHEDULE_CRON", settings.schedule_cron))
    _validate_schedule(schedule, settings.tz)
    try:
        ensure_paused_job(settings, schedule)
        job = resume_job(settings)
    except (SchedulerConfigurationError, HttpError) as exc:
        raise _cloud_error(exc) from exc

    upsert_setting(db, "CLOUD_SCHEDULER_APPROVED", True)
    upsert_setting(db, "CLOUD_SCHEDULER_ACTIVE", True)
    db.commit()
    return {"approved": True, "active": True, "scheduler_state": job.get("state", "ENABLED")}


@router.post("/pause", summary="Pause daily Cloud Scheduler runs")
def pause_scheduler(
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> dict[str, object]:
    try:
        job = pause_job(settings)
    except (SchedulerConfigurationError, HttpError) as exc:
        raise _cloud_error(exc) from exc
    upsert_setting(db, "CLOUD_SCHEDULER_ACTIVE", False)
    db.commit()
    return {
        "approved": bool(get_setting(db, "CLOUD_SCHEDULER_APPROVED", False)),
        "active": False,
        "scheduler_state": job.get("state", "PAUSED"),
    }


@router.post("/resume", summary="Resume an approved daily schedule")
def resume_scheduler(
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> dict[str, object]:
    if not bool(get_setting(db, "CLOUD_SCHEDULER_APPROVED", False)):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "SCHEDULER_APPROVAL_REQUIRED",
                "message": "Review the schedule and email preview before activating automation.",
                "details": None,
            },
        )
    try:
        job = resume_job(settings)
    except (SchedulerConfigurationError, HttpError) as exc:
        raise _cloud_error(exc) from exc
    upsert_setting(db, "CLOUD_SCHEDULER_ACTIVE", True)
    db.commit()
    return {"approved": True, "active": True, "scheduler_state": job.get("state", "ENABLED")}
