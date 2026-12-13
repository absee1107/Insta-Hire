"""Persist per-application recruiter email source traceability.

Revision ID: 0008_task29_30_automation_email_sources
Revises: 0007_task26_27_rbac_suppression
Create Date: 2026-12-13 12:45:00
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0008_task29_30_automation_email_sources"
down_revision: str | None = "0007_task26_27_rbac_suppression"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("applications") as batch_op:
        batch_op.add_column(sa.Column("email_source", sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column("source_email_url", sa.String(length=1024), nullable=True))
        batch_op.add_column(sa.Column("email_confidence", sa.String(length=32), nullable=True))

    op.execute(
        """
        UPDATE applications
        SET email_source = (
                SELECT source_type FROM contacts WHERE contacts.id = applications.contact_id
            ),
            source_email_url = (
                SELECT source_url FROM contacts WHERE contacts.id = applications.contact_id
            ),
            email_confidence = (
                SELECT confidence FROM contacts WHERE contacts.id = applications.contact_id
            )
        WHERE contact_id IS NOT NULL
        """
    )


def downgrade() -> None:
    with op.batch_alter_table("applications") as batch_op:
        batch_op.drop_column("email_confidence")
        batch_op.drop_column("source_email_url")
        batch_op.drop_column("email_source")
