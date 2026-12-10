"""turn.text_live for conversation captions (ADR-025).

Revision ID: 008
Revises: 007
Create Date: 2026-12-10
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "008"
down_revision: str | None = "007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("turn", sa.Column("text_live", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("turn", "text_live")