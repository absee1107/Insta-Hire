"""Settings and candidate profile API endpoints with Task 26 RBAC ownership & field whitelist."""

from __future__ import annotations

from typing import Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from apscheduler.triggers.cron import CronTrigger
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from googleapiclient.errors import HttpError
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_app_settings, get_current_user, get_db, verify_api_key
from app.config import Settings
from app.models import CandidateProfile
from app.repositories import get_setting, upsert_setting
from app.services.cloud_scheduler import (
    SchedulerConfigurationError,
    update_job_schedule,
)
from app.services.user_config import (
    PORTAL_CATALOG,
    UserSearchConfig,
    get_user_search_config,
    save_user_search_config,
)

router = APIRouter(
    prefix="/settings",
    tags=["settings"],
    dependencies=[Depends(verify_api_key)],
)

ALLOWED_SELF_EDITABLE_PROFILE_FIELDS = frozenset(
    {
        "full_name",
        "name",
        "email",
        "phone",
        "linkedin_url",
        "city",
        "total_exp_years",
        "notice_days",
        "expected_ctc",
        "target_roles",
        "excluded_companies",
    }
)
PROTECTED_RBAC_FIELDS = frozenset({"role", "permissions", "permissions_json", "user_id", "is_admin"})


class CandidateProfilePayload(BaseModel):
    full_name: str = ""
    name: str | None = None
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
    llm_provider: str
    gemini_api_key_status: str
    gemini_model: str
    openrouter_api_key_status: str
    openrouter_model: str
    mail_provider: str
    smtp_host: str = ""
    smtp_user: str = ""
    smtp_configured: bool = False
    user_id: str = "default-user"
    role: str = "candidate"
    permissions: list[str] = Field(default_factory=lambda: ["profile:read", "profile:edit_own"])
    can_edit: bool = True
    profile: CandidateProfilePayload
    user_config: UserSearchConfig = Field(default_factory=UserSearchConfig)
    portal_catalog: list[dict[str, str]] = Field(default_factory=lambda: list(PORTAL_CATALOG))


class SettingsUpdateRequest(BaseModel):
    send_mode: Literal["DRAFT_ONLY", "AUTO_SEND"] | None = None
    max_jobs_per_run: int | None = Field(default=None, ge=1, le=100)
    max_emails_per_day: int | None = Field(default=None, ge=1, le=50)
    schedule_cron: str | None = Field(default=None, min_length=9, max_length=100)
    target_user_id: str | None = None
    profile: CandidateProfilePayload | None = None
    user_config: UserSearchConfig | None = None


def _reject_protected_rbac_fields(raw_body: dict[str, Any]) -> None:
    """Hard-reject attempts to mutate role, permissions, user_id, or non-whitelisted profile keys."""
    for bad in sorted(PROTECTED_RBAC_FIELDS.intersection(raw_body.keys())):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "PRIVILEGE_ESCALATION_BLOCKED",
                "message": f"Protected RBAC field '{bad}' cannot be modified.",
                "details": None,
            },
        )
    profile_obj = raw_body.get("profile")
    if isinstance(profile_obj, dict):
        for bad in sorted(PROTECTED_RBAC_FIELDS.intersection(profile_obj.keys())):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "PRIVILEGE_ESCALATION_BLOCKED",
                    "message": f"Protected RBAC field '{bad}' cannot be modified.",
                    "details": None,
                },
            )
        unknown = sorted(set(profile_obj.keys()) - ALLOWED_SELF_EDITABLE_PROFILE_FIELDS)
        if unknown:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "code": "FIELD_NOT_ALLOWED",
                    "message": f"Non-editable profile field(s): {', '.join(unknown)}.",
                    "details": None,
                },
            )


def _enforce_profile_ownership(current_user: CurrentUser, target_user_id: str | None) -> str:
    """Reject cross-user reads/writes unless current_user owns target_user_id or is admin."""
    resolved = (target_user_id or "").strip() or current_user.user_id
    if resolved != current_user.user_id and not current_user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "FORBIDDEN_PROFILE_EDIT",
                "message": "Permission denied: you can only view or edit your own profile.",
                "details": None,
            },
        )
    return resolved


