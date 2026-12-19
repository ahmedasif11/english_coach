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
    password_hash: Mapped[str | None] = mapped_column(Text)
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
            "mode IN ('conversation', 'practice', 'baseline', 'timed_talk', 'guided_talk')",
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
    scenario_id: Mapped[str | None] = mapped_column(Text)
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
    card_path: Mapped[str | None] = mapped_column(Text)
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


class MasteryState(Base):
    __tablename__ = "mastery_state"
    __table_args__ = (
        CheckConstraint(
            "state IN ('unassessed','needs_practice','improving','mastered')",
            name="ck_mastery_state_state",
        ),
        Index("ix_mastery_state_user_concept", "user_id", "concept_id"),
    )

    user_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    concept_id: Mapped[str] = mapped_column(
        String,
        ForeignKey("concept.id"),
        primary_key=True,
    )
    state: Mapped[str | None] = mapped_column(Text)
    regressed: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    alpha: Mapped[float | None] = mapped_column(Float)
    beta: Mapped[float | None] = mapped_column(Float)
    n_eff: Mapped[float | None] = mapped_column(Float)
    p_mean: Mapped[float | None] = mapped_column(Float)
    p_low: Mapped[float | None] = mapped_column(Float)
    independent_opps: Mapped[int | None] = mapped_column(Integer)
    spontaneous_opps: Mapped[int | None] = mapped_column(Integer)
    distinct_days: Mapped[int | None] = mapped_column(Integer)
    distinct_sessions: Mapped[int | None] = mapped_column(Integer)
    first_success_at: Mapped[str | None] = mapped_column(Text)
    last_success_at: Mapped[str | None] = mapped_column(Text)
    last_evidence_at: Mapped[str | None] = mapped_column(Text)
    delayed_probe_passed: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    last_taught_at: Mapped[str | None] = mapped_column(Text)
    next_probe_due: Mapped[str | None] = mapped_column(Text)
    probe_interval_days: Mapped[int | None] = mapped_column(Integer)
    criteria_json: Mapped[str | None] = mapped_column(Text)
    config_version: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[str | None] = mapped_column(Text)


