"""Daily pipeline orchestrator executing Phases 0-10 sequentially and safely."""

from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from app.agent.phases import RunContext
from app.agent.phases.contacts import run_contacts
from app.agent.phases.preflight import run_preflight
from app.agent.phases.report import run_report
from app.agent.phases.score import run_score
from app.agent.phases.search import run_search
from app.agent.phases.sync_replies import run_sync_replies
from app.agent.phases.tailor import run_application_bundles
from app.agent.phases.tracker import run_tracker_export
from app.agent.tools.fetch import WebFetcher
from app.agent.tools.mail import EmailProvider, build_email_provider
from app.agent.tools.search import SearchProvider, build_search_provider
from app.config import Settings
from app.models import Run
from app.repositories import release_run_lock
from app.services.gemini_client import GeminiClient
from app.utils.logging import run_id_var
from app.utils.time_ist import utc_now_iso

logger = logging.getLogger(__name__)


def execute_daily_run(
    db: Session,
    settings: Settings,
    send_mode_override: str | None = None,
    search_provider: SearchProvider | None = None,
    mail_provider: EmailProvider | None = None,
    fetcher: WebFetcher | None = None,
    gemini: GeminiClient | None = None,
) -> Run:
    """Execute Phases 0-10 end-to-end and always release the DB run lock."""
    run = Run(started_at=utc_now_iso(), status="RUNNING", counts_json={}, errors_json=[])
    db.add(run)
    db.commit()

    token = run_id_var.set(str(run.id))
    resolved_mode = (send_mode_override or settings.send_mode).upper()
    ctx = RunContext(
        db=db,
        settings=settings,
        run=run,
        send_mode=resolved_mode,
        search_provider=search_provider
        or build_search_provider(
            settings.search_provider,
            settings.search_api_key.get_secret_value(),
        ),
        mail_provider=mail_provider or build_email_provider(settings),
        fetcher=fetcher or WebFetcher(),
        gemini=gemini
        or GeminiClient(
            api_key=settings.gemini_api_key.get_secret_value(),
            model=settings.gemini_model,
        ),
    )

    try:
        if not run_preflight(ctx):
            run.finished_at = utc_now_iso()
            run.status = "FAILED"
            run.errors_json = ctx.errors
            run.counts_json = ctx.counts
            db.commit()
            return run

        run_sync_replies(ctx)
        run_search(ctx)
        run_score(ctx)
        app_pairs = run_contacts(ctx)
        run_application_bundles(ctx, app_pairs)
        run_tracker_export(ctx)
        run_report(ctx)
        return run
    except Exception as exc:
        logger.exception("Run %s crashed: %s", run.id, exc)
        ctx.errors.append(f"Unhandled orchestrator error: {exc}")
        run.finished_at = utc_now_iso()
        run.status = "FAILED"
        run.errors_json = ctx.errors
        run.counts_json = ctx.counts
        db.commit()
        return run
    finally:
        release_run_lock(db, run.id)
        run_id_var.reset(token)
