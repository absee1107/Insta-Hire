"""Advancement 1: Closed-Loop Feedback Engine & Weekly Insights Generator."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Application, ApplicationStatus, Email, EmailDirection, EmailStatus, Job, JobScore, WeeklyInsight
from app.services.llm_client import LLMClient
from app.utils.time_ist import format_ist, utc_now, utc_now_iso

POSITIVE_OUTCOMES = {"Interview", "Offer", "Responded"}


def mark_stale_no_response_jobs(db: Session, days: int = 14) -> int:
    """Tag SENT applications older than 14 days with no outcome as No_Response_After_14d."""
    cutoff = (datetime.now(UTC) - timedelta(days=days)).isoformat()
    apps = db.execute(
        select(Application).where(Application.status == ApplicationStatus.APPLIED)
    ).scalars().all()
    tagged = 0
    for app in apps:
        job = db.get(Job, app.job_id)
        if job is None or job.outcome is not None:
            continue
        sent_email = db.execute(
            select(Email)
            .where(
                Email.application_id == app.id,
                Email.direction == EmailDirection.OUT,
                Email.status == EmailStatus.SENT,
                Email.sent_at <= cutoff,
            )
            .limit(1)
        ).scalar_one_or_none()
        if sent_email is not None:
            job.outcome = "No_Response_After_14d"
            job.outcome_date = utc_now_iso()
            job.outcome_detail = {"auto_tagged": True, "days": days}
            tagged += 1
    db.flush()
    return tagged


def _rate_bucket() -> dict[str, Any]:
    return {"total": 0, "positive": 0, "interviews": 0, "rejected": 0, "response_rate": 0.0}


def _finalize_rates(buckets: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    for stats in buckets.values():
        total = stats["total"]
        stats["response_rate"] = round((stats["positive"] / total) * 100.0, 1) if total > 0 else 0.0
    return buckets


def compute_weekly_insights(
    db: Session,
    llm: LLMClient | None = None,
) -> WeeklyInsight:
    """Aggregate outcomes by score band, keyword, source, and A/B variant; propose weight updates."""
    jobs = db.execute(select(Job)).scalars().all()

    by_score_band: dict[str, dict[str, Any]] = {
        "<70": _rate_bucket(),
        "70-79": _rate_bucket(),
        "80-89": _rate_bucket(),
        "90-100": _rate_bucket(),
    }
    by_source: dict[str, dict[str, Any]] = {}
    by_keyword: dict[str, dict[str, Any]] = {}
    by_variant: dict[str, dict[str, Any]] = {"A": _rate_bucket(), "B": _rate_bucket()}

    for job in jobs:
        score = db.execute(
            select(JobScore).where(JobScore.job_id == job.id).order_by(JobScore.id.desc()).limit(1)
        ).scalar_one_or_none()
        total_score = score.total if score else 0
        band = (
            "<70"
            if total_score < 70
            else "70-79"
            if total_score < 80
            else "80-89"
            if total_score < 90
            else "90-100"
        )

        is_pos = job.outcome in POSITIVE_OUTCOMES
        is_int = job.outcome in {"Interview", "Offer"}
        is_rej = job.outcome == "Rejected"

        for target in (
            by_score_band[band],
            by_source.setdefault(job.source_portal, _rate_bucket()),
        ):
            target["total"] += 1
            if is_pos:
                target["positive"] += 1
            if is_int:
                target["interviews"] += 1
            if is_rej:
                target["rejected"] += 1

        if job.resume_variant in by_variant:
            vt = by_variant[job.resume_variant]
            vt["total"] += 1
            if is_pos:
                vt["positive"] += 1
            if is_int:
                vt["interviews"] += 1
            if is_rej:
                vt["rejected"] += 1

        for kw in job.keywords_json:
            kt = by_keyword.setdefault(kw, _rate_bucket())
            kt["total"] += 1
            if is_pos:
                kt["positive"] += 1
            if is_int:
                kt["interviews"] += 1
            if is_rej:
                kt["rejected"] += 1

    _finalize_rates(by_score_band)
    _finalize_rates(by_source)
    _finalize_rates(by_keyword)
    _finalize_rates(by_variant)

    proposals: list[str] = []
    if by_score_band["80-89"]["response_rate"] > by_score_band["70-79"]["response_rate"]:
        proposals.append(
            f"Scores 80-89 achieved {by_score_band['80-89']['response_rate']}% response rate vs "
            f"{by_score_band['70-79']['response_rate']}% in 70-79 — propose raising apply threshold to 80."
        )
    if by_variant["A"]["total"] > 0 and by_variant["B"]["total"] > 0:
        a_rate = by_variant["A"]["response_rate"]
        b_rate = by_variant["B"]["response_rate"]
        if a_rate != b_rate:
            winner = "A (achievement-led)" if a_rate > b_rate else "B (skills-led)"
            proposals.append(
                f"Resume Variant {winner} leads conversion ({max(a_rate, b_rate)}% vs {min(a_rate, b_rate)}%)."
            )
    if not proposals:
        proposals.append("Collecting application outcomes; keep current scoring weights (human approval required).")

    if llm and llm.is_configured and len(jobs) > 0:
        summary_prompt = (
            f"Analyze these job application outcome stats and write 2 concise recommendations (never auto-apply):\n"
            f"Score bands: {by_score_band}\nVariants: {by_variant}\nSources: {by_source}"
        )
        ai_note = llm.generate("Provide concise bullet recommendations based only on the supplied stats.", summary_prompt)
        if ai_note:
            proposals.append(ai_note)

    week_label = format_ist(utc_now(), "%Y-W%W")
    report_json: dict[str, Any] = {
        "week": week_label,
        "total_jobs_analyzed": len(jobs),
        "by_score_band": by_score_band,
        "by_source": by_source,
        "by_keyword": dict(sorted(by_keyword.items(), key=lambda kv: kv[1]["total"], reverse=True)[:12]),
        "by_variant": by_variant,
        "proposed_changes": proposals,
        "auto_applied": False,
    }

    row = WeeklyInsight(week=week_label, report_json=report_json, approved=False)
    db.add(row)
    db.commit()
    return row
