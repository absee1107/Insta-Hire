"""Dashboard KPIs, funnel metrics, fit-score distribution, and Tracker.xlsx export."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.tools.excel import export_tracker_xlsx
from app.api.deps import get_app_settings, get_db, verify_api_key
from app.config import Settings
from app.models import (
    Application,
    Company,
    Email,
    EmailDirection,
    EmailStatus,
    Job,
    JobScore,
    JobStatus,
    ResponseLog,
    Run,
)

stats_router = APIRouter(
    prefix="/stats",
    tags=["stats"],
    dependencies=[Depends(verify_api_key)],
)

exports_router = APIRouter(
    prefix="/exports",
    tags=["exports"],
    dependencies=[Depends(verify_api_key)],
)


class DashboardStats(BaseModel):
    kpis: dict[str, int]
    funnel: list[dict[str, Any]]
    score_distribution: list[dict[str, Any]]
    top_jobs: list[dict[str, Any]]
    urgent_replies: list[dict[str, Any]]
    latest_run: dict[str, Any] | None


@stats_router.get("/dashboard", response_model=DashboardStats, summary="Dashboard KPIs and charts")
def get_dashboard_stats(db: Session = Depends(get_db)) -> DashboardStats:
    """Compute live KPIs, funnel counts, score histogram, top 5 jobs, and urgent replies."""
    jobs = db.execute(select(Job)).scalars().all()
    apps = db.execute(select(Application)).scalars().all()
    emails = db.execute(
        select(Email).where(Email.direction == EmailDirection.OUT)
    ).scalars().all()
    scores = db.execute(select(JobScore)).scalars().all()
    replies = db.execute(
        select(ResponseLog)
        .where(ResponseLog.event_type == "Reply received", ResponseLog.next_action != "Handled")
        .order_by(ResponseLog.id.desc())
        .limit(5)
    ).scalars().all()

    drafts_count = sum(1 for e in emails if e.status == EmailStatus.DRAFT)
    sent_count = sum(1 for e in emails if e.status == EmailStatus.SENT)
    shortlisted_count = sum(1 for j in jobs if j.status == JobStatus.SHORTLISTED)

    kpis = {
        "found": len(jobs),
        "shortlisted": shortlisted_count,
        "drafts": drafts_count,
        "sent": sent_count,
        "replies": len(replies),
        "applications": len(apps),
    }

    funnel = [
        {"stage": "Found", "count": len(jobs)},
        {"stage": "Shortlisted", "count": shortlisted_count},
        {"stage": "Drafted", "count": len(apps)},
        {"stage": "Sent", "count": sent_count},
        {
            "stage": "Responded",
            "count": sum(1 for a in apps if a.status.value in {"RESPONDED", "INTERVIEW", "OFFER"}),
        },
    ]

    buckets = {"0-49": 0, "50-69": 0, "70-79": 0, "80-100": 0}
    for s in scores:
        if s.total < 50:
            buckets["0-49"] += 1
        elif s.total < 70:
            buckets["50-69"] += 1
        elif s.total < 80:
            buckets["70-79"] += 1
        else:
            buckets["80-100"] += 1
    score_distribution = [{"bucket": k, "count": v} for k, v in buckets.items()]

    top_scores = db.execute(
        select(JobScore, Job, Company)
        .join(Job, JobScore.job_id == Job.id)
        .join(Company, Job.company_id == Company.id)
        .order_by(JobScore.total.desc())
        .limit(5)
    ).all()
    top_jobs = [
        {
            "id": job.id,
            "title": job.title,
            "company": comp.name,
            "location": job.location,
            "fit_score": sc.total,
            "status": job.status.value,
            "url": job.url,
        }
        for sc, job, comp in top_scores
    ]

    urgent_replies: list[dict[str, Any]] = []
    for rep in replies:
        app = db.get(Application, rep.application_id)
        job = db.get(Job, app.job_id) if app else None
        comp = db.get(Company, job.company_id) if job else None
        urgent_replies.append(
            {
                "id": rep.id,
                "application_id": rep.application_id,
                "company": comp.name if comp else "",
                "title": job.title if job else "",
                "summary": rep.summary,
                "occurred_at": rep.occurred_at,
            }
        )

    latest_run_row = db.execute(select(Run).order_by(Run.id.desc()).limit(1)).scalar_one_or_none()
    latest_run = (
        {
            "id": latest_run_row.id,
            "status": latest_run_row.status,
            "started_at": latest_run_row.started_at,
            "finished_at": latest_run_row.finished_at,
            "counts": latest_run_row.counts_json,
        }
        if latest_run_row
        else None
    )

    return DashboardStats(
        kpis=kpis,
        funnel=funnel,
        score_distribution=score_distribution,
        top_jobs=top_jobs,
        urgent_replies=urgent_replies,
        latest_run=latest_run,
    )


@exports_router.get("/tracker.xlsx", summary="Regenerate and download Tracker.xlsx")
def download_tracker_xlsx(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> FileResponse:
    """Regenerate Tracker.xlsx directly from SQLite and serve it as a download."""
    xlsx_path = export_tracker_xlsx(db, settings.data_dir)
    return FileResponse(
        path=xlsx_path,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename=xlsx_path.name,
    )
