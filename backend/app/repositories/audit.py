"""SQLAlchemy audit hooks enforcing change_log on tracked updates and blocking hard deletes."""

from __future__ import annotations

import json
from collections.abc import Generator
from contextlib import contextmanager
from typing import Any

from sqlalchemy import event, inspect
from sqlalchemy.orm import Session

from app.models.entities import (
    Application,
    ChangeLog,
    Company,
    Contact,
    Document,
    Email,
    Job,
    ResponseLog,
)
from app.models.enums import ChangedBy
from app.utils.time_ist import utc_now_iso

TRACKED_UPDATE_TABLES: dict[str, type[Any]] = {
    "applications": Application,
    "emails": Email,
    "contacts": Contact,
    "jobs": Job,
}

NO_HARD_DELETE_MODELS = (
    Application,
    ChangeLog,
    Company,
    Contact,
    Document,
    Email,
    Job,
    ResponseLog,
)

_HOOKS_REGISTERED = False


def _serialize_value(value: Any) -> str:
    """Serialize scalar, enum, or JSON-like values deterministically for change_log."""
    if value is None:
        return ""
    if hasattr(value, "value"):
        return str(value.value)
    if isinstance(value, (dict, list)):
        return json.dumps(value, sort_keys=True, ensure_ascii=False)
    return str(value)


@contextmanager
def change_context(
    session: Session,
    changed_by: ChangedBy = ChangedBy.JOBPILOT,
    reason: str = "",
) -> Generator[None, None, None]:
    """Attach attribution metadata to a SQLAlchemy session for change_log rows."""
    prev_by = session.info.get("changed_by")
    prev_reason = session.info.get("change_reason")
    session.info["changed_by"] = changed_by
    session.info["change_reason"] = reason
    try:
        yield
    finally:
        if prev_by is None:
            session.info.pop("changed_by", None)
        else:
            session.info["changed_by"] = prev_by
        if prev_reason is None:
            session.info.pop("change_reason", None)
        else:
            session.info["change_reason"] = prev_reason


def register_audit_hooks() -> None:
    """Register global SQLAlchemy Session before_flush hooks once."""
    global _HOOKS_REGISTERED
    if _HOOKS_REGISTERED:
        return

    @event.listens_for(Session, "before_flush")
    def _audit_before_flush(session: Session, _flush_context: Any, _instances: Any) -> None:
        for deleted_obj in session.deleted:
            if isinstance(deleted_obj, NO_HARD_DELETE_MODELS):
                raise ValueError(
                    f"Hard deletes are forbidden for {deleted_obj.__tablename__}; "
                    "use status flags instead."
                )

        changed_by_raw = session.info.get("changed_by", ChangedBy.JOBPILOT)
        changed_by = (
            changed_by_raw
            if isinstance(changed_by_raw, ChangedBy)
            else ChangedBy(str(changed_by_raw))
        )
        reason = str(session.info.get("change_reason", ""))
        now_iso = utc_now_iso()

        for obj in list(session.dirty):
            table_name = getattr(obj, "__tablename__", None)
            if table_name not in TRACKED_UPDATE_TABLES:
                continue
            state = inspect(obj)
            if state.deleted:
                continue
            entity_id = getattr(obj, "id", None)
            if entity_id is None:
                continue

            for attr in state.attrs:
                if attr.key in {"created_at", "updated_at"}:
                    continue
                history = attr.history
                if not history.has_changes():
                    continue
                old_val = history.deleted[0] if history.deleted else None
                new_val = history.added[0] if history.added else getattr(obj, attr.key)
                old_str = _serialize_value(old_val)
                new_str = _serialize_value(new_val)
                if old_str == new_str:
                    continue
                session.add(
                    ChangeLog(
                        entity_table=table_name,
                        entity_id=int(entity_id),
                        field=attr.key,
                        old_value=old_str,
                        new_value=new_str,
                        changed_by=changed_by,
                        reason=reason,
                        changed_at=now_iso,
                    )
                )

    _HOOKS_REGISTERED = True
