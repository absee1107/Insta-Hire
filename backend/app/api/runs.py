"""Runs API endpoints for triggering and inspecting daily JobPilot runs."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.orchestrator import execute_daily_run
from app.api.deps import get_app_settings, get_db, verify_api_key
from app.config import Settings
from app.models import Run, RunEvent
from app.repositories import get_setting, upsert_setting

router = APIRouter(
    prefix="/runs",
    tags=["runs"],
    dependencies=[Depends(verify_api_key)],
)


class RunTriggerRequest(BaseModel):
    send_mode: Literal["DRAFT_ONLY", "AUTO_SEND"] | None = None


class RunEventRead(BaseModel):
    id: int
    level: str
    phase: str
    message: str
    payload: dict[str, Any]
    at: str


class RunRead(BaseModel):
    id: int
    started_at: str
    finished_at: str | None
    status: str
    counts: dict[str, Any]
    errors: list[str]
    report_md: str


class RunDetailRead(RunRead):
    events: list[RunEventRead]


def _to_run_read(run: Run) -> RunRead:
    return RunRead(
        id=run.id,
        started_at=run.started_at,
        finished_at=run.finished_at,
        status=run.status,
        counts=run.counts_json,
        errors=run.errors_json,
        report_md=run.report_md,
    )


@router.post("", response_model=RunRead, status_code=status.HTTP_201_CREATED, summary="Start a run")
def trigger_run(
    payload: RunTriggerRequest | None = None,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> RunRead:
    """Trigger an end-to-end JobPilot run with Idempotency-Key protection."""
    if idempotency_key:
        cache_key = f"idempotency:run:{idempotency_key}"
        existing_run_id = get_setting(db, cache_key)
        if existing_run_id is not None:
            existing = db.get(Run, int(existing_run_id))
            if existing is not None:
                return _to_run_read(existing)

    send_mode_override = payload.send_mode if payload else None
    run = execute_daily_run(db=db, settings=settings, send_mode_override=send_mode_override)

    if idempotency_key:
        upsert_setting(db, f"idempotency:run:{idempotency_key}", run.id)
        db.commit()

    return _to_run_read(run)


@router.get("", response_model=list[RunRead], summary="List run history")
def list_runs(db: Session = Depends(get_db)) -> list[RunRead]:
    """List past and active runs newest first."""
    runs = db.execute(select(Run).order_by(Run.id.desc()).limit(50)).scalars().all()
    return [_to_run_read(r) for r in runs]


@router.get("/latest", response_model=RunDetailRead, summary="Get latest run detail and events")
def get_latest_run(db: Session = Depends(get_db)) -> RunDetailRead:
    """Return the most recent run report, counts, errors, and structured run_events."""
    run = db.execute(select(Run).order_by(Run.id.desc()).limit(1)).scalar_one_or_none()
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "No runs found yet.", "details": None},
        )
    events = db.execute(
        select(RunEvent).where(RunEvent.run_id == run.id).order_by(RunEvent.id.asc())
    ).scalars().all()
    return RunDetailRead(
        **_to_run_read(run).model_dump(),
        events=[
            RunEventRead(
                id=e.id,
                level=e.level,
                phase=e.phase,
                message=e.message,
                payload=e.payload_json,
                at=e.at,
            )
            for e in events
        ],
    )


@router.get("/{run_id}", response_model=RunDetailRead, summary="Get run detail and events")
def get_run_detail(run_id: int, db: Session = Depends(get_db)) -> RunDetailRead:
    """Return run report, counts, errors, and structured run_events."""
    run = db.get(Run, run_id)
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "Run not found.", "details": None},
        )
    events = db.execute(
        select(RunEvent).where(RunEvent.run_id == run.id).order_by(RunEvent.id.asc())
    ).scalars().all()
    return RunDetailRead(
        **_to_run_read(run).model_dump(),
        events=[
            RunEventRead(
                id=e.id,
                level=e.level,
                phase=e.phase,
                message=e.message,
                payload=e.payload_json,
                at=e.at,
            )
            for e in events
        ],
    )
