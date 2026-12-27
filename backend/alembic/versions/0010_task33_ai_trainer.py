"""Create Task 33 AI Trainer tables (training_content, uploaded_practice, reviews).

Revision ID: 0010_task33_ai_trainer
Revises: 0009_task32_email_accounts
Create Date: 2026-12-27 20:36:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010_task33_ai_trainer"
down_revision: str | None = "0009_task32_email_accounts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "training_content",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("topic", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("skill_level", sa.String(length=64), nullable=False, server_default="intermediate"),
        sa.Column("job_id", sa.Integer(), sa.ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("syllabus_path", sa.String(length=1024), nullable=False, server_default=""),
        sa.Column("practice_path", sa.String(length=1024), nullable=False, server_default=""),
        sa.Column("resources_json", sa.JSON(), nullable=False),
        sa.Column("content_json", sa.JSON(), nullable=False),
        sa.Column("ts", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.String(length=64), nullable=False),
        sa.Column("updated_at", sa.String(length=64), nullable=False),
    )
    op.create_index("ix_training_content_topic", "training_content", ["topic"])

    op.create_table(
        "uploaded_practice",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("file_type", sa.String(length=32), nullable=False),
        sa.Column("content_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("topic", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("job_id", sa.Integer(), sa.ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("uploaded_at", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.String(length=64), nullable=False),
        sa.Column("updated_at", sa.String(length=64), nullable=False),
    )

    op.create_table(
        "reviews",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("upload_id", sa.Integer(), sa.ForeignKey("uploaded_practice.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_id", sa.Integer(), sa.ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("review_type", sa.String(length=64), nullable=False, server_default="code_review"),
        sa.Column("score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="REVIEWED"),
        sa.Column("findings_json", sa.JSON(), nullable=False),
        sa.Column("docx_path", sa.String(length=1024), nullable=False, server_default=""),
        sa.Column("ts", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.String(length=64), nullable=False),
        sa.Column("updated_at", sa.String(length=64), nullable=False),
    )
    op.create_index("ix_reviews_upload_id", "reviews", ["upload_id"])


def downgrade() -> None:
    op.drop_index("ix_reviews_upload_id", table_name="reviews")
    op.drop_table("reviews")
    op.drop_table("uploaded_practice")
    op.drop_index("ix_training_content_topic", table_name="training_content")
    op.drop_table("training_content")
