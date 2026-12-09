"""Phase 3: Fetch full JD and compute 0-100 fit score against Facts Ledger."""

from __future__ import annotations

from app.agent.phases import RunContext
from app.models import ChangedBy, Company, JobScore, JobStatus, ScoreDecision
from app.repositories import change_context
from app.services.scoring import score_job_against_ledger
from app.utils.hashing import sha256_text


def run_score(ctx: RunContext) -> None:
    """Fetch complete JD pages and score each candidate job."""
    cand_exp = ctx.profile.total_exp_years if ctx.profile else None

    with change_context(ctx.db, changed_by=ChangedBy.JOBPILOT, reason="Phase 3 JD fetch and fit scoring"):
        for job in ctx.candidate_jobs:
            company = ctx.db.get(Company, job.company_id)
            comp_name = company.name if company else "Unknown"

            if job.url.startswith(("http://", "https://")) and len(job.jd_text) < 400:
                fetched = ctx.fetcher.fetch_jd(job.url, fallback_text=job.jd_text)
                if fetched.blocked:
                    ctx.log_event("PHASE_3", f"Fetch blocked for {job.url}: {fetched.block_reason}", level="WARNING")
                if len(fetched.jd_text) > len(job.jd_text):
                    job.jd_text = fetched.jd_text
                    job.jd_hash = sha256_text(fetched.jd_text)
                if fetched.keywords:
                    job.keywords_json = fetched.keywords
                if fetched.exp_min is not None:
                    job.exp_min = fetched.exp_min
                if fetched.exp_max is not None:
                    job.exp_max = fetched.exp_max

            breakdown = score_job_against_ledger(
                title=job.title,
                company_name=comp_name,
                location=job.location,
                work_mode=job.work_mode,
                jd_text=job.jd_text,
                ledger=ctx.ledger,
                exp_min=job.exp_min,
                exp_max=job.exp_max,
                candidate_exp_years=cand_exp,
            )

            score_row = JobScore(
                job_id=job.id,
                total=breakdown.total,
                skills=breakdown.skills,
                seniority=breakdown.seniority,
                domain=breakdown.domain,
                location=breakdown.location,
                quality=breakdown.quality,
                penalties_json=breakdown.penalties,
                matched_json=breakdown.matched,
                gaps_json=breakdown.gaps,
                decision=breakdown.decision,
                reason=breakdown.reason,
            )
            ctx.db.add(score_row)

            for gap in breakdown.gaps:
                ctx.skill_gaps.setdefault(gap, []).append(job.id)

            if breakdown.decision == ScoreDecision.APPLY:
                job.status = JobStatus.SHORTLISTED
                ctx.counts["shortlisted"] += 1
                ctx.shortlisted.append((job, score_row))
            else:
                job.status = JobStatus.SKIPPED
                ctx.counts["skipped"] += 1

    ctx.db.commit()
    ctx.log_event("PHASE_3", f"Shortlisted={ctx.counts['shortlisted']}, Skipped={ctx.counts['skipped']}")
