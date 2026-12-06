"""Postgres full-text search on turn.text_display (generated tsvector).

Revision ID: 002
Revises: 001
Create Date: 2026-12-06
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "002"
down_revision: str | None = "001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    op.execute(
        sa.text(
            "ALTER TABLE turn ADD COLUMN text_search tsvector "
            "GENERATED ALWAYS AS (to_tsvector('english', coalesce(text_display, ''))) STORED"
        )
    )
    op.create_index(
        "ix_turn_text_search",
        "turn",
        ["text_search"],
        postgresql_using="gin",
    )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    op.drop_index("ix_turn_text_search", table_name="turn")
    op.drop_column("turn", "text_search")
