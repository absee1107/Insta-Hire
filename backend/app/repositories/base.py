"""Shared repository utilities for settings and DB-level run locking."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import Run, RunLock, Setting
from app.utils.time_ist import utc_now, utc_now_iso


def get_setting(db: Session, key: str, default: Any = None) -> Any:
    """Read a JSON setting by key from the settings table."""
    row = db.get(Setting, key)
    return row.value_json if row is not None else default


def upsert_setting(db: Session, key: str, value: Any) -> Setting:
    """Insert or update a setting row."""
    row = db.get(Setting, key)
    if row is None:
        row = Setting(key=key, value_json=value)
        db.add(row)
    else:
        row.value_json = value
    db.flush()
    return row


def _is_lock_stale(db: Session, lock: RunLock, stale_minutes: int = 15) -> bool:
    """Return True if a held lock points to a finished run or exceeded stale_minutes."""
    if lock.run_id is not None:
        holder = db.get(Run, lock.run_id)
        if holder is not None and holder.status != "RUNNING":
            return True
    if lock.acquired_at:
        try:
            acq = datetime.fromisoformat(lock.acquired_at)
            if acq.tzinfo is None:
                acq = acq.replace(tzinfo=UTC)
            if (utc_now() - acq) > timedelta(minutes=stale_minutes):
                if lock.run_id is not None:
                    holder = db.get(Run, lock.run_id)
                    if holder is not None and holder.status == "RUNNING":
                        holder.status = "FAILED"
                        holder.finished_at = utc_now_iso()
                        holder.errors_json = list(holder.errors_json or []) + [
                            "Cleared stale run lock after timeout."
                        ]
                return True
        except ValueError:
            return True
    return False


def acquire_run_lock(db: Session, run_id: int, stale_minutes: int = 15) -> bool:
    """Acquire the singleton DB run lock row (id=1); reclaims stale locks automatically."""
    lock = db.execute(select(RunLock).where(RunLock.id == 1)).scalar_one_or_none()
    now_iso = utc_now_iso()
    if lock is None:
        lock = RunLock(id=1, run_id=run_id, is_locked=True, acquired_at=now_iso)
        db.add(lock)
        db.commit()
        return True
    if lock.is_locked and not _is_lock_stale(db, lock, stale_minutes=stale_minutes):
        return False
    lock.is_locked = True
    lock.run_id = run_id
    lock.acquired_at = now_iso
    db.commit()
    return True


def release_run_lock(db: Session, run_id: int | None = None) -> None:
    """Release the singleton DB run lock if held (optionally matching run_id)."""
    lock = db.get(RunLock, 1)
    if lock is None:
        return
    if run_id is not None and lock.run_id not in (None, run_id):
        return
    lock.is_locked = False
    lock.run_id = None
    lock.acquired_at = None
    db.commit()
