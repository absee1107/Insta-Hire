"""add freelance_bids table for Task 25

Revision ID: 0006_task25_universal_freelance
Revises: 0005_learning_and_practice_layer
Create Date: 2026-12-12 19:30:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_task25_universal_freelance"
down_revision: str | None = "0005_learning_and_practice_layer"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create freelance_bids table for Task 25."""
    op.create_table(
        "freelance_bids",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("job_id", sa.Integer(), nullable=True),
        sa.Column("platform", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("client_name", sa.String(length=255), nullable=False),
        sa.Column("url", sa.String(length=1024), nullable=False),
        sa.Column("budget_text", sa.String(length=120), nullable=False),
        sa.Column("skills_json", sa.JSON(), nullable=False),
        sa.Column("scope_summary", sa.Text(), nullable=False),
        sa.Column("proposal_text", sa.Text(), nullable=False),
        sa.Column("proposed_rate", sa.String(length=120), nullable=False),
        sa.Column("estimated_timeline", sa.String(length=120), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("ts", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_freelance_bids_job_id", "freelance_bids", ["job_id"], unique=False)
    op.create_index("ix_freelance_bids_platform", "freelance_bids", ["platform"], unique=False)
    op.create_index("ix_freelance_bids_status", "freelance_bids", ["status"], unique=False)


def downgrade() -> None:
    """Drop freelance_bids table."""
    op.drop_index("ix_freelance_bids_status", table_name="freelance_bids")
    op.drop_index("ix_freelance_bids_platform", table_name="freelance_bids")
    op.drop_index("ix_freelance_bids_job_id", table_name="freelance_bids")
    op.drop_table("freelance_bids")
