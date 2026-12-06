"""P1 schema per doc 09 §2 (no P2 mastery/practice tables).

Revision ID: 001
Revises:
Create Date: 2026-03-19
"""

from __future__ import annotations

import logging
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

logger = logging.getLogger(__name__)

revision: str = "001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _fts5_enabled(connection: sa.Connection) -> bool:
    if connection.dialect.name != "sqlite":
        return False
    rows = connection.execute(sa.text("PRAGMA compile_options")).fetchall()
    return any("ENABLE_FTS5" in row[0] for row in rows)


def upgrade() -> None:
    op.create_table(
        "profile",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("display_name", sa.Text(), nullable=True),
        sa.Column("l1", sa.Text(), nullable=True),
        sa.Column("target_accent", sa.Text(), nullable=True),
        sa.Column("goals_json", sa.Text(), nullable=True),
        sa.Column("interests_json", sa.Text(), nullable=True),
        sa.Column("self_level", sa.Text(), nullable=True),
        sa.Column("level_estimate", sa.Text(), nullable=True),
        sa.Column("available_min_per_day", sa.Integer(), nullable=True),
        sa.Column("settings_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.Text(), nullable=True),
        sa.CheckConstraint("id = 1", name="ck_profile_single_row"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "profile_fact",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("key", sa.Text(), nullable=True),
        sa.Column("value", sa.Text(), nullable=True),
        sa.Column("source_turn_id", sa.Integer(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("pinned", sa.Integer(), server_default="0", nullable=False),
        sa.Column("deleted", sa.Integer(), server_default="0", nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "session",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("mode", sa.Text(), nullable=True),
        sa.Column("scenario", sa.Text(), nullable=True),
        sa.Column("concept_id", sa.Text(), nullable=True),
        sa.Column("started_at", sa.Text(), nullable=True),
        sa.Column("ended_at", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=True),
        sa.Column("plan_json", sa.Text(), nullable=True),
        sa.Column("brief_json", sa.Text(), nullable=True),
        sa.Column("metrics_json", sa.Text(), nullable=True),
        sa.Column("model_info_json", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "mode IN ('conversation', 'practice', 'baseline')",
            name="ck_session_mode",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'ended', 'analyzing', 'analyzed', 'failed')",
            name="ck_session_status",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "concept",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("domain", sa.Text(), nullable=True),
        sa.Column("title", sa.Text(), nullable=True),
        sa.Column("level", sa.Text(), nullable=True),
        sa.Column("prereqs_json", sa.Text(), nullable=True),
        sa.Column("card_version", sa.Text(), nullable=True),
        sa.Column("reviewed_by_owner", sa.Integer(), server_default="0", nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "turn",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=False),
        sa.Column("idx", sa.Integer(), nullable=False),
        sa.Column("speaker", sa.Text(), nullable=True),
        sa.Column("text_display", sa.Text(), nullable=True),
        sa.Column("text_verbatim", sa.Text(), nullable=True),
        sa.Column("words_json", sa.Text(), nullable=True),
        sa.Column("started_ms", sa.Integer(), nullable=True),
        sa.Column("ended_ms", sa.Integer(), nullable=True),
        sa.Column("audio_path", sa.Text(), nullable=True),
        sa.Column("asr_info_json", sa.Text(), nullable=True),
        sa.Column("latency_json", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "speaker IN ('learner', 'coach')",
            name="ck_turn_speaker",
        ),
        sa.ForeignKeyConstraint(["session_id"], ["session.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("session_id", "idx", name="uq_turn_session_idx"),
    )
    op.create_table(
        "observation",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("ts", sa.Text(), nullable=True),
        sa.Column("session_id", sa.Integer(), nullable=True),
        sa.Column("turn_id", sa.Integer(), nullable=True),
        sa.Column("concept_id", sa.Text(), nullable=True),
        sa.Column("kind", sa.Text(), nullable=True),
        sa.Column("context", sa.Text(), nullable=True),
        sa.Column("scaffold", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("weight", sa.Float(), nullable=True),
        sa.Column("span_start", sa.Integer(), nullable=True),
        sa.Column("span_end", sa.Integer(), nullable=True),
        sa.Column("original_text", sa.Text(), nullable=True),
        sa.Column("corrected_text", sa.Text(), nullable=True),
        sa.Column("explanation", sa.Text(), nullable=True),
        sa.Column("detail_json", sa.Text(), nullable=True),
        sa.Column("detector", sa.Text(), nullable=True),
        sa.Column("prompt_version", sa.Text(), nullable=True),
        sa.Column("model_name", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "kind IN ('error', 'correct_use', 'avoidance', 'self_repair', 'gap', 'pron')",
            name="ck_observation_kind",
        ),
        sa.CheckConstraint(
            "context IN ('conversation', 'exercise', 'delayed_probe', 'baseline')",
            name="ck_observation_context",
        ),
        sa.CheckConstraint(
            "scaffold IN ('S0', 'S1', 'S2', 'S3')",
            name="ck_observation_scaffold",
        ),
        sa.CheckConstraint(
            "status IN ('confirmed', 'suspected', 'disputed', 'rejected')",
            name="ck_observation_status",
        ),
        sa.ForeignKeyConstraint(["concept_id"], ["concept.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("obs_concept_ts", "observation", ["concept_id", "ts"], unique=False)
    op.create_table(
        "dispute",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("observation_id", sa.Integer(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("ts", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "reason IN ('not_an_error', 'did_not_say', 'asr_wrong', 'other')",
            name="ck_dispute_reason",
        ),
        sa.ForeignKeyConstraint(["observation_id"], ["observation.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "review",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=False),
        sa.Column("content_json", sa.Text(), nullable=True),
        sa.Column("generated_at", sa.Text(), nullable=True),
        sa.Column("prompt_version", sa.Text(), nullable=True),
        sa.Column("model_name", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["session_id"], ["session.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("session_id"),
    )
    op.create_table(
        "job",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("type", sa.Text(), nullable=True),
        sa.Column("payload_json", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=True),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=True),
        sa.Column("started_at", sa.Text(), nullable=True),
        sa.Column("finished_at", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'done', 'failed', 'cancelled')",
            name="ck_job_status",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "model_asset",
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("role", sa.Text(), nullable=True),
        sa.Column("version", sa.Text(), nullable=True),
        sa.Column("path", sa.Text(), nullable=True),
        sa.Column("sha256", sa.Text(), nullable=True),
        sa.Column("licence", sa.Text(), nullable=True),
        sa.Column("est_rss_mb", sa.Integer(), nullable=True),
        sa.Column("installed_at", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("name"),
    )
    op.create_table(
        "app_setting",
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("value_json", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("key"),
    )

    bind = op.get_bind()
    if _fts5_enabled(bind):
        op.execute(
            "CREATE VIRTUAL TABLE turn_fts USING fts5("
            "text_display, content='turn', content_rowid='id')"
        )
    elif bind.dialect.name == "sqlite":
        logger.warning("SQLite FTS5 not compiled in; skipping turn_fts virtual table")
    else:
        logger.debug(
            "Skipping turn_fts; full-text search on turn is provided by migration 002 (tsvector)."
        )


def downgrade() -> None:
    bind = op.get_bind()
    if _fts5_enabled(bind):
        op.execute("DROP TABLE IF EXISTS turn_fts")

    op.drop_table("app_setting")
    op.drop_table("model_asset")
    op.drop_table("job")
    op.drop_table("review")
    op.drop_table("dispute")
    op.drop_index("obs_concept_ts", table_name="observation")
    op.drop_table("observation")
    op.drop_table("turn")
    op.drop_table("concept")
    op.drop_table("session")
    op.drop_table("profile_fact")
    op.drop_table("profile")
