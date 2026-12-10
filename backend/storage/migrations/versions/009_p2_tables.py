"""P2 mastery, practice, and recommendation tables (doc 09).

Revision ID: 009
Revises: 008
Create Date: 2026-12-10
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "009"
down_revision: str | None = "008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("concept", sa.Column("card_path", sa.Text(), nullable=True))

    op.create_table(
        "mastery_state",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("concept_id", sa.Text(), nullable=False),
        sa.Column("state", sa.Text(), nullable=True),
        sa.Column("regressed", sa.Integer(), server_default="0", nullable=False),
        sa.Column("alpha", sa.Float(), nullable=True),
        sa.Column("beta", sa.Float(), nullable=True),
        sa.Column("n_eff", sa.Float(), nullable=True),
        sa.Column("p_mean", sa.Float(), nullable=True),
        sa.Column("p_low", sa.Float(), nullable=True),
        sa.Column("independent_opps", sa.Integer(), nullable=True),
        sa.Column("spontaneous_opps", sa.Integer(), nullable=True),
        sa.Column("distinct_days", sa.Integer(), nullable=True),
        sa.Column("distinct_sessions", sa.Integer(), nullable=True),
        sa.Column("first_success_at", sa.Text(), nullable=True),
        sa.Column("last_success_at", sa.Text(), nullable=True),
        sa.Column("last_evidence_at", sa.Text(), nullable=True),
        sa.Column("delayed_probe_passed", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_taught_at", sa.Text(), nullable=True),
        sa.Column("next_probe_due", sa.Text(), nullable=True),
        sa.Column("probe_interval_days", sa.Integer(), nullable=True),
        sa.Column("criteria_json", sa.Text(), nullable=True),
        sa.Column("config_version", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "state IN ('unassessed','needs_practice','improving','mastered')",
            name="ck_mastery_state_state",
        ),
        sa.ForeignKeyConstraint(["concept_id"], ["concept.id"]),
        sa.PrimaryKeyConstraint("user_id", "concept_id"),
    )
    op.create_index("ix_mastery_state_user_concept", "mastery_state", ["user_id", "concept_id"])

    op.create_table(
        "mastery_history",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("concept_id", sa.Text(), nullable=True),
        sa.Column("ts", sa.Text(), nullable=True),
        sa.Column("from_state", sa.Text(), nullable=True),
        sa.Column("to_state", sa.Text(), nullable=True),
        sa.Column("reason_json", sa.Text(), nullable=True),
        sa.Column("config_version", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_mastery_history_user_concept", "mastery_history", ["user_id", "concept_id"])

    op.create_table(
        "exercise_item",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("concept_id", sa.Text(), nullable=True),
        sa.Column("type", sa.Text(), nullable=True),
        sa.Column("scaffold", sa.Text(), nullable=True),
        sa.Column("difficulty", sa.Integer(), nullable=True),
        sa.Column("prompt_json", sa.Text(), nullable=True),
        sa.Column("answer_key_json", sa.Text(), nullable=True),
        sa.Column("source", sa.Text(), nullable=True),
        sa.Column("validated", sa.Integer(), server_default="0", nullable=False),
        sa.Column("guard_json", sa.Text(), nullable=True),
        sa.Column("card_version", sa.Text(), nullable=True),
        sa.Column("content_key", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=True),
        sa.Column("source_observation_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            "type IN ('choose','fill','transform','error_spot','speak_guided','speak_free')",
            name="ck_exercise_item_type",
        ),
        sa.CheckConstraint(
            "scaffold IN ('S1','S2','S3')",
            name="ck_exercise_item_scaffold",
        ),
        sa.CheckConstraint(
            "source IN ('curated','generated','personal_error')",
            name="ck_exercise_item_source",
        ),
        sa.UniqueConstraint("content_key", name="uq_exercise_item_content_key"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "practice_run",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=True),
        sa.Column("concept_id", sa.Text(), nullable=True),
        sa.Column("card_version", sa.Text(), nullable=True),
        sa.Column("card_reviewed", sa.Integer(), nullable=True),
        sa.Column("source_observation_id", sa.Integer(), nullable=True),
        sa.Column("recommendation_id", sa.Integer(), nullable=True),
        sa.Column("stage", sa.Text(), nullable=True),
        sa.Column("scaffold_level", sa.Text(), nullable=True),
        sa.Column("item_queue_json", sa.Text(), nullable=True),
        sa.Column("started_at", sa.Text(), nullable=True),
        sa.Column("ended_at", sa.Text(), nullable=True),
        sa.Column("verdict", sa.Text(), nullable=True),
        sa.Column("verdict_json", sa.Text(), nullable=True),
        sa.Column("stage_log_json", sa.Text(), nullable=True),
        sa.CheckConstraint(
            (
                "stage IN ('diagnose','teach','noticing','controlled',"
                "'guided','transfer','verdict','abandoned')"
            ),
            name="ck_practice_run_stage",
        ),
        sa.CheckConstraint(
            "verdict IN ('improving','needs_more') OR verdict IS NULL",
            name="ck_practice_run_verdict",
        ),
        sa.ForeignKeyConstraint(["session_id"], ["session.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_practice_run_user_concept", "practice_run", ["user_id", "concept_id"])

    op.create_table(
        "attempt",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("practice_run_id", sa.Integer(), nullable=True),
        sa.Column("item_id", sa.Integer(), nullable=True),
        sa.Column("ts", sa.Text(), nullable=True),
        sa.Column("try_no", sa.Integer(), nullable=True),
        sa.Column("response_text", sa.Text(), nullable=True),
        sa.Column("asr_json", sa.Text(), nullable=True),
        sa.Column("outcome", sa.Text(), nullable=True),
        sa.Column("ladder_rung", sa.Integer(), nullable=True),
        sa.Column("credit", sa.Float(), nullable=True),
        sa.Column("final", sa.Integer(), server_default="0", nullable=False),
        sa.Column("observation_id", sa.Integer(), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("evaluator_json", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "outcome IN ('correct','incorrect','not_attempted')",
            name="ck_attempt_outcome",
        ),
        sa.ForeignKeyConstraint(["practice_run_id"], ["practice_run.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "recommendation",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("plan_date", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=True),
        sa.Column("concept_id", sa.Text(), nullable=True),
        sa.Column("activity", sa.Text(), nullable=True),
        sa.Column("reason_json", sa.Text(), nullable=True),
        sa.Column("score", sa.Float(), nullable=True),
        sa.Column("rank", sa.Integer(), nullable=True),
        sa.Column("status", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "activity IN ('practice','conversation')",
            name="ck_recommendation_activity",
        ),
        sa.CheckConstraint(
            "status IN ('open','accepted','skipped','done','expired')",
            name="ck_recommendation_status",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_recommendation_user_concept", "recommendation", ["user_id", "concept_id"])


def downgrade() -> None:
    op.drop_index("ix_recommendation_user_concept", table_name="recommendation")
    op.drop_table("recommendation")
    op.drop_table("attempt")
    op.drop_index("ix_practice_run_user_concept", table_name="practice_run")
    op.drop_table("practice_run")
    op.drop_table("exercise_item")
    op.drop_index("ix_mastery_history_user_concept", table_name="mastery_history")
    op.drop_table("mastery_history")
    op.drop_index("ix_mastery_state_user_concept", table_name="mastery_state")
    op.drop_table("mastery_state")
    op.drop_column("concept", "card_path")