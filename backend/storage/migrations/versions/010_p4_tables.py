"""P4 lexicon, scenario, timed talk, weekly summary tables (doc 09 migration 010).

Revision ID: 010
Revises: 009
Create Date: 2026-12-11
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "010"
down_revision: str | None = "009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "lexicon_item",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("lemma", sa.Text(), nullable=False),
        sa.Column(
            "status",
            sa.Text(),
            nullable=True,
        ),
        sa.Column("source", sa.Text(), nullable=True),
        sa.Column("source_turn_id", sa.Integer(), nullable=True),
        sa.Column("source_session_id", sa.Integer(), nullable=True),
        sa.Column("zipf", sa.Float(), nullable=True),
        sa.Column("cefr_band", sa.Text(), nullable=True),
        sa.Column("skip_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("fsrs_due", sa.Text(), nullable=True),
        sa.Column("fsrs_stability", sa.Float(), nullable=True),
        sa.Column("fsrs_difficulty", sa.Float(), nullable=True),
        sa.Column("fsrs_state", sa.Integer(), nullable=True),
        sa.Column("fsrs_reps", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_review", sa.Text(), nullable=True),
        sa.Column("established_at", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "status IN ('proposed','learning','used_unprompted','established','skipped')",
            name="ck_lexicon_item_status",
        ),
        sa.CheckConstraint(
            "source IN ('gap','above_level')",
            name="ck_lexicon_item_source",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "lemma", name="uq_lexicon_item_user_lemma"),
    )
    op.create_index("ix_lexicon_item_user_id", "lexicon_item", ["user_id"])

    op.create_table(
        "lexicon_event",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("lexicon_item_id", sa.Integer(), nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=True),
        sa.Column("turn_id", sa.Integer(), nullable=True),
        sa.Column("kind", sa.Text(), nullable=True),
        sa.Column("ts", sa.Text(), nullable=False),
        sa.Column("detail_json", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "kind IN ('proposed','kept','skipped','review','qualifying_use')",
            name="ck_lexicon_event_kind",
        ),
        sa.ForeignKeyConstraint(
            ["lexicon_item_id"],
            ["lexicon_item.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_lexicon_event_user_id", "lexicon_event", ["user_id"])

    op.create_table(
        "scenario_result",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=False),
        sa.Column("scenario_id", sa.Text(), nullable=False),
        sa.Column("goal_id", sa.Text(), nullable=False),
        sa.Column("met", sa.Integer(), nullable=False),
        sa.Column("quote", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("session_id", "goal_id", name="uq_scenario_result_session_goal"),
    )
    op.create_index("ix_scenario_result_user_id", "scenario_result", ["user_id"])

    op.create_table(
        "timed_talk",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=False),
        sa.Column("prompt_id", sa.Text(), nullable=False),
        sa.Column("target_s", sa.Integer(), nullable=False),
        sa.Column("word_count", sa.Integer(), nullable=True),
        sa.Column("fillers_per_100", sa.Float(), nullable=True),
        sa.Column("markers_json", sa.Text(), nullable=True),
        sa.Column("retell_of_session_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "target_s IN (60, 90, 120)",
            name="ck_timed_talk_target_s",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("session_id", name="uq_timed_talk_session_id"),
    )
    op.create_index("ix_timed_talk_user_id", "timed_talk", ["user_id"])

    op.create_table(
        "weekly_summary",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("week_start", sa.Text(), nullable=False),
        sa.Column("facts_json", sa.Text(), nullable=False),
        sa.Column("prose", sa.Text(), nullable=True),
        sa.Column("prose_source", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "prose_source IN ('llm','template')",
            name="ck_weekly_summary_prose_source",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "week_start", name="uq_weekly_summary_user_week"),
    )
    op.create_index("ix_weekly_summary_user_id", "weekly_summary", ["user_id"])

    op.add_column("session", sa.Column("scenario_id", sa.Text(), nullable=True))

    op.drop_constraint("ck_session_mode", "session", type_="check")
    op.create_check_constraint(
        "ck_session_mode",
        "session",
        "mode IN ('conversation', 'practice', 'baseline', 'timed_talk')",
    )

    op.drop_constraint("ck_recommendation_activity", "recommendation", type_="check")
    op.create_check_constraint(
        "ck_recommendation_activity",
        "recommendation",
        "activity IN ('practice','conversation','lexicon')",
    )

    op.add_column("recommendation", sa.Column("lexicon_item_id", sa.Integer(), nullable=True))
    op.add_column("practice_run", sa.Column("lexicon_item_id", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("practice_run", "lexicon_item_id")
    op.drop_column("recommendation", "lexicon_item_id")

    op.drop_constraint("ck_recommendation_activity", "recommendation", type_="check")
    op.create_check_constraint(
        "ck_recommendation_activity",
        "recommendation",
        "activity IN ('practice','conversation')",
    )

    op.drop_constraint("ck_session_mode", "session", type_="check")
    op.create_check_constraint(
        "ck_session_mode",
        "session",
        "mode IN ('conversation', 'practice', 'baseline')",
    )

    op.drop_column("session", "scenario_id")

    op.drop_index("ix_weekly_summary_user_id", table_name="weekly_summary")
    op.drop_table("weekly_summary")
    op.drop_index("ix_timed_talk_user_id", table_name="timed_talk")
    op.drop_table("timed_talk")
    op.drop_index("ix_scenario_result_user_id", table_name="scenario_result")
    op.drop_table("scenario_result")
    op.drop_index("ix_lexicon_event_user_id", table_name="lexicon_event")
    op.drop_table("lexicon_event")
    op.drop_index("ix_lexicon_item_user_id", table_name="lexicon_item")
    op.drop_table("lexicon_item")