def _get_or_find_profile(db: Session, owner_user_id: str) -> CandidateProfile | None:
    prof = db.execute(
        select(CandidateProfile).where(CandidateProfile.user_id == owner_user_id).limit(1)
    ).scalar_one_or_none()
    if prof is None and owner_user_id == "default-user":
        prof = db.execute(select(CandidateProfile).limit(1)).scalar_one_or_none()
    return prof


def _build_settings_read(
    db: Session,
    settings: Settings,
    current_user: CurrentUser,
    target_user_id: str | None = None,
) -> SettingsRead:
    summary = settings.masked_summary()
    owner_uid = (target_user_id or "").strip() or current_user.user_id
    profile = _get_or_find_profile(db, owner_uid)
    actual_owner = profile.user_id if profile else owner_uid
    can_edit = current_user.is_admin or (actual_owner == current_user.user_id)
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
    smtp_host = settings.mail_server or settings.smtp_host
    smtp_user = settings.mail_username or settings.smtp_user
    smtp_pass = settings.mail_password.get_secret_value() or settings.smtp_pass.get_secret_value()
    return SettingsRead(
        send_mode=get_setting(db, "SEND_MODE", settings.send_mode),
        max_jobs_per_run=int(get_setting(db, "MAX_JOBS_PER_RUN", settings.max_jobs_per_run)),
        max_emails_per_day=int(get_setting(db, "MAX_EMAILS_PER_DAY", settings.max_emails_per_day)),
        schedule_cron=str(get_setting(db, "SCHEDULE_CRON", settings.schedule_cron)),
        api_key_status=str(summary["api_key_status"]),
        llm_provider=str(summary["llm_provider"]),
        gemini_api_key_status=str(summary["gemini_api_key_status"]),
        gemini_model=settings.gemini_model,
        openrouter_api_key_status=str(summary["openrouter_api_key_status"]),
        openrouter_model=settings.openrouter_model,
        mail_provider=settings.mail_provider,
        smtp_host=smtp_host,
        smtp_user=smtp_user,
        smtp_configured=bool(smtp_host and smtp_user and smtp_pass),
        user_id=actual_owner,
        role=profile.role if profile else current_user.role,
        permissions=list(profile.permissions_json) if profile else ["profile:read", "profile:edit_own"],
        can_edit=can_edit,
        profile=profile_payload,
        user_config=get_user_search_config(db),
        portal_catalog=list(PORTAL_CATALOG),
    )


def _apply_profile_update(
    db: Session,
    owner_uid: str,
    profile_data: CandidateProfilePayload,
    raw_profile: dict[str, Any] | None = None,
) -> None:
    profile = _get_or_find_profile(db, owner_uid)
    resolved_name = profile_data.full_name or str((raw_profile or {}).get("name") or "")
    if profile is None:
        profile = CandidateProfile(
            user_id=owner_uid,
            role="candidate",
            permissions_json=["profile:read", "profile:edit_own"],
            full_name=resolved_name,
            email=profile_data.email,
            phone=profile_data.phone,
            linkedin_url=profile_data.linkedin_url,
            city=profile_data.city,
            total_exp_years=profile_data.total_exp_years,
            notice_days=profile_data.notice_days,
            expected_ctc=profile_data.expected_ctc,
            target_roles_json=profile_data.target_roles,
            excluded_companies_json=profile_data.excluded_companies,
        )
        db.add(profile)
    else:
        profile.full_name = resolved_name
        profile.email = profile_data.email
        profile.phone = profile_data.phone
        profile.linkedin_url = profile_data.linkedin_url
        profile.city = profile_data.city
        profile.total_exp_years = profile_data.total_exp_years
        profile.notice_days = profile_data.notice_days
        profile.expected_ctc = profile_data.expected_ctc
        profile.target_roles_json = profile_data.target_roles
        profile.excluded_companies_json = profile_data.excluded_companies


