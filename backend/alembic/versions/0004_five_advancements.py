"""add tables and columns for advancements A1-A5

Revision ID: 0004_five_advancements
Revises: 0003_search_log_diff_interview_prep
Create Date: 2026-12-12 15:30:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_five_advancements"
down_revision: str | None = "0003_search_log_diff_interview_prep"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add A1-A5 columns on jobs/applications and create intelligence/critic/feedback tables."""
    with op.batch_alter_table("jobs") as batch_op:
        batch_op.add_column(sa.Column("ats_score", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("resume_variant", sa.String(length=8), nullable=True))
        batch_op.add_column(sa.Column("offer_amount", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("benchmark_p50", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("outcome", sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column("outcome_date", sa.String(length=64), nullable=True))
        batch_op.add_column(
            sa.Column("outcome_detail", sa.JSON(), nullable=False, server_default="{}")
        )
    op.create_index("ix_jobs_outcome", "jobs", ["outcome"])

    with op.batch_alter_table("applications") as batch_op:
        batch_op.add_column(
            sa.Column("needs_manual_review", sa.Boolean(), nullable=False, server_default="0")
        )
        batch_op.add_column(
            sa.Column("negotiation_flag", sa.String(length=32), nullable=False, server_default="")
        )
        batch_op.add_column(
            sa.Column("negotiation_prep_json", sa.JSON(), nullable=False, server_default="{}")
        )

    op.create_table(
        "company_briefs",
        sa.Column("job_id", sa.Integer(), nullable=False),
        sa.Column("company_name", sa.String(length=255), nullable=False),
        sa.Column("brief_json", sa.JSON(), nullable=False),
        sa.Column("fetched_at", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("job_id"),
    )

    op.create_table(
        "ats_reports",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("job_id", sa.Integer(), nullable=False),
        sa.Column("variant", sa.String(length=8), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("keyword_score", sa.Float(), nullable=False),
        sa.Column("format_score", sa.Float(), nullable=False),
        sa.Column("section_score", sa.Float(), nullable=False),
        sa.Column("quantification_score", sa.Float(), nullable=False),
        sa.Column("gaps_json", sa.JSON(), nullable=False),
        sa.Column("details_json", sa.JSON(), nullable=False),
        sa.Column("evaluated_at", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ats_reports_job_id", "ats_reports", ["job_id"])

    op.create_table(
        "salary_benchmarks",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("job_id", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(length=255), nullable=False),
        sa.Column("city", sa.String(length=120), nullable=False),
        sa.Column("p25", sa.Float(), nullable=True),
        sa.Column("p50", sa.Float(), nullable=True),
        sa.Column("p75", sa.Float(), nullable=True),
        sa.Column("p90", sa.Float(), nullable=True),
        sa.Column("currency", sa.String(length=32), nullable=False),
        sa.Column("source", sa.String(length=255), nullable=False),
        sa.Column("source_url", sa.String(length=1024), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("fetched_at", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_salary_benchmarks_job_id", "salary_benchmarks", ["job_id"])

    op.create_table(
        "critiques",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("job_id", sa.Integer(), nullable=False),
        sa.Column("artifact", sa.String(length=64), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("rubric_version", sa.String(length=32), nullable=False),
        sa.Column("failures_json", sa.JSON(), nullable=False),
        sa.Column("loop_count", sa.Integer(), nullable=False),
        sa.Column("passed", sa.Boolean(), nullable=False),
        sa.Column("evaluated_at", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_critiques_artifact", "critiques", ["artifact"])
    op.create_index("ix_critiques_job_id", "critiques", ["job_id"])

    op.create_table(
        "weekly_insights",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("week", sa.String(length=32), nullable=False),
        sa.Column("report_json", sa.JSON(), nullable=False),
        sa.Column("approved", sa.Boolean(), nullable=False),
        sa.Column("approved_at", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_weekly_insights_week", "weekly_insights", ["week"])


def downgrade() -> None:
    """Revert A1-A5 schema additions."""
    op.drop_index("ix_weekly_insights_week", table_name="weekly_insights")
    op.drop_table("weekly_insights")
    op.drop_index("ix_critiques_job_id", table_name="critiques")
    op.drop_index("ix_critiques_artifact", table_name="critiques")
    op.drop_table("critiques")
    op.drop_index("ix_salary_benchmarks_job_id", table_name="salary_benchmarks")
    op.drop_table("salary_benchmarks")
    op.drop_index("ix_ats_reports_job_id", table_name="ats_reports")
    op.drop_table("ats_reports")
    op.drop_table("company_briefs")

    with op.batch_alter_table("applications") as batch_op:
        batch_op.drop_column("negotiation_prep_json")
        batch_op.drop_column("negotiation_flag")
        batch_op.drop_column("needs_manual_review")

    op.drop_index("ix_jobs_outcome", table_name="jobs")
    with op.batch_alter_table("jobs") as batch_op:
        batch_op.drop_column("outcome_detail")
        batch_op.drop_column("outcome_date")
        batch_op.drop_column("outcome")
        batch_op.drop_column("benchmark_p50")
        batch_op.drop_column("offer_amount")
        batch_op.drop_column("resume_variant")
        batch_op.drop_column("ats_score")
