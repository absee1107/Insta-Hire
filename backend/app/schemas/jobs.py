"""Pydantic schemas for jobs listing and job detail endpoints."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class JobScoreRead(BaseModel):
    """Breakdown of a job fit score."""

    id: int
    total: int
    skills: int
    seniority: int
    domain: int
    location: int
    quality: int
    penalties: list[dict[str, Any]]
    matched: list[str]
    gaps: list[str]
    decision: str
    reason: str


class JobListItem(BaseModel):
    """Job row returned by GET /api/v1/jobs."""

    id: int
    source_portal: str
    source_job_id: str
    url: str
    company_id: int
    company_name: str
    title: str
    location: str
    work_mode: str
    exp_min: int | None
    exp_max: int | None
    salary_text: str
    posted_at: str | None
    apply_method: str
    status: str
    fit_score: int | None = None
    decision: str | None = None
    application_id: int | None = None
    created_at: str


class JobDetailRead(JobListItem):
    """Detailed JD, keywords, and score breakdown for GET /api/v1/jobs/{id}."""

    jd_text: str
    keywords: list[str]
    score: JobScoreRead | None = None
