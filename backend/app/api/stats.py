"""Dashboard KPIs, search audit health, funnel metrics, and Tracker.xlsx export."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.tools.excel import export_tracker_xlsx, sync_to_excel
from app.api.deps import get_app_settings, get_db, verify_api_key
from app.config import Settings
from app.models import (
    Application,
    Company,
    Critique,
    Email,
    EmailDirection,
    EmailStatus,
    Job,
    JobScore,
    JobStatus,
    ResponseLog,
    Run,
    SearchLog,
    WeeklyInsight,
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


class SearchLogRead(BaseModel):
    id: int
    run_id: int
    source: str
    keyword: str
    results_count: int
    status: str
    error_message: str
    url: str
    searched_at: str


class DashboardStats(BaseModel):
    kpis: dict[str, int]
    funnel: list[dict[str, Any]]
    score_distribution: list[dict[str, Any]]
    top_jobs: list[dict[str, Any]]
    urgent_replies: list[dict[str, Any]]
    source_health: list[dict[str, Any]]
    empty_state_reasons: dict[str, str]
    critic_summary: dict[str, Any] = {}
    variant_stats: dict[str, Any] = {}
    latest_weekly_insight: dict[str, Any] | None = None
    latest_run: dict[str, Any] | None


@stats_router.get("/search-log", response_model=list[SearchLogRead], summary="Search audit log")
def get_search_log(
    run_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[SearchLogRead]:
    """Return search_log rows (for latest run if run_id omitted)."""
    target_run_id = run_id
    if target_run_id is None:
        latest = db.execute(select(Run.id).order_by(Run.id.desc()).limit(1)).scalar_one_or_none()
        target_run_id = latest
    if target_run_id is None:
        return []
    rows = db.execute(
        select(SearchLog).where(SearchLog.run_id == target_run_id).order_by(SearchLog.id.desc())
    ).scalars().all()
    return [
        SearchLogRead(
            id=r.id,
            run_id=r.run_id,
            source=r.source,
            keyword=r.keyword,
            results_count=r.results_count,
            status=r.status,
            error_message=r.error_message,
            url=r.url,
            searched_at=r.searched_at,
        )
        for r in rows
    ]


@stats_router.get("/dashboard", response_model=DashboardStats, summary="Dashboard KPIs and audit trail")
def get_dashboard_stats(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> DashboardStats:
    """Compute live KPIs, funnel counts, score histogram, source health, and empty-state reasons."""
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
            "errors": latest_run_row.errors_json,
        }
        if latest_run_row
        else None
    )

    # Aggregate source health from search_log of latest run
    source_health: list[dict[str, Any]] = []
    if latest_run_row is not None:
        logs = db.execute(
            select(SearchLog).where(SearchLog.run_id == latest_run_row.id)
        ).scalars().all()
        grouped: dict[str, dict[str, Any]] = {}
        for lg in logs:
            entry = grouped.setdefault(
                lg.source,
                {
                    "source": lg.source,
                    "queries": 0,
                    "results": 0,
                    "status": lg.status,
                    "last_error": "",
                },
            )
            entry["queries"] += 1
            entry["results"] += lg.results_count
            if lg.status in {"BLOCKED", "ERROR"}:
                entry["status"] = lg.status
                entry["last_error"] = lg.error_message
            elif lg.results_count > 0:
                entry["status"] = "OK"
        source_health = list(grouped.values())

    # Empty-state audit explanations (never leave panels mysteriously blank)
    max_score = max((s.total for s in scores), default=0)
    search_summary = (
        ", ".join(f"{h['source']} ({h['results']} hits, {h['status']})" for h in source_health)
        if source_health
        else "No search queries logged yet — click 'Run Pipeline Now' (configure SEARCH_PROVIDER=serpapi in backend/.env for Google Jobs)."
    )
    empty_state_reasons = {
        "jobs": (
            f"0 jobs persisted — search audit: {search_summary}"
            if len(jobs) == 0
            else f"{len(jobs)} jobs discovered across portals."
        ),
        "shortlisted": (
            f"0 shortlisted — {len(jobs)} jobs found, top score {max_score} < 70 threshold."
            if shortlisted_count == 0 and len(jobs) > 0
            else (
                f"0 shortlisted — {search_summary}"
                if shortlisted_count == 0
                else f"{shortlisted_count} jobs matched >= 70 threshold."
            )
        ),
        "sent": (
            f"0 sent — SEND_MODE is {settings.send_mode}; {drafts_count} draft(s) ready in Approval Queue."
            if sent_count == 0
            else f"{sent_count} application(s) sent."
        ),
        "top_jobs": (
            f"No scored jobs yet. Search audit: {search_summary}"
            if not top_jobs
            else "Showing top scored jobs."
        ),
    }

    # A5 Critic quality summary & A3 A/B variant conversion summary & A1 latest insight
    critiques = db.execute(select(Critique)).scalars().all()
    by_artifact: dict[str, list[float]] = {}
    for cr in critiques:
        by_artifact.setdefault(cr.artifact, []).append(cr.score)
    avg_by_artifact = {
        art: round(sum(scores_list) / len(scores_list), 1)
        for art, scores_list in by_artifact.items()
    }
    critic_summary = {
        "avg_by_artifact": avg_by_artifact,
        "total_critiques": len(critiques),
        "needs_manual_review": sum(1 for a in apps if a.needs_manual_review),
    }

    variant_stats: dict[str, dict[str, Any]] = {
        "A": {"total": 0, "positive": 0, "rate": 0.0},
        "B": {"total": 0, "positive": 0, "rate": 0.0},
    }
    for j in jobs:
        if j.resume_variant in variant_stats:
            vs = variant_stats[j.resume_variant]
            vs["total"] += 1
            if j.outcome in {"Interview", "Offer", "Responded"}:
                vs["positive"] += 1
    for vs in variant_stats.values():
        vs["rate"] = round((vs["positive"] / vs["total"]) * 100.0, 1) if vs["total"] > 0 else 0.0

    latest_insight = db.execute(
        select(WeeklyInsight).order_by(WeeklyInsight.id.desc()).limit(1)
    ).scalar_one_or_none()
    latest_weekly_insight = (
        {
            "id": latest_insight.id,
            "week": latest_insight.week,
            "approved": latest_insight.approved,
            "report": latest_insight.report_json,
        }
        if latest_insight
        else None
    )

    return DashboardStats(
        kpis=kpis,
        funnel=funnel,
        score_distribution=score_distribution,
        top_jobs=top_jobs,
        urgent_replies=urgent_replies,
        source_health=source_health,
        empty_state_reasons=empty_state_reasons,
        critic_summary=critic_summary,
        variant_stats=variant_stats,
        latest_weekly_insight=latest_weekly_insight,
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


@exports_router.get("/master-tracker.xlsx", summary="Sync and download Job_Master_Tracker.xlsx")
def download_master_tracker_xlsx(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> FileResponse:
    """Sync SQLite -> Job_Master_Tracker.xlsx (Summary, Active_Applications, Archive, History_Log) and serve."""
    xlsx_path = sync_to_excel(db, settings.data_dir)
    return FileResponse(
        path=xlsx_path,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename=xlsx_path.name,
    )


@exports_router.post("/sync", summary="On-demand sync of SQLite -> Job_Master_Tracker.xlsx")
def trigger_master_excel_sync(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, str]:
    xlsx_path = sync_to_excel(db, settings.data_dir)
    return {"path": str(xlsx_path), "filename": xlsx_path.name}
