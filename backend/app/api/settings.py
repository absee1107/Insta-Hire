"""Settings and candidate profile API endpoints (never exposes secret values)."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, get_db, verify_api_key
from app.config import Settings
from app.models import CandidateProfile
from app.repositories import get_setting, upsert_setting

router = APIRouter(
    prefix="/settings",
    tags=["settings"],
    dependencies=[Depends(verify_api_key)],
)


class CandidateProfilePayload(BaseModel):
    full_name: str = ""
    email: str = ""
    phone: str = ""
    linkedin_url: str = ""
    city: str = ""
    total_exp_years: float = 0.0
    notice_days: int = 30
    expected_ctc: str = ""
    target_roles: list[str] = Field(default_factory=list)
    excluded_companies: list[str] = Field(default_factory=list)


class SettingsRead(BaseModel):
    send_mode: Literal["DRAFT_ONLY", "AUTO_SEND"]
    max_jobs_per_run: int
    max_emails_per_day: int
    schedule_cron: str
    api_key_status: str
    gemini_api_key_status: str
    gemini_model: str
    mail_provider: str
    profile: CandidateProfilePayload


class SettingsUpdateRequest(BaseModel):
    send_mode: Literal["DRAFT_ONLY", "AUTO_SEND"] | None = None
    max_jobs_per_run: int | None = Field(default=None, ge=1, le=100)
    max_emails_per_day: int | None = Field(default=None, ge=1, le=50)
    schedule_cron: str | None = None
    profile: CandidateProfilePayload | None = None


def _build_settings_read(db: Session, settings: Settings) -> SettingsRead:
    summary = settings.masked_summary()
    profile = db.execute(select(CandidateProfile).limit(1)).scalar_one_or_none()
    profile_payload = (
        CandidateProfilePayload(
            full_name=profile.full_name,
            email=profile.email,
            phone=profile.phone,
            linkedin_url=profile.linkedin_url,
            city=profile.city,
            total_exp_years=profile.total_exp_years,
            notice_days=profile.notice_days,
            expected_ctc=profile.expected_ctc,
            target_roles=profile.target_roles_json,
            excluded_companies=profile.excluded_companies_json,
        )
        if profile
        else CandidateProfilePayload()
    )
    return SettingsRead(
        send_mode=get_setting(db, "SEND_MODE", settings.send_mode),
        max_jobs_per_run=int(get_setting(db, "MAX_JOBS_PER_RUN", settings.max_jobs_per_run)),
        max_emails_per_day=int(get_setting(db, "MAX_EMAILS_PER_DAY", settings.max_emails_per_day)),
        schedule_cron=str(get_setting(db, "SCHEDULE_CRON", settings.schedule_cron)),
        api_key_status=str(summary["api_key_status"]),
        gemini_api_key_status=str(summary["gemini_api_key_status"]),
        gemini_model=settings.gemini_model,
        mail_provider=settings.mail_provider,
        profile=profile_payload,
    )


@router.get("", response_model=SettingsRead, summary="Get runtime settings and candidate profile")
def read_settings(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> SettingsRead:
    """Return masked config status, operational limits, and candidate profile."""
    return _build_settings_read(db, settings)


@router.put("", response_model=SettingsRead, summary="Update runtime settings and candidate profile")
def update_settings(
    payload: SettingsUpdateRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> SettingsRead:
    """Persist runtime setting overrides and candidate profile in SQLite."""
    if payload.send_mode is not None:
        upsert_setting(db, "SEND_MODE", payload.send_mode)
    if payload.max_jobs_per_run is not None:
        upsert_setting(db, "MAX_JOBS_PER_RUN", payload.max_jobs_per_run)
    if payload.max_emails_per_day is not None:
        upsert_setting(db, "MAX_EMAILS_PER_DAY", payload.max_emails_per_day)
    if payload.schedule_cron is not None:
        upsert_setting(db, "SCHEDULE_CRON", payload.schedule_cron)

    if payload.profile is not None:
        profile = db.execute(select(CandidateProfile).limit(1)).scalar_one_or_none()
        if profile is None:
            profile = CandidateProfile(
                full_name=payload.profile.full_name,
                email=payload.profile.email,
                phone=payload.profile.phone,
                linkedin_url=payload.profile.linkedin_url,
                city=payload.profile.city,
                total_exp_years=payload.profile.total_exp_years,
                notice_days=payload.profile.notice_days,
                expected_ctc=payload.profile.expected_ctc,
                target_roles_json=payload.profile.target_roles,
                excluded_companies_json=payload.profile.excluded_companies,
            )
            db.add(profile)
        else:
            profile.full_name = payload.profile.full_name
            profile.email = payload.profile.email
            profile.phone = payload.profile.phone
            profile.linkedin_url = payload.profile.linkedin_url
            profile.city = payload.profile.city
            profile.total_exp_years = payload.profile.total_exp_years
            profile.notice_days = payload.profile.notice_days
            profile.expected_ctc = payload.profile.expected_ctc
            profile.target_roles_json = payload.profile.target_roles
            profile.excluded_companies_json = payload.profile.excluded_companies

    db.commit()
    return _build_settings_read(db, settings)
