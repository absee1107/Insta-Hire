"""Freelance bid drafting and management API endpoints (Task 25)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, get_db, verify_api_key
from app.config import Settings
from app.models import CandidateProfile, FreelanceBid
from app.services.facts_ledger import get_active_ledger
from app.services.freelance import create_or_get_freelance_bid
from app.services.llm_client import build_llm_client

router = APIRouter(
    prefix="/freelance",
    tags=["freelance"],
    dependencies=[Depends(verify_api_key)],
)


class FreelanceBidRead(BaseModel):
    id: int
    job_id: int | None
    platform: str
    title: str
    client_name: str
    url: str
    budget_text: str
    skills: list[str]
    scope_summary: str
    proposal_text: str
    proposed_rate: str
    estimated_timeline: str
    status: str
    notes: str
    ts: str


class FreelanceGenerateRequest(BaseModel):
    title: str = Field(..., min_length=2)
    jd_text: str = Field(..., min_length=5)
    platform: str = "upwork"
    client_name: str = ""
    url: str = ""
    budget_text: str = ""


class FreelancePatchRequest(BaseModel):
    status: str | None = None
    proposal_text: str | None = None
    proposed_rate: str | None = None
    estimated_timeline: str | None = None
    notes: str | None = None


def _to_read(row: FreelanceBid) -> FreelanceBidRead:
    return FreelanceBidRead(
        id=row.id,
        job_id=row.job_id,
        platform=row.platform,
        title=row.title,
        client_name=row.client_name,
        url=row.url,
        budget_text=row.budget_text,
        skills=list(row.skills_json or []),
        scope_summary=row.scope_summary,
        proposal_text=row.proposal_text,
        proposed_rate=row.proposed_rate,
        estimated_timeline=row.estimated_timeline,
        status=row.status,
        notes=row.notes,
        ts=row.ts,
    )


@router.get("", response_model=list[FreelanceBidRead], summary="List drafted/submitted freelance bids")
def list_freelance_bids(
    status: str | None = Query(default=None),
    platform: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[FreelanceBidRead]:
    stmt = select(FreelanceBid)
    if status:
        stmt = stmt.where(FreelanceBid.status == status)
    if platform:
        stmt = stmt.where(FreelanceBid.platform == platform.lower())
    rows = db.execute(stmt.order_by(FreelanceBid.id.desc())).scalars().all()
    return [_to_read(r) for r in rows]


@router.post("/generate", response_model=FreelanceBidRead, summary="Parse a freelance brief and draft a bid proposal")
def generate_freelance_bid_endpoint(
    payload: FreelanceGenerateRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> FreelanceBidRead:
    active = get_active_ledger(db)
    ledger = active[1].ledger_json if active else {}
    profile = db.execute(select(CandidateProfile).limit(1)).scalar_one_or_none()
    row = create_or_get_freelance_bid(
        db=db,
        title=payload.title,
        jd_text=payload.jd_text,
        platform=payload.platform,
        client_name=payload.client_name,
        url=payload.url,
        budget_text=payload.budget_text,
        ledger=ledger,
        profile=profile,
        gemini=build_llm_client(settings),
    )
    db.commit()
    db.refresh(row)
    return _to_read(row)


@router.patch("/{bid_id}", response_model=FreelanceBidRead, summary="Update freelance bid status or proposal text")
def update_freelance_bid(
    bid_id: int,
    payload: FreelancePatchRequest,
    db: Session = Depends(get_db),
) -> FreelanceBidRead:
    row = db.get(FreelanceBid, bid_id)
    if row is None:
        raise HTTPException(status_code=404, detail={"code": "NOT_FOUND", "message": "Freelance bid not found.", "details": None})
    if payload.status is not None:
        row.status = payload.status
    if payload.proposal_text is not None:
        row.proposal_text = payload.proposal_text
    if payload.proposed_rate is not None:
        row.proposed_rate = payload.proposed_rate
    if payload.estimated_timeline is not None:
        row.estimated_timeline = payload.estimated_timeline
    if payload.notes is not None:
        row.notes = payload.notes
    db.commit()
    db.refresh(row)
    return _to_read(row)
