"""add search_log table and application tailoring_diff/interview_prep json

Revision ID: 0003_search_log_diff_interview_prep
Revises: 0002_initial_schema
Create Date: 2026-12-12 15:00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_search_log_diff_interview_prep"
down_revision: str | None = "0002_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create search_log table and add tailoring_diff_json + interview_prep_json to applications."""
    with op.batch_alter_table("applications") as batch_op:
        batch_op.add_column(
            sa.Column("tailoring_diff_json", sa.JSON(), nullable=False, server_default="{}")
        )
        batch_op.add_column(
            sa.Column("interview_prep_json", sa.JSON(), nullable=False, server_default="{}")
        )

    op.create_table(
        "search_log",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(length=120), nullable=False),
        sa.Column("keyword", sa.String(length=500), nullable=False),
        sa.Column("results_count", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=False),
        sa.Column("url", sa.String(length=1024), nullable=False),
        sa.Column("searched_at", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(["run_id"], ["runs.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_search_log_run_id", "search_log", ["run_id"])
    op.create_index("ix_search_log_source", "search_log", ["source"])


def downgrade() -> None:
    """Drop search_log table and new application JSON columns."""
    op.drop_index("ix_search_log_source", table_name="search_log")
    op.drop_index("ix_search_log_run_id", table_name="search_log")
    op.drop_table("search_log")

    with op.batch_alter_table("applications") as batch_op:
        batch_op.drop_column("interview_prep_json")
        batch_op.drop_column("tailoring_diff_json")
