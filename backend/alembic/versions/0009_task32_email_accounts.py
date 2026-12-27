"""Create email_accounts table for Task 32 (Gmail OAuth + Local Outlook Live Login).

Revision ID: 0009_task32_email_accounts
Revises: 0008_task29_30_automation_email_sources
Create Date: 2026-12-27 12:45:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_task32_email_accounts"
down_revision: str | None = "0008_task29_30_automation_email_sources"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "email_accounts",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("display_name", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("avatar_url", sa.String(length=1024), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="Disconnected"),
        sa.Column("scopes", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("token_encrypted", sa.Text(), nullable=False, server_default=""),
        sa.Column("last_verified", sa.String(length=64), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=False, server_default=""),
        sa.Column("ts", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.String(length=64), nullable=False),
        sa.Column("updated_at", sa.String(length=64), nullable=False),
    )
    op.create_index("ix_email_accounts_provider", "email_accounts", ["provider"])


def downgrade() -> None:
    op.drop_index("ix_email_accounts_provider", table_name="email_accounts")
    op.drop_table("email_accounts")
