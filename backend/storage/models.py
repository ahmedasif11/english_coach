from __future__ import annotations

from sqlalchemy import (
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "user"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[str] = mapped_column(Text, nullable=False)
    display_email: Mapped[str | None] = mapped_column(Text)
    auth_subject: Mapped[str | None] = mapped_column(Text, unique=True)
    deleted_at: Mapped[str | None] = mapped_column(Text)


class Profile(Base):
    __tablename__ = "profile"
    __table_args__ = (UniqueConstraint("user_id", name="uq_profile_user_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("user.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    display_name: Mapped[str | None] = mapped_column(Text)
    l1: Mapped[str | None] = mapped_column(Text)
    target_accent: Mapped[str | None] = mapped_column(Text)
    goals_json: Mapped[str | None] = mapped_column(Text)
    interests_json: Mapped[str | None] = mapped_column(Text)
    self_level: Mapped[str | None] = mapped_column(Text)
    level_estimate: Mapped[str | None] = mapped_column(Text)
    available_min_per_day: Mapped[int | None] = mapped_column(Integer)
    settings_json: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[str | None] = mapped_column(Text)


class ProfileFact(Base):
    __tablename__ = "profile_fact"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("user.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    key: Mapped[str | None] = mapped_column(Text)
    value: Mapped[str | None] = mapped_column(Text)
    source_turn_id: Mapped[int | None] = mapped_column(Integer)
    confidence: Mapped[float | None] = mapped_column(Float)
    pinned: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    deleted: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    updated_at: Mapped[str | None] = mapped_column(Text)


class Session(Base):
    __tablename__ = "session"
    __table_args__ = (
        CheckConstraint(
            "mode IN ('conversation', 'practice', 'baseline')",
            name="ck_session_mode",
        ),
        CheckConstraint(
            "status IN ('active', 'ended', 'analyzing', 'analyzed', 'failed')",
            name="ck_session_status",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("user.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    mode: Mapped[str | None] = mapped_column(Text)
    scenario: Mapped[str | None] = mapped_column(Text)
    topic_id: Mapped[str | None] = mapped_column(Text)
    concept_id: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[str | None] = mapped_column(Text)
    ended_at: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str | None] = mapped_column(Text)
    plan_json: Mapped[str | None] = mapped_column(Text)
    brief_json: Mapped[str | None] = mapped_column(Text)
    metrics_json: Mapped[str | None] = mapped_column(Text)
    model_info_json: Mapped[str | None] = mapped_column(Text)


class Turn(Base):
    __tablename__ = "turn"
    __table_args__ = (
        UniqueConstraint("session_id", "idx", name="uq_turn_session_idx"),
        CheckConstraint(
            "speaker IN ('learner', 'coach')",
            name="ck_turn_speaker",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("session.id", ondelete="CASCADE"),
        nullable=False,
    )
    idx: Mapped[int] = mapped_column(Integer, nullable=False)
    speaker: Mapped[str | None] = mapped_column(Text)
    text_display: Mapped[str | None] = mapped_column(Text)
    text_live: Mapped[str | None] = mapped_column(Text)
    text_verbatim: Mapped[str | None] = mapped_column(Text)
    words_json: Mapped[str | None] = mapped_column(Text)
    started_ms: Mapped[int | None] = mapped_column(Integer)
    ended_ms: Mapped[int | None] = mapped_column(Integer)
    audio_path: Mapped[str | None] = mapped_column(Text)
    asr_info_json: Mapped[str | None] = mapped_column(Text)
    latency_json: Mapped[str | None] = mapped_column(Text)


class Concept(Base):
    __tablename__ = "concept"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    domain: Mapped[str | None] = mapped_column(Text)
    title: Mapped[str | None] = mapped_column(Text)
    level: Mapped[str | None] = mapped_column(Text)
    prereqs_json: Mapped[str | None] = mapped_column(Text)
    card_version: Mapped[str | None] = mapped_column(Text)
    reviewed_by_owner: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class Observation(Base):
    __tablename__ = "observation"
    __table_args__ = (
        Index("obs_concept_ts", "concept_id", "ts"),
        CheckConstraint(
            "kind IN ('error', 'correct_use', 'avoidance', 'self_repair', 'gap', 'pron')",
            name="ck_observation_kind",
        ),
        CheckConstraint(
            "context IN ('conversation', 'exercise', 'delayed_probe', 'baseline')",
            name="ck_observation_context",
        ),
        CheckConstraint(
            "scaffold IN ('S0', 'S1', 'S2', 'S3')",
            name="ck_observation_scaffold",
        ),
        CheckConstraint(
            "status IN ('confirmed', 'suspected', 'disputed', 'rejected')",
            name="ck_observation_status",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("user.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    ts: Mapped[str | None] = mapped_column(Text)
    session_id: Mapped[int | None] = mapped_column(Integer)
    turn_id: Mapped[int | None] = mapped_column(Integer)
    concept_id: Mapped[str | None] = mapped_column(
        String,
        ForeignKey("concept.id"),
    )
    kind: Mapped[str | None] = mapped_column(Text)
    context: Mapped[str | None] = mapped_column(Text)
    scaffold: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str | None] = mapped_column(Text)
    confidence: Mapped[float | None] = mapped_column(Float)
    weight: Mapped[float | None] = mapped_column(Float)
    span_start: Mapped[int | None] = mapped_column(Integer)
    span_end: Mapped[int | None] = mapped_column(Integer)
    original_text: Mapped[str | None] = mapped_column(Text)
    corrected_text: Mapped[str | None] = mapped_column(Text)
    explanation: Mapped[str | None] = mapped_column(Text)
    detail_json: Mapped[str | None] = mapped_column(Text)
    detector: Mapped[str | None] = mapped_column(Text)
    prompt_version: Mapped[str | None] = mapped_column(Text)
    model_name: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str | None] = mapped_column(Text)


class Dispute(Base):
    __tablename__ = "dispute"
    __table_args__ = (
        CheckConstraint(
            "reason IN ('not_an_error', 'did_not_say', 'asr_wrong', 'other')",
            name="ck_dispute_reason",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("user.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    observation_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("observation.id", ondelete="CASCADE"),
        nullable=False,
    )
    reason: Mapped[str | None] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text)
    ts: Mapped[str | None] = mapped_column(Text)


class Review(Base):
    __tablename__ = "review"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("user.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    session_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("session.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    content_json: Mapped[str | None] = mapped_column(Text)
    generated_at: Mapped[str | None] = mapped_column(Text)
    prompt_version: Mapped[str | None] = mapped_column(Text)
    model_name: Mapped[str | None] = mapped_column(Text)


class Job(Base):
    __tablename__ = "job"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'running', 'done', 'failed', 'cancelled')",
            name="ck_job_status",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("user.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    type: Mapped[str | None] = mapped_column(Text)
    payload_json: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str | None] = mapped_column(Text)
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[str | None] = mapped_column(Text)
    finished_at: Mapped[str | None] = mapped_column(Text)


class ModelAsset(Base):
    __tablename__ = "model_asset"

    name: Mapped[str] = mapped_column(String, primary_key=True)
    role: Mapped[str | None] = mapped_column(Text)
    version: Mapped[str | None] = mapped_column(Text)
    path: Mapped[str | None] = mapped_column(Text)
    sha256: Mapped[str | None] = mapped_column(Text)
    licence: Mapped[str | None] = mapped_column(Text)
    est_rss_mb: Mapped[int | None] = mapped_column(Integer)
    installed_at: Mapped[str | None] = mapped_column(Text)


class AppSetting(Base):
    __tablename__ = "app_setting"

    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("user.id", ondelete="CASCADE"),
        primary_key=True,
    )
    key: Mapped[str] = mapped_column(String, primary_key=True)
    value_json: Mapped[str | None] = mapped_column(Text)


class RefreshToken(Base):
    __tablename__ = "refresh_token"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("user.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    token_hash: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    expires_at: Mapped[str] = mapped_column(Text, nullable=False)
    revoked_at: Mapped[str | None] = mapped_column(Text)
    replaced_by: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("refresh_token.id"),
        nullable=True,
    )


class IdempotencyRecord(Base):
    __tablename__ = "idempotency_record"

    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("user.id", ondelete="CASCADE"),
        primary_key=True,
    )
    idem_key: Mapped[str] = mapped_column(Text, primary_key=True)
    method: Mapped[str] = mapped_column(Text, primary_key=True)
    path: Mapped[str] = mapped_column(Text, primary_key=True)
    body_hash: Mapped[str] = mapped_column(Text, nullable=False)
    status_code: Mapped[int] = mapped_column(Integer, nullable=False)
    body_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[str] = mapped_column(Text, nullable=False)


class LiveSlot(Base):
    __tablename__ = "live_slot"

    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("user.id", ondelete="CASCADE"),
        primary_key=True,
    )
    session_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("session.id", ondelete="CASCADE"),
        nullable=False,
    )
    acquired_at: Mapped[str] = mapped_column(Text, nullable=False)


class Usage(Base):
    __tablename__ = "usage"
    __table_args__ = (Index("ix_usage_user_ts", "user_id", "ts"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("user.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    ts: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(Text, nullable=False)
    provider: Mapped[str] = mapped_column(Text, nullable=False)
    units: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_kind: Mapped[str] = mapped_column(Text, nullable=False)


# turn_fts (SQLite FTS5) and turn.text_search (Postgres tsvector) are migration-only, not ORM.