class MasteryHistory(Base):
    __tablename__ = "mastery_history"
    __table_args__ = (Index("ix_mastery_history_user_concept", "user_id", "concept_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    concept_id: Mapped[str | None] = mapped_column(String)
    ts: Mapped[str | None] = mapped_column(Text)
    from_state: Mapped[str | None] = mapped_column(Text)
    to_state: Mapped[str | None] = mapped_column(Text)
    reason_json: Mapped[str | None] = mapped_column(Text)
    config_version: Mapped[str | None] = mapped_column(Text)


class ExerciseItem(Base):
    __tablename__ = "exercise_item"
    __table_args__ = (
        CheckConstraint(
            "type IN ('choose','fill','transform','error_spot','speak_guided','speak_free')",
            name="ck_exercise_item_type",
        ),
        CheckConstraint(
            "scaffold IN ('S1','S2','S3')",
            name="ck_exercise_item_scaffold",
        ),
        CheckConstraint(
            "source IN ('curated','generated','personal_error')",
            name="ck_exercise_item_source",
        ),
        UniqueConstraint("content_key", name="uq_exercise_item_content_key"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    concept_id: Mapped[str | None] = mapped_column(String)
    type: Mapped[str | None] = mapped_column(Text)
    scaffold: Mapped[str | None] = mapped_column(Text)
    difficulty: Mapped[int | None] = mapped_column(Integer)
    prompt_json: Mapped[str | None] = mapped_column(Text)
    answer_key_json: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str | None] = mapped_column(Text)
    validated: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    guard_json: Mapped[str | None] = mapped_column(Text)
    card_version: Mapped[str | None] = mapped_column(Text)
    content_key: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str | None] = mapped_column(Text)
    source_observation_id: Mapped[int | None] = mapped_column(Integer)


class PracticeRun(Base):
    __tablename__ = "practice_run"
    __table_args__ = (
        CheckConstraint(
            (
                "stage IN ('diagnose','teach','noticing','controlled',"
                "'guided','transfer','verdict','abandoned')"
            ),
            name="ck_practice_run_stage",
        ),
        CheckConstraint(
            "verdict IN ('improving','needs_more') OR verdict IS NULL",
            name="ck_practice_run_verdict",
        ),
        Index("ix_practice_run_user_concept", "user_id", "concept_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    session_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("session.id", ondelete="CASCADE"),
    )
    concept_id: Mapped[str | None] = mapped_column(String)
    card_version: Mapped[str | None] = mapped_column(Text)
    card_reviewed: Mapped[int | None] = mapped_column(Integer)
    source_observation_id: Mapped[int | None] = mapped_column(Integer)
    recommendation_id: Mapped[int | None] = mapped_column(Integer)
    stage: Mapped[str | None] = mapped_column(Text)
    scaffold_level: Mapped[str | None] = mapped_column(Text)
    item_queue_json: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[str | None] = mapped_column(Text)
    ended_at: Mapped[str | None] = mapped_column(Text)
    verdict: Mapped[str | None] = mapped_column(Text)
    verdict_json: Mapped[str | None] = mapped_column(Text)
    stage_log_json: Mapped[str | None] = mapped_column(Text)
    lexicon_item_id: Mapped[int | None] = mapped_column(Integer)


class Attempt(Base):
    __tablename__ = "attempt"
    __table_args__ = (
        CheckConstraint(
            "outcome IN ('correct','incorrect','not_attempted')",
            name="ck_attempt_outcome",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    practice_run_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("practice_run.id", ondelete="CASCADE"),
    )
    item_id: Mapped[int | None] = mapped_column(Integer)
    ts: Mapped[str | None] = mapped_column(Text)
    try_no: Mapped[int | None] = mapped_column(Integer)
    response_text: Mapped[str | None] = mapped_column(Text)
    asr_json: Mapped[str | None] = mapped_column(Text)
    outcome: Mapped[str | None] = mapped_column(Text)
    ladder_rung: Mapped[int | None] = mapped_column(Integer)
    credit: Mapped[float | None] = mapped_column(Float)
    final: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    observation_id: Mapped[int | None] = mapped_column(Integer)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    evaluator_json: Mapped[str | None] = mapped_column(Text)


class Recommendation(Base):
    __tablename__ = "recommendation"
    __table_args__ = (
        CheckConstraint(
            "activity IN ('practice','conversation','lexicon')",
            name="ck_recommendation_activity",
        ),
        CheckConstraint(
            "status IN ('open','accepted','skipped','done','expired')",
            name="ck_recommendation_status",
        ),
        Index("ix_recommendation_user_concept", "user_id", "concept_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    plan_date: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str | None] = mapped_column(Text)
    concept_id: Mapped[str | None] = mapped_column(String)
    activity: Mapped[str | None] = mapped_column(Text)
    reason_json: Mapped[str | None] = mapped_column(Text)
    score: Mapped[float | None] = mapped_column(Float)
    rank: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str | None] = mapped_column(Text)
    expires_at: Mapped[str | None] = mapped_column(Text)
    lexicon_item_id: Mapped[int | None] = mapped_column(Integer)


class LexiconItem(Base):
    __tablename__ = "lexicon_item"
    __table_args__ = (
        CheckConstraint(
            "status IN ('proposed','learning','used_unprompted','established','skipped')",
            name="ck_lexicon_item_status",
        ),
        CheckConstraint(
            "source IN ('gap','above_level')",
            name="ck_lexicon_item_source",
        ),
        UniqueConstraint("user_id", "lemma", name="uq_lexicon_item_user_lemma"),
        Index("ix_lexicon_item_user_id", "user_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    lemma: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str | None] = mapped_column(Text)
    source_turn_id: Mapped[int | None] = mapped_column(Integer)
    source_session_id: Mapped[int | None] = mapped_column(Integer)
    zipf: Mapped[float | None] = mapped_column(Float)
    cefr_band: Mapped[str | None] = mapped_column(Text)
    skip_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    fsrs_due: Mapped[str | None] = mapped_column(Text)
    fsrs_stability: Mapped[float | None] = mapped_column(Float)
    fsrs_difficulty: Mapped[float | None] = mapped_column(Float)
    fsrs_state: Mapped[int | None] = mapped_column(Integer)
    fsrs_reps: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    last_review: Mapped[str | None] = mapped_column(Text)
    established_at: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(Text, nullable=False)


class LexiconEvent(Base):
    __tablename__ = "lexicon_event"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('proposed','kept','skipped','review','qualifying_use')",
            name="ck_lexicon_event_kind",
        ),
        Index("ix_lexicon_event_user_id", "user_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    lexicon_item_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("lexicon_item.id", ondelete="CASCADE"),
        nullable=False,
    )
    session_id: Mapped[int | None] = mapped_column(Integer)
    turn_id: Mapped[int | None] = mapped_column(Integer)
    kind: Mapped[str | None] = mapped_column(Text)
    ts: Mapped[str] = mapped_column(Text, nullable=False)
    detail_json: Mapped[str | None] = mapped_column(Text)


class ScenarioResult(Base):
    __tablename__ = "scenario_result"
    __table_args__ = (
        UniqueConstraint("session_id", "goal_id", name="uq_scenario_result_session_goal"),
        Index("ix_scenario_result_user_id", "user_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    session_id: Mapped[int] = mapped_column(Integer, nullable=False)
    scenario_id: Mapped[str] = mapped_column(Text, nullable=False)
    goal_id: Mapped[str] = mapped_column(Text, nullable=False)
    met: Mapped[int] = mapped_column(Integer, nullable=False)
    quote: Mapped[str | None] = mapped_column(Text)


class TimedTalk(Base):
    __tablename__ = "timed_talk"
    __table_args__ = (
        CheckConstraint(
            "target_s IN (60, 90, 120)",
            name="ck_timed_talk_target_s",
        ),
        UniqueConstraint("session_id", name="uq_timed_talk_session_id"),
        Index("ix_timed_talk_user_id", "user_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    session_id: Mapped[int] = mapped_column(Integer, nullable=False)
    prompt_id: Mapped[str] = mapped_column(Text, nullable=False)
    target_s: Mapped[int] = mapped_column(Integer, nullable=False)
    word_count: Mapped[int | None] = mapped_column(Integer)
    fillers_per_100: Mapped[float | None] = mapped_column(Float)
    markers_json: Mapped[str | None] = mapped_column(Text)
    retell_of_session_id: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[str] = mapped_column(Text, nullable=False)


class WeeklySummary(Base):
    __tablename__ = "weekly_summary"
    __table_args__ = (
        CheckConstraint(
            "prose_source IN ('llm','template')",
            name="ck_weekly_summary_prose_source",
        ),
        UniqueConstraint("user_id", "week_start", name="uq_weekly_summary_user_week"),
        Index("ix_weekly_summary_user_id", "user_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    week_start: Mapped[str] = mapped_column(Text, nullable=False)
    facts_json: Mapped[str] = mapped_column(Text, nullable=False)
    prose: Mapped[str | None] = mapped_column(Text)
    prose_source: Mapped[str | None] = mapped_column(Text)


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