"""Add session.mode guided_talk (ADR-035).

Revision ID: 012
Revises: 011
Create Date: 2026-12-19
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "012"
down_revision: str | None = "011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("ck_session_mode", "session", type_="check")
    op.create_check_constraint(
        "ck_session_mode",
        "session",
        "mode IN ('conversation', 'practice', 'baseline', 'timed_talk', 'guided_talk')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_session_mode", "session", type_="check")
    op.create_check_constraint(
        "ck_session_mode",
        "session",
        "mode IN ('conversation', 'practice', 'baseline', 'timed_talk')",
    )