"""APScheduler background cron scheduler for daily JobPilot runs."""

from __future__ import annotations

import logging

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy.orm import Session, sessionmaker

from app.agent.orchestrator import execute_daily_run
from app.config import Settings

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
    return scheduler
