"""CLI entrypoint for running JobPilot once or as a daily scheduled daemon."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.agent.orchestrator import execute_daily_run  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.db import create_db_engine, create_session_factory  # noqa: E402
from app.services.scheduler import build_scheduler  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="JobPilot autonomous agent runner")
    parser.add_argument("--daily", action="store_true", help="Run continuously on SCHEDULE_CRON")
    parser.add_argument("--send-mode", choices=["DRAFT_ONLY", "AUTO_SEND"], default=None)
    args = parser.parse_args()

    settings = get_settings()
    engine = create_db_engine(settings.database_url)
    session_factory = create_session_factory(engine)

    if args.daily:
        scheduler = build_scheduler(settings, session_factory)
        scheduler.start()
        print(f"JobPilot scheduler started ({settings.schedule_cron} {settings.tz})")
        try:
            import time

            while True:
                time.sleep(60)
        except (KeyboardInterrupt, SystemExit):
            scheduler.shutdown()
        return 0

    with session_factory() as db:
        run = execute_daily_run(db=db, settings=settings, send_mode_override=args.send_mode)
        print(run.report_md or f"Run {run.id} finished with status={run.status}")
        return 0 if run.status != "FAILED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
