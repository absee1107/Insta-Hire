"""APScheduler background cron scheduler for daily JobPilot runs."""

from __future__ import annotations

import logging

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.agent.orchestrator import execute_daily_run
from app.agent.tools.excel import sync_to_excel
from app.agent.tools.mail import check_outlook_sent_items
from app.config import Settings
from app.models import Application, ApplicationStatus, ChangedBy, Email, EmailStatus
from app.repositories import change_context
from app.utils.time_ist import utc_now_iso

logger = logging.getLogger(__name__)


def build_scheduler(
    settings: Settings,
    session_factory: sessionmaker[Session],
) -> BackgroundScheduler:
    """Create a configured BackgroundScheduler for SCHEDULE_CRON in TIMEZONE."""
    scheduler = BackgroundScheduler(timezone=settings.tz)
    parts = settings.schedule_cron.split()
    if len(parts) == 5:
        minute, hour, day, month, day_of_week = parts
        trigger = CronTrigger(
            minute=minute,
            hour=hour,
            day=day,
            month=month,
            day_of_week=day_of_week,
            timezone=settings.tz,
        )
    else:
        trigger = CronTrigger(hour=7, minute=0, timezone=settings.tz)

    def _run_job() -> None:
        logger.info("Scheduled daily JobPilot run starting...")
        with session_factory() as db:
            execute_daily_run(db=db, settings=settings)

    scheduler.add_job(_run_job, trigger=trigger, id="jobpilot_daily_run", replace_existing=True)

    def _poll_outlook_sent() -> None:
        if settings.mail_provider != "outlook":
            return
        sent_items = check_outlook_sent_items()
        if not sent_items:
            return
        subjects = {s["subject"].strip().lower() for s in sent_items if s.get("subject")}
        with session_factory() as db:
            drafts = db.execute(select(Email).where(Email.status == EmailStatus.DRAFT)).scalars().all()
            matched = 0
            now_iso = utc_now_iso()
            with change_context(db, changed_by=ChangedBy.JOBPILOT, reason="5-min Outlook Sent Items sync"):
                for em in drafts:
                    if em.subject.strip().lower() in subjects:
                        em.status = EmailStatus.SENT
                        em.sent_at = now_iso
                        app = db.get(Application, em.application_id)
                        if app and app.status == ApplicationStatus.DRAFTED:
                            app.status = ApplicationStatus.APPLIED
                        matched += 1
                db.commit()
            if matched > 0:
                sync_to_excel(db, settings.data_dir)

    scheduler.add_job(
        _poll_outlook_sent,
        trigger=IntervalTrigger(minutes=5),
        id="jobpilot_outlook_sent_poll",
        replace_existing=True,
    )
    return scheduler
