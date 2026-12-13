"""One-shot JobPilot runner for Cloud Run Jobs."""

from __future__ import annotations

import argparse
from pathlib import Path

from alembic import command
from alembic.config import Config
from app.agent.orchestrator import execute_daily_run
from app.config import get_settings
from app.db import create_db_engine, create_session_factory


def main() -> int:
    parser = argparse.ArgumentParser(description="Run one JobPilot search and application cycle.")
    parser.add_argument("--send-mode", choices=["DRAFT_ONLY", "AUTO_SEND"], default=None)
    args = parser.parse_args()

    settings = get_settings()
    backend_root = Path(__file__).resolve().parents[1]
    migration_config = Config(str(backend_root / "alembic.ini"))
    migration_config.set_main_option("script_location", str(backend_root / "alembic"))
    migration_config.set_main_option("sqlalchemy.url", settings.database_url)
    command.upgrade(migration_config, "head")

    engine = create_db_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    with session_factory() as db:
        run = execute_daily_run(db=db, settings=settings, send_mode_override=args.send_mode)
        print(run.report_md or f"Run {run.id} finished with status={run.status}")
        return 0 if run.status != "FAILED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
