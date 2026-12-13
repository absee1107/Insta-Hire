"""Pydantic schemas for applications, emails, replies, and timelines."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from app.models.enums import ApplicationStatus, PortalApplyStatus


class DocumentRead(BaseModel):
    id: int
    kind: str
    file_path: str
    sha256: str
    version: int


class EmailRead(BaseModel):
    id: int
    application_id: int
    direction: str
    kind: str
    to_addr: str
    cc: str
    subject: str
    body: str
    attachments: list[str]
    status: str
    gate_results: dict[str, Any]
    sent_at: str | None


class ChangeLogRead(BaseModel):
    id: int
    entity_table: str
    entity_id: int
    field: str
    old_value: str
    new_value: str
    changed_by: str
    reason: str
    changed_at: str


class ApplicationListItem(BaseModel):
    id: int
    job_id: int
    job_title: str
    company_name: str
    location: str
    job_url: str
    fit_score: int | None
    status: str
    portal_apply: str
    contact_email: str | None
    contact_confidence: str | None
    email_status: str | None
    follow_up_due: str | None
    folder_path: str
    remarks: str
    needs_manual_review: bool = False
    negotiation_flag: str = ""
    ats_score: float | None = None
    resume_variant: str | None = None
    workflow_stage: str = "Discovered"
    updated_at: str


class ApplicationDetailRead(ApplicationListItem):
    jd_text: str
    matched_skills: list[str]
    gaps: list[str]
    base_resume_text: str
    tailored_resume_text: str
    cover_letter_text: str
    documents: list[DocumentRead]
    emails: list[EmailRead]
    timeline: list[ChangeLogRead]
    tailoring_diff: dict[str, Any] = {}
    interview_prep: dict[str, Any] = {}
    company_brief: dict[str, Any] = {}
    salary_benchmark: dict[str, Any] = {}
    ats_reports: list[dict[str, Any]] = []
    critiques: list[dict[str, Any]] = []
    negotiation_prep: dict[str, Any] = {}


class ApplicationPatchRequest(BaseModel):
    status: ApplicationStatus | None = None
    portal_apply: PortalApplyStatus | None = None
    remarks: str | None = None
    follow_up_due: str | None = None
    offer_amount: float | None = None
    reason: str = "Updated by candidate"


class EmailSendRequest(BaseModel):
    to_addr: str | None = None
    subject: str | None = None
    body: str | None = None


class ReplyItemRead(BaseModel):
    id: int
    application_id: int
    company_name: str
    job_title: str
    event_type: str
    from_addr: str
    summary: str
    occurred_at: str
    next_action: str
    suggested_draft: EmailRead | None = None
