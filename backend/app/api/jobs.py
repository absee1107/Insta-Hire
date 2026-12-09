"""Jobs listing and detail API endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_db, verify_api_key
from app.models import Application, Company, Job, JobScore, JobStatus
from app.schemas.common import PaginatedResponse
from app.schemas.jobs import JobDetailRead, JobListItem, JobScoreRead

router = APIRouter(
    prefix="/jobs",
    tags=["jobs"],
    dependencies=[Depends(verify_api_key)],
)


def _latest_score(db: Session, job_id: int) -> JobScore | None:
    return db.execute(
        select(JobScore).where(JobScore.job_id == job_id).order_by(JobScore.id.desc()).limit(1)
    ).scalar_one_or_none()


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
        app_row = db.execute(
            select(Application.id).where(Application.job_id == job.id).limit(1)
        ).scalar_one_or_none()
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
                decision=score.decision.value if score else None,
                application_id=app_row,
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
    app_row = db.execute(
        select(Application.id).where(Application.job_id == job.id).limit(1)
    ).scalar_one_or_none()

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
        decision=score.decision.value if score else None,
        application_id=app_row,
        created_at=job.created_at,
        jd_text=job.jd_text,
        keywords=job.keywords_json,
        score=score_read,
    )
