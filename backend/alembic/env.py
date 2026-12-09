"""Alembic migration environment configured for JobPilot SQLite."""

from __future__ import annotations

import os
from logging.config import fileConfig

from alembic import context
from pydantic import ValidationError

from app.config import get_settings
from app.db import Base, create_db_engine
import app.models  # noqa: F401 - register ORM tables with Base.metadata

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _resolve_database_url() -> str:
    """Resolve database URL from env, Settings, or alembic.ini."""
    env_url = os.environ.get("DATABASE_URL")
    if env_url:
        return env_url
    try:
        return get_settings().database_url
    except ValidationError:
        ini_url = config.get_main_option("sqlalchemy.url")
        if not ini_url:
            raise
        return ini_url


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode."""
    url = _resolve_database_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""
    connectable = create_db_engine(_resolve_database_url())

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
