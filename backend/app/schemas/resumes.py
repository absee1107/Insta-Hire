"""Pydantic schemas for resume upload and Facts Ledger endpoints."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class ResumeRead(BaseModel):
    """Summary metadata for an uploaded resume."""

    id: int
    file_path: str
    sha256: str
    uploaded_at: str
    is_active: bool
    ledger_version: int | None = None
    materially_changed: bool = False


class FactsLedgerRead(BaseModel):
    """Parsed Facts Ledger payload for a resume."""

    id: int
    resume_id: int
    version: int
    ledger: dict[str, Any]
