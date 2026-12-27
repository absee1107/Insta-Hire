"""Phase 0: Preflight checks, run lock, Facts Ledger load, and mailbox check."""

from __future__ import annotations

from sqlalchemy import select

from app.agent.phases import RunContext
from app.models import CandidateProfile
from app.repositories import acquire_run_lock, get_setting
from app.services.facts_ledger import get_active_ledger, write_master_ledger_file
from app.utils.time_ist import format_ist, utc_now


def run_preflight(ctx: RunContext) -> bool:
    """Acquire DB lock, create run folders, load active Facts Ledger, verify mailbox."""
    if not acquire_run_lock(ctx.db, ctx.run.id):
        ctx.errors.append("Another run is currently active; aborting.")
        ctx.log_event("PHASE_0", "Run lock already held by another run", level="ERROR")
        return False

    now = utc_now()
    date_str = format_ist(now, "%Y-%m-%d")
    run_logs_dir = ctx.settings.applications_dir / "Run_Logs"
    run_logs_dir.mkdir(parents=True, exist_ok=True)
    ctx.settings.applications_dir.mkdir(parents=True, exist_ok=True)
    ctx.run_log_path = run_logs_dir / f"{date_str}_run_log.md"

    ctx.profile = ctx.db.execute(select(CandidateProfile).limit(1)).scalar_one_or_none()
    if ctx.profile is None:
        ctx.assumptions.append("CandidateProfile not configured; using Facts Ledger identity defaults.")

    active = get_active_ledger(ctx.db)
    if active is None and ctx.settings.app_env != "test":
        from app.services.gcs_state import bootstrap_gmail_token_from_gcs, bootstrap_master_resume_from_gcs

        if bootstrap_master_resume_from_gcs(ctx.db, ctx.settings):
            active = get_active_ledger(ctx.db)
        bootstrap_gmail_token_from_gcs(ctx.settings)
    if active is None:
        ctx.errors.append("No active resume / Facts Ledger found. Upload a resume first.")
        ctx.log_event("PHASE_0", "Missing active Facts Ledger", level="ERROR")
        return False

    # Switch to GmailEmailProvider if DB override MAIL_PROVIDER=gmail is set and token is present
    gmail_tok = ctx.settings.effective_gmail_token_file
    if str(get_setting(ctx.db, "MAIL_PROVIDER", "")).lower() == "gmail" and gmail_tok.exists():
        from app.agent.tools.mail import GmailEmailProvider

        ctx.mail_provider = GmailEmailProvider(gmail_tok, verify_refresh=(ctx.settings.app_env != "test"))

    resume_row, ledger_row = active
    ctx.ledger = ledger_row.ledger_json
    write_master_ledger_file(ctx.settings.data_dir, ctx.ledger)
    if resume_row.parsed_json.get("materially_changed"):
        ctx.log_event("PHASE_0", "Resume changed materially since previous ledger.")

    # Override send_mode from DB settings if stored, unless explicitly forced
    db_send_mode = get_setting(ctx.db, "SEND_MODE")
    if not ctx.send_mode and isinstance(db_send_mode, str):
        ctx.send_mode = db_send_mode
    if not ctx.send_mode:
        ctx.send_mode = ctx.settings.send_mode

    if not ctx.mail_provider.verify_access():
        ctx.send_mode = "DRAFT_ONLY"
        msg = "Mailbox access unavailable; downgraded SEND_MODE to DRAFT_ONLY (local drafts)."
        ctx.assumptions.append(msg)
        ctx.log_event("PHASE_0", msg, level="WARNING")
    else:
        ctx.log_event("PHASE_0", f"Preflight complete at {format_ist(now)}; mode={ctx.send_mode}")

    ctx.db.commit()
    return True
