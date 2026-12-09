"""CLI script to regenerate Tracker.xlsx from the SQLite database."""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.agent.tools.excel import export_tracker_xlsx  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.db import create_db_engine, create_session_factory  # noqa: E402


def main() -> int:
    settings = get_settings()
    engine = create_db_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    with session_factory() as db:
        out_path = export_tracker_xlsx(db, settings.data_dir)
    print(f"Exported {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
