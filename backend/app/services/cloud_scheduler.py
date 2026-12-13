"""Cloud Scheduler management for the user-approved Cloud Run Job."""

from __future__ import annotations

from typing import Any

from googleapiclient.errors import HttpError


class SchedulerConfigurationError(RuntimeError):
    """Raised when Google Cloud credentials or Scheduler configuration are unavailable."""


def _client() -> Any:
    import google.auth
    from google.auth.exceptions import GoogleAuthError
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build

    try:
        credentials, _ = google.auth.default(
            scopes=["https://www.googleapis.com/auth/cloud-platform"]
        )
        if not credentials.valid:
            credentials.refresh(Request())
    except GoogleAuthError as exc:
        raise SchedulerConfigurationError(
            "Google Cloud Application Default Credentials are not configured."
        ) from exc
    return build("cloudscheduler", "v1", credentials=credentials, cache_discovery=False)


def scheduler_job_name(settings: Any) -> str:
    return (
        f"projects/{settings.gcp_project_id}/locations/{settings.gcp_region}"
        f"/jobs/{settings.gcp_scheduler_job_name}"
    )


def _run_uri(settings: Any) -> str:
    return (
        "https://run.googleapis.com/v2/"
        f"projects/{settings.gcp_project_id}/locations/{settings.gcp_region}"
        f"/jobs/{settings.gcp_run_job_name}:run"
    )


def ensure_paused_job(settings: Any, schedule: str) -> dict[str, Any]:
    """Create the scheduler in PAUSED state, or update an existing job without enabling it."""
    client = _client()
    parent = f"projects/{settings.gcp_project_id}/locations/{settings.gcp_region}"
    name = scheduler_job_name(settings)
    body = {
        "name": name,
        "description": "User-approved daily JobPilot run",
        "schedule": schedule,
        "timeZone": settings.tz,
        "state": "PAUSED",
        "httpTarget": {
            "uri": _run_uri(settings),
            "httpMethod": "POST",
            "oauthToken": {
                "serviceAccountEmail": (
                    f"{settings.gcp_project_number}-compute@developer.gserviceaccount.com"
                )
            },
        },
    }
    jobs = client.projects().locations().jobs()
    try:
        jobs.get(name=name).execute()
    except HttpError as exc:
        if exc.resp.status != 404:
            raise
        return jobs.create(
            parent=parent,
            body=body,
            jobId=settings.gcp_scheduler_job_name,
        ).execute()

    patch_body = {"schedule": schedule, "timeZone": settings.tz}
    updated = jobs.patch(
        name=name,
        body=patch_body,
        updateMask="schedule,timeZone",
    ).execute()
    return jobs.pause(name=name, body={}).execute() if updated.get("state") != "PAUSED" else updated


def resume_job(settings: Any) -> dict[str, Any]:
    return (
        _client()
        .projects()
        .locations()
        .jobs()
        .resume(name=scheduler_job_name(settings), body={})
        .execute()
    )


def pause_job(settings: Any) -> dict[str, Any]:
    return (
        _client()
        .projects()
        .locations()
        .jobs()
        .pause(name=scheduler_job_name(settings), body={})
        .execute()
    )


def update_job_schedule(settings: Any, schedule: str) -> dict[str, Any]:
    return (
        _client()
        .projects()
        .locations()
        .jobs()
        .patch(
            name=scheduler_job_name(settings),
            body={"schedule": schedule, "timeZone": settings.tz},
            updateMask="schedule,timeZone",
        )
        .execute()
    )


def read_job(settings: Any) -> dict[str, Any]:
    return (
        _client()
        .projects()
        .locations()
        .jobs()
        .get(name=scheduler_job_name(settings))
        .execute()
    )