@router.get("", response_model=SettingsRead, summary="Get runtime settings and self-owned candidate profile")
def read_settings(
    target_user_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    current_user: CurrentUser = Depends(get_current_user),
) -> SettingsRead:
    """Return masked config status, ownership flag (`can_edit`), and candidate profile."""
    owner_uid = _enforce_profile_ownership(current_user, target_user_id)
    return _build_settings_read(db, settings, current_user, target_user_id=owner_uid)


@router.put("", response_model=SettingsRead, summary="Update runtime settings and own candidate profile")
async def update_settings(
    request: Request,
    payload: SettingsUpdateRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    current_user: CurrentUser = Depends(get_current_user),
) -> SettingsRead:
    """Persist runtime setting overrides and self-owned candidate profile (RBAC + field whitelist)."""
    try:
        raw_body = await request.json()
    except Exception:
        raw_body = {}
    if isinstance(raw_body, dict):
        _reject_protected_rbac_fields(raw_body)

    owner_uid = _enforce_profile_ownership(current_user, payload.target_user_id)

    if payload.send_mode is not None:
        upsert_setting(db, "SEND_MODE", payload.send_mode)
    if payload.max_jobs_per_run is not None:
        upsert_setting(db, "MAX_JOBS_PER_RUN", payload.max_jobs_per_run)
    if payload.max_emails_per_day is not None:
        upsert_setting(db, "MAX_EMAILS_PER_DAY", payload.max_emails_per_day)
    if payload.schedule_cron is not None:
        try:
            CronTrigger.from_crontab(payload.schedule_cron, timezone=ZoneInfo(settings.tz))
        except (ValueError, ZoneInfoNotFoundError) as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "code": "INVALID_SCHEDULE",
                    "message": "Provide a valid five-field cron expression and IANA timezone.",
                    "details": str(exc),
                },
            ) from exc
        if bool(get_setting(db, "CLOUD_SCHEDULER_APPROVED", False)):
            try:
                update_job_schedule(settings, payload.schedule_cron)
            except SchedulerConfigurationError as exc:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail={
                        "code": "GCP_CREDENTIALS_UNAVAILABLE",
                        "message": str(exc),
                        "details": None,
                    },
                ) from exc
            except HttpError as exc:
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail={
                        "code": "CLOUD_SCHEDULER_ERROR",
                        "message": "Google Cloud Scheduler request failed.",
                        "details": {"status": exc.resp.status, "reason": str(exc)[:500]},
                    },
                ) from exc
        upsert_setting(db, "SCHEDULE_CRON", payload.schedule_cron)

    if payload.profile is not None:
        raw_prof = raw_body.get("profile") if isinstance(raw_body, dict) else None
        _apply_profile_update(db, owner_uid, payload.profile, raw_prof if isinstance(raw_prof, dict) else None)

    if payload.user_config is not None:
        save_user_search_config(db, payload.user_config, data_dir=settings.data_dir)

    db.commit()
    return _build_settings_read(db, settings, current_user, target_user_id=owner_uid)


@router.get("/profiles/{target_user_id}", response_model=SettingsRead, summary="Read own profile by user ID")
def read_profile_by_user(
    target_user_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    current_user: CurrentUser = Depends(get_current_user),
) -> SettingsRead:
    owner_uid = _enforce_profile_ownership(current_user, target_user_id)
    return _build_settings_read(db, settings, current_user, target_user_id=owner_uid)


@router.put("/profiles/{target_user_id}", response_model=SettingsRead, summary="Update own profile by user ID")
async def update_profile_by_user(
    target_user_id: str,
    request: Request,
    payload: SettingsUpdateRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    current_user: CurrentUser = Depends(get_current_user),
) -> SettingsRead:
    try:
        raw_body = await request.json()
    except Exception:
        raw_body = {}
    if isinstance(raw_body, dict):
        _reject_protected_rbac_fields(raw_body)
    owner_uid = _enforce_profile_ownership(current_user, target_user_id)
    if payload.profile is not None:
        raw_prof = raw_body.get("profile") if isinstance(raw_body, dict) else None
        _apply_profile_update(db, owner_uid, payload.profile, raw_prof if isinstance(raw_prof, dict) else None)
    db.commit()
    return _build_settings_read(db, settings, current_user, target_user_id=owner_uid)
