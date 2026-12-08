"""Session topic_id from catalog (ADR-022).

Revision ID: 007
Revises: 006
Create Date: 2026-12-08
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "007"
down_revision: str | None = "006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("session", sa.Column("topic_id", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("session", "topic_id")