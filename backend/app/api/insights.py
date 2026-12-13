"""Weekly Insights API endpoints (Advancement 1 closed-loop feedback)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, get_db, verify_api_key
from app.config import Settings
from app.models import WeeklyInsight
from app.services.feedback_engine import compute_weekly_insights
from app.services.llm_client import build_llm_client
from app.utils.time_ist import utc_now_iso

router = APIRouter(
    prefix="/insights",
    tags=["insights"],
    dependencies=[Depends(verify_api_key)],
)


class WeeklyInsightRead(BaseModel):
    id: int
    week: str
    report: dict[str, Any]
    approved: bool
    approved_at: str | None
    created_at: str


def _to_read(row: WeeklyInsight) -> WeeklyInsightRead:
    return WeeklyInsightRead(
        id=row.id,
        week=row.week,
        report=row.report_json,
        approved=row.approved,
        approved_at=row.approved_at,
        created_at=row.created_at,
    )


@router.get("", response_model=list[WeeklyInsightRead], summary="List weekly feedback insights")
def list_insights(db: Session = Depends(get_db)) -> list[WeeklyInsightRead]:
    rows = db.execute(select(WeeklyInsight).order_by(WeeklyInsight.id.desc()).limit(20)).scalars().all()
    return [_to_read(r) for r in rows]


@router.post("/generate", response_model=WeeklyInsightRead, summary="Generate weekly feedback report")
def generate_insight(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> WeeklyInsightRead:
    llm = build_llm_client(settings)
    row = compute_weekly_insights(db=db, llm=llm)
    return _to_read(row)


@router.post("/{insight_id}/approve", response_model=WeeklyInsightRead, summary="Human approves insight proposal")
def approve_insight(insight_id: int, db: Session = Depends(get_db)) -> WeeklyInsightRead:
    row = db.get(WeeklyInsight, insight_id)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "Weekly insight not found.", "details": None},
        )
    row.approved = True
    row.approved_at = utc_now_iso()
    db.commit()
    return _to_read(row)
