"""baseline schema anchor

Revision ID: 0001_baseline
Revises:
Create Date: 2026-12-09 15:50:00
"""

from __future__ import annotations

from collections.abc import Sequence

revision: str = "0001_baseline"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Baseline revision before table creation in Step 3."""


def downgrade() -> None:
    """Revert baseline revision."""
