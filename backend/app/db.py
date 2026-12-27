"""SQLAlchemy 2.x database engine, SQLite pragmas, and session management."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, event, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker
from sqlalchemy.pool import StaticPool

from app.utils.time_ist import utc_now_iso


class Base(DeclarativeBase):
    """Base declarative model for all JobPilot SQLite tables."""


class TimestampMixin:
    """UTC ISO-8601 created_at and updated_at columns required on every table."""

    created_at: Mapped[str] = mapped_column(default=utc_now_iso, nullable=False)
    updated_at: Mapped[str] = mapped_column(
        default=utc_now_iso,
        onupdate=utc_now_iso,
        nullable=False,
    )


def _ensure_sqlite_parent_dir(database_url: str) -> bool:
    """Create SQLite parent directory if file-backed; return True when in-memory."""
    url = make_url(database_url)
    if url.get_backend_name() != "sqlite":
        return False
    db_path = url.database
    if not db_path or db_path == ":memory:":
        return True
    Path(db_path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
    return False


def _attach_sqlite_pragmas(engine: Engine) -> None:
    """Enforce WAL mode, foreign keys, and busy timeout on every SQLite connection."""

    @event.listens_for(engine, "connect")
    def set_sqlite_pragma(dbapi_connection: Any, _connection_record: Any) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA synchronous=NORMAL;")
        cursor.execute("PRAGMA temp_store=MEMORY;")
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.execute("PRAGMA busy_timeout=30000;")
        cursor.close()


def create_db_engine(database_url: str) -> Engine:
    """Create a configured SQLAlchemy engine for SQLite."""
    is_memory = _ensure_sqlite_parent_dir(database_url)
    connect_args: dict[str, Any] = {}
    engine_kwargs: dict[str, Any] = {"future": True}

    if database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
        connect_args["timeout"] = 30.0
        if is_memory:
            engine_kwargs["poolclass"] = StaticPool

    engine = create_engine(database_url, connect_args=connect_args, **engine_kwargs)
    if database_url.startswith("sqlite"):
        _attach_sqlite_pragmas(engine)
    return engine


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Build a sessionmaker bound to the provided engine and enable audit hooks."""
    from app.repositories.audit import register_audit_hooks

    register_audit_hooks()
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db_session(session_factory: sessionmaker[Session]) -> Generator[Session, None, None]:
    """Yield a database session and guarantee cleanup."""
    db = session_factory()
    try:
        yield db
    finally:
        db.close()


def check_db_health(db: Session) -> dict[str, Any]:
    """Verify DB connectivity, SQLite pragmas, and optional last run timestamp."""
    db.execute(text("SELECT 1"))
    journal_mode = db.execute(text("PRAGMA journal_mode;")).scalar_one_or_none()
    foreign_keys = db.execute(text("PRAGMA foreign_keys;")).scalar_one_or_none()

    last_run_at: str | None = None
    bind = db.get_bind()
    if bind is not None and inspect(bind).has_table("runs"):
        last_run_at = db.execute(
            text("SELECT started_at FROM runs ORDER BY id DESC LIMIT 1")
        ).scalar_one_or_none()

    return {
        "db_reachable": True,
        "db_journal_mode": str(journal_mode) if journal_mode is not None else "unknown",
        "db_foreign_keys": bool(foreign_keys),
        "last_run_at": last_run_at,
    }
