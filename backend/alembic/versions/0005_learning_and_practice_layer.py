"""add learning and interview practice layer tables (tasks 11-20)

Revision ID: 0005_learning_and_practice_layer
Revises: 0004_five_advancements
Create Date: 2026-12-12 16:00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_learning_and_practice_layer"
down_revision: str | None = "0004_five_advancements"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create Tasks 11-20 tables."""
    op.create_table(
        "story_bank",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("star_json", sa.JSON(), nullable=False),
        sa.Column("embedding_json", sa.JSON(), nullable=False),
        sa.Column("strength_score", sa.Float(), nullable=False),
        sa.Column("tags_json", sa.JSON(), nullable=False),
        sa.Column("source_bullet", sa.Text(), nullable=False),
        sa.Column("is_approved", sa.Boolean(), nullable=False),
        sa.Column("ts", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "story_variants",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("story_id", sa.Integer(), nullable=False),
        sa.Column("variant_label", sa.String(length=64), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("uses", sa.Integer(), nullable=False),
        sa.Column("avg_score", sa.Float(), nullable=False),
        sa.Column("ts", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(["story_id"], ["story_bank.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_story_variants_story_id", "story_variants", ["story_id"])

    op.create_table(
        "interview_sessions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("job_id", sa.Integer(), nullable=True),
        sa.Column("ts", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("state_json", sa.JSON(), nullable=False),
        sa.Column("turns_json", sa.JSON(), nullable=False),
        sa.Column("total_score", sa.Float(), nullable=False),
        sa.Column("delivery_score", sa.Float(), nullable=True),
        sa.Column("audio_path", sa.String(length=1024), nullable=False),
        sa.Column("debrief_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_interview_sessions_job_id", "interview_sessions", ["job_id"])

    op.create_table(
        "delivery_metrics",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=False),
        sa.Column("turn", sa.Integer(), nullable=False),
        sa.Column("wpm", sa.Float(), nullable=False),
        sa.Column("filler_pct", sa.Float(), nullable=False),
        sa.Column("long_pauses", sa.Integer(), nullable=False),
        sa.Column("combined_score", sa.Float(), nullable=False),
        sa.Column("coaching_tips_json", sa.JSON(), nullable=False),
        sa.Column("ts", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(["session_id"], ["interview_sessions.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_delivery_metrics_session_id", "delivery_metrics", ["session_id"])

    op.create_table(
        "study_packs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("skill", sa.String(length=200), nullable=False),
        sa.Column("job_id", sa.Integer(), nullable=True),
        sa.Column("docx_path", sa.String(length=1024), nullable=False),
        sa.Column("content_json", sa.JSON(), nullable=False),
        sa.Column("resources_json", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("ts", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_study_packs_job_id", "study_packs", ["job_id"])
    op.create_index("ix_study_packs_skill", "study_packs", ["skill"])

    op.create_table(
        "flashcards",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("front", sa.Text(), nullable=False),
        sa.Column("back", sa.Text(), nullable=False),
        sa.Column("source", sa.String(length=255), nullable=False),
        sa.Column("job_id", sa.Integer(), nullable=True),
        sa.Column("ease", sa.Float(), nullable=False),
        sa.Column("interval", sa.Integer(), nullable=False),
        sa.Column("next_review", sa.String(length=64), nullable=False),
        sa.Column("reps", sa.Integer(), nullable=False),
        sa.Column("ts", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_flashcards_job_id", "flashcards", ["job_id"])
    op.create_index("ix_flashcards_next_review", "flashcards", ["next_review"])

    op.create_table(
        "company_playbooks",
        sa.Column("company", sa.String(length=255), nullable=False),
        sa.Column("playbook_json", sa.JSON(), nullable=False),
        sa.Column("sources_json", sa.JSON(), nullable=False),
        sa.Column("docx_path", sa.String(length=1024), nullable=False),
        sa.Column("ts", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.PrimaryKeyConstraint("company"),
    )

    op.create_table(
        "topic_scores",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("topic", sa.String(length=120), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("window", sa.String(length=32), nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=True),
        sa.Column("ts", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(["session_id"], ["interview_sessions.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_topic_scores_session_id", "topic_scores", ["session_id"])
    op.create_index("ix_topic_scores_topic", "topic_scores", ["topic"])

    op.create_table(
        "daily_briefings",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("date", sa.String(length=32), nullable=False),
        sa.Column("brief_json", sa.JSON(), nullable=False),
        sa.Column("brief_text", sa.Text(), nullable=False),
        sa.Column("ts", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("date"),
    )
    op.create_index("ix_daily_briefings_date", "daily_briefings", ["date"])

    op.create_table(
        "curriculum_roadmap",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("week_no", sa.Integer(), nullable=False),
        sa.Column("theme", sa.String(length=255), nullable=False),
        sa.Column("study_pack_id", sa.Integer(), nullable=True),
        sa.Column("project", sa.Text(), nullable=False),
        sa.Column("quiz_json", sa.JSON(), nullable=False),
        sa.Column("cert_suggestion", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("ts", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(["study_pack_id"], ["study_packs.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_curriculum_roadmap_week_no", "curriculum_roadmap", ["week_no"])


def downgrade() -> None:
    """Drop Tasks 11-20 tables in reverse dependency order."""
    op.drop_index("ix_curriculum_roadmap_week_no", table_name="curriculum_roadmap")
    op.drop_table("curriculum_roadmap")
    op.drop_index("ix_daily_briefings_date", table_name="daily_briefings")
    op.drop_table("daily_briefings")
    op.drop_index("ix_topic_scores_topic", table_name="topic_scores")
    op.drop_index("ix_topic_scores_session_id", table_name="topic_scores")
    op.drop_table("topic_scores")
    op.drop_table("company_playbooks")
    op.drop_index("ix_flashcards_next_review", table_name="flashcards")
    op.drop_index("ix_flashcards_job_id", table_name="flashcards")
    op.drop_table("flashcards")
    op.drop_index("ix_study_packs_skill", table_name="study_packs")
    op.drop_index("ix_study_packs_job_id", table_name="study_packs")
    op.drop_table("study_packs")
    op.drop_index("ix_delivery_metrics_session_id", table_name="delivery_metrics")
    op.drop_table("delivery_metrics")
    op.drop_index("ix_interview_sessions_job_id", table_name="interview_sessions")
    op.drop_table("interview_sessions")
    op.drop_index("ix_story_variants_story_id", table_name="story_variants")
    op.drop_table("story_variants")
    op.drop_table("story_bank")
