"""Phase 10: Build 8-section morning report, save Run_Logs markdown, and persist Run summary."""

from __future__ import annotations

from app.agent.phases import RunContext
from app.models import Company
from app.utils.time_ist import format_ist, utc_now, utc_now_iso


def run_report(ctx: RunContext) -> str:
    """Format and persist the Phase 10 morning report."""
    now = utc_now()
    top_jobs = sorted(ctx.shortlisted, key=lambda pair: pair[1].total, reverse=True)[:5]
    sorted_gaps = sorted(ctx.skill_gaps.items(), key=lambda kv: len(kv[1]), reverse=True)

    lines: list[str] = [
        f"# JobPilot Run Report — {format_ist(now)}",
        "",
        f"**Run ID:** {ctx.run.id} | **Send Mode:** {ctx.send_mode}",
        "",
        "## 1. URGENT: Replies Needing Attention",
    ]
    if ctx.urgent_replies:
        for rep in ctx.urgent_replies:
            lines.append(
                f"- **{rep['company']}** ({rep['title']}) — [{rep['classification']}] {rep['summary']} (Draft reply ready in Approval Queue)"
            )
    else:
        lines.append("- None")

    lines.extend(
        [
            "",
            "## 2. Counts",
            f"- Found: {ctx.counts['found']}",
            f"- Shortlisted: {ctx.counts['shortlisted']}",
            f"- Applied-docs ready: {ctx.counts['docs_ready']}",
            f"- Drafts created: {ctx.counts['drafts']}",
            f"- Sent: {ctx.counts['sent']}",
            f"- Skipped: {ctx.counts['skipped']}",
            f"- Replies processed: {ctx.counts['replies_processed']}",
            f"- Errors: {len(ctx.errors)}",
            "",
            "## 3. Top 5 Jobs by Fit Score",
        ]
    )
    if top_jobs:
        for job, score in top_jobs:
            comp = ctx.db.get(Company, job.company_id)
            comp_name = comp.name if comp else "Company"
            lines.append(
                f"- **{job.title}** @ {comp_name} ({job.location}) — **{score.total}/100** | {score.reason} | {job.url} | Status: {job.status.value}"
            )
    else:
        lines.append("- No shortlisted jobs this run.")

    lines.extend(["", "## 4. Jobs Needing Manual Portal Apply"])
    if ctx.manual_apply_jobs:
        for item in ctx.manual_apply_jobs:
            lines.append(f"- {item['company']} — {item['title']}: {item['url']}")
    else:
        lines.append("- None")

    lines.extend(["", "## 5. Follow-up Drafts Created"])
    if ctx.follow_ups_created:
        for fu in ctx.follow_ups_created:
            lines.append(f"- {fu['company']} — {fu['title']}")
    else:
        lines.append("- None")

    lines.extend(["", "## 6. Recurring Skill Gaps"])
    if sorted_gaps:
        for skill, job_ids in sorted_gaps[:10]:
            lines.append(f"- {skill}: {len(set(job_ids))} JD(s)")
    else:
        lines.append("- None")

    lines.extend(["", "## 7. Failures / Blocked Portals / Tool Errors"])
    if ctx.errors:
        for err in ctx.errors:
            lines.append(f"- {err}")
    else:
        lines.append("- None")

    lines.extend(["", "## 8. Assumptions"])
    if ctx.assumptions:
        for asm in ctx.assumptions:
            lines.append(f"- {asm}")
    else:
        lines.append("- Standard Facts Ledger & India-market defaults applied.")

    report_md = "\n".join(lines) + "\n"
    if ctx.run_log_path is not None:
        ctx.run_log_path.write_text(report_md, encoding="utf-8")

    ctx.run.finished_at = utc_now_iso()
    ctx.run.status = "COMPLETED_WITH_ERRORS" if ctx.errors else "COMPLETED"
    ctx.run.counts_json = ctx.counts
    ctx.run.errors_json = ctx.errors
    ctx.run.report_md = report_md
    ctx.db.commit()
    return report_md
