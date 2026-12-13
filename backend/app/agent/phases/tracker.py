"""Phase 9: Persist aggregated skill gaps and regenerate Tracker.xlsx from SQLite."""

from __future__ import annotations

from app.agent.phases import RunContext
from app.agent.tools.excel import export_tracker_xlsx, sync_to_excel
from app.models import SkillGap


def run_tracker_export(ctx: RunContext) -> None:
    """Save SkillGap summary rows and sync Tracker.xlsx + Job_Master_Tracker.xlsx from DB."""
    for skill, job_ids in ctx.skill_gaps.items():
        unique_ids = sorted(set(job_ids))
        ctx.db.add(
            SkillGap(
                run_id=ctx.run.id,
                skill=skill,
                frequency=len(unique_ids),
                example_job_ids_json=unique_ids,
            )
        )
    ctx.db.commit()

    try:
        out_path = export_tracker_xlsx(ctx.db, ctx.settings.data_dir)
        master_path = sync_to_excel(ctx.db, ctx.settings.data_dir)
        ctx.log_event("PHASE_9", f"Exported trackers to {out_path} and {master_path}")
    except Exception as exc:
        err = f"Excel export failed: {exc}"
        ctx.errors.append(err)
        ctx.log_event("PHASE_9", err, level="ERROR")
    ctx.db.commit()
