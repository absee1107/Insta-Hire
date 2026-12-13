"""add RBAC profile ownership columns and email suppression list (Tasks 26 & 27)

Revision ID: 0007_task26_27_rbac_suppression
Revises: 0006_task25_universal_freelance
Create Date: 2026-12-13 11:10:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_task26_27_rbac_suppression"
down_revision: str | None = "0006_task25_universal_freelance"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add ownership/RBAC columns to candidate_profile and create suppression_list."""
    with op.batch_alter_table("candidate_profile") as batch_op:
        batch_op.add_column(
            sa.Column("user_id", sa.String(length=120), nullable=False, server_default="default-user")
        )
        batch_op.add_column(
            sa.Column("role", sa.String(length=32), nullable=False, server_default="candidate")
        )
        batch_op.add_column(
            sa.Column(
                "permissions_json",
                sa.JSON(),
                nullable=False,
                server_default='["profile:read", "profile:edit_own"]',
            )
        )
    op.create_index("ix_candidate_profile_user_id", "candidate_profile", ["user_id"], unique=False)

    op.create_table(
        "suppression_list",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("reason", sa.String(length=120), nullable=False),
        sa.Column("source", sa.String(length=120), nullable=False),
        sa.Column("ts", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email", name="uq_suppression_list_email"),
    )
    op.create_index("ix_suppression_list_email", "suppression_list", ["email"], unique=True)


def downgrade() -> None:
    """Revert suppression_list and candidate_profile RBAC columns."""
    op.drop_index("ix_suppression_list_email", table_name="suppression_list")
    op.drop_table("suppression_list")
    op.drop_index("ix_candidate_profile_user_id", table_name="candidate_profile")
    with op.batch_alter_table("candidate_profile") as batch_op:
        batch_op.drop_column("permissions_json")
        batch_op.drop_column("role")
        batch_op.drop_column("user_id")
