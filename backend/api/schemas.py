from __future__ import annotations

import json
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

_MAX_STR = 200
_MAX_LIST = 20
_MAX_SETTINGS_JSON = 4096

ShortStr = Annotated[str, Field(max_length=_MAX_STR)]
ShortStrList = list[ShortStr]


class MeResponse(BaseModel):
    display_email: str | None = None
    auth_kind: Literal["password", "google"]
    created_at: str


class PatchMeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_email: str = Field(min_length=1, max_length=254)
    current_password: str = Field(min_length=8, max_length=128)

    @field_validator("display_email")
    @classmethod
    def validate_email_shape(cls, value: str) -> str:
        from backend.auth.passwords import normalize_email

        normalized = normalize_email(value)
        if normalized.count("@") != 1:
            msg = "invalid email"
            raise ValueError(msg)
        if len(normalized) > 254:
            msg = "invalid email"
            raise ValueError(msg)
        return normalized


class ProfileResponse(BaseModel):
    display_name: str | None = None
    l1: str | None = None
    target_accent: str | None = None
    goals: list[str] = Field(default_factory=list)
    interests: list[str] = Field(default_factory=list)
    self_level: str | None = None
    level_estimate: str | None = None
    available_min_per_day: int | None = None
    settings: dict[str, Any] = Field(default_factory=dict)
    updated_at: str | None = None


class ProfileUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str | None = Field(default=None, max_length=_MAX_STR)
    l1: str | None = Field(default=None, max_length=_MAX_STR)
    target_accent: str | None = Field(default=None, max_length=_MAX_STR)
    goals: ShortStrList | None = Field(default=None, max_length=_MAX_LIST)
    interests: ShortStrList | None = Field(default=None, max_length=_MAX_LIST)
    self_level: str | None = Field(default=None, max_length=_MAX_STR)
    available_min_per_day: int | None = Field(default=None, ge=0, le=1440)
    settings: dict[str, Any] | None = None

    @field_validator("settings")
    @classmethod
    def settings_json_size(cls, value: dict[str, Any] | None) -> dict[str, Any] | None:
        if value is None:
            return value
        if len(json.dumps(value, separators=(",", ":"))) > _MAX_SETTINGS_JSON:
            msg = "settings JSON must be at most 4096 bytes"
            raise ValueError(msg)
        return value


class SessionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: Literal["conversation", "baseline", "practice", "timed_talk", "guided_talk"]
    scenario: str | None = Field(default=None, max_length=_MAX_STR)
    scenario_id: str | None = Field(default=None, max_length=32)
    level: str | None = Field(default=None, max_length=32)
    topic_id: str | None = Field(default=None, max_length=32)
    concept_id: str | None = Field(default=None, max_length=_MAX_STR)
    prompt_id: str | None = Field(default=None, max_length=32)
    duration_s: int | None = Field(default=None, ge=1, le=999)
    retell_of_session_id: int | None = None
    replace_active: Literal["abandon"] | None = None


class SessionCreatedResponse(BaseModel):
    id: int
    ws_url: str


class SessionSummary(BaseModel):
    id: int
    mode: str | None = None
    scenario: str | None = None
    scenario_id: str | None = None
    topic_id: str | None = None
    concept_id: str | None = None
    started_at: str | None = None
    ended_at: str | None = None
    status: str | None = None


class SessionListResponse(BaseModel):
    sessions: list[SessionSummary]
    limit: int
    offset: int


class SessionEndResponse(BaseModel):
    session_id: int
    status: Literal["analyzing", "ended"]
    job_id: int | None = None


class SessionAbandonResponse(BaseModel):
    session_id: int
    status: Literal["ended"] = "ended"


class ReviewResponse(BaseModel):
    session_id: int
    status: str | None = None
    content: dict[str, Any] = Field(default_factory=dict)
    generated_at: str | None = None


class HealthResponse(BaseModel):
    status: Literal["ok"]
    profile: Literal["local-offline", "hosted"]
    providers: dict[str, str]
    version: str
    models: dict[str, Any]
    jobs: dict[str, Any]


class HealthReadyResponse(BaseModel):
    ready: bool
    reason: Literal["migrations"] | None = None


class MetaFeatures(BaseModel):
    practice: bool = True
    pronunciation: bool = False


class MetaResponse(BaseModel):
    protocol: Literal[1] = 1
    min_client_version: Literal["1.0.0"] = "1.0.0"
    audio_in: list[str] = Field(default_factory=lambda: ["pcm16_16k"])
    audio_out: list[str] = Field(default_factory=lambda: ["pcm16_24k"])
    voices: list[str]
    features: MetaFeatures = Field(default_factory=MetaFeatures)


class DeleteDataRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirm: Literal["DELETE"]


class ProfileFactResponse(BaseModel):
    id: int
    key: str
    value: str
    pinned: bool
    source_turn_id: int | None = None
    confidence: float
    updated_at: str


class ProfileFactListResponse(BaseModel):
    facts: list[ProfileFactResponse]


class ProfileFactCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str
    value: str
    pinned: bool = False
    source_turn_id: int | None = None
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)


class ProfileFactPatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str | None = None
    value: str | None = None
    pinned: bool | None = None


class ObservationDisputeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Literal["not_an_error", "did_not_say", "asr_wrong", "other"]
    note: str | None = Field(default=None, max_length=500)


class ObservationDisputeResponse(BaseModel):
    observation_id: int
    dispute_id: int
    status: Literal["disputed"] = "disputed"


class TurnUploadResponse(BaseModel):
    id: int
    idx: int
    duration_ms: int
    audio_path: str


class UsageResponse(BaseModel):
    tokens_today: int
    alert: bool


class AudioSignedUrlResponse(BaseModel):
    url: str
    expires_in: Literal[120] = 120


PracticeStage = Literal[
    "diagnose",
    "teach",
    "noticing",
    "controlled",
    "guided",
    "transfer",
    "verdict",
    "abandoned",
]


class PracticeConceptSummary(BaseModel):
    concept_id: str
    title: str
    level: str | int | None = None
    card_version: str | int | None = None
    reviewed_by_owner: bool
    state: str


class PracticeCardView(BaseModel):
    concept_id: str
    title: str | None = None
    level: str | int | None = None
    card_version: str | int | None = None
    reviewed_by_owner: bool
    explain: dict[str, Any] | None = None
    contrast: str | None = None
    examples: dict[str, Any] | None = None
    common_mistakes: list[Any] | None = None
    l1_notes: dict[str, Any] | None = None
    ladder: dict[str, Any] | None = None


class PracticeRunCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    concept_id: str | None = Field(default=None, max_length=_MAX_STR)
    lexicon_item_id: int | None = None
    source_observation_id: int | None = None
    recommendation_id: int | None = None
    replace_active: Literal["abandon"] | None = None

    @model_validator(mode="after")
    def exactly_one_practice_target(self) -> PracticeRunCreateRequest:
        has_concept = self.concept_id is not None and self.concept_id != ""
        has_lexicon = self.lexicon_item_id is not None
        if has_concept == has_lexicon:
            msg = "exactly one of concept_id or lexicon_item_id is required"
            raise ValueError(msg)
        return self


class PracticeRunCreatedResponse(BaseModel):
    run_id: int
    session_id: int
    stage: PracticeStage


class PracticeRunProgress(BaseModel):
    done: int = Field(ge=0)
    total: int = Field(ge=0)


class PracticeRunStatus(BaseModel):
    stage: PracticeStage
    progress: PracticeRunProgress
    scaffold_level: str | None = None
    card_reviewed: bool
    verdict: Literal["improving", "needs_more"] | None = None
    can_go_back: bool = False


class PracticeAdvanceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["start", "continue", "back"]


class PracticeAttemptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_id: int
    answer: str = Field(max_length=2000)


class PracticeRunEndResponse(BaseModel):
    stage: Literal["abandoned"] = "abandoned"


PlanItemStatus = Literal["open", "accepted", "skipped", "done", "expired"]
PlanActivity = Literal["practice", "conversation", "lexicon"]


class PlanReasonView(BaseModel):
    text: str
    observation_id: int | None = None
    quote: str | None = None
    date: str | None = None


class PlanItemView(BaseModel):
    id: int
    activity: PlanActivity
    concept_id: str | None = None
    lexicon_item_id: int | None = None
    title: str
    reason: PlanReasonView
    est_min: int = Field(ge=1)
    status: PlanItemStatus


class TodayPlanResponse(BaseModel):
    plan_date: str
    items: list[PlanItemView]


class LearnerMasteryRow(BaseModel):
    concept_id: str
    title: str
    state: str
    regressed: bool
    card_reviewed: bool
    n_eff: float | None = None
    last_evidence_at: str | None = None


class LearnerConceptQuote(BaseModel):
    text: str
    date: str | None = None
    kind: str | None = None
    status: str | None = None
    source: str | None = None


class LearnerConceptDetail(BaseModel):
    state: str
    why: str
    criteria: dict[str, Any] = Field(default_factory=dict)
    counts: dict[str, int] = Field(default_factory=dict)
    quotes: list[LearnerConceptQuote] = Field(default_factory=list)
    history: list[dict[str, Any]] = Field(default_factory=list)


class LearnerMetricsDay(BaseModel):
    date: str
    words: int = Field(ge=0)
    minutes: float = Field(ge=0)
    errors_per_100w: float = Field(ge=0)


class LearnerMetricsResponse(BaseModel):
    sessions: list[LearnerMetricsDay]
    practice_minutes: float = Field(ge=0)


WeeklyProseSource = Literal["llm", "template"]


class WeeklyGrammarStateChange(BaseModel):
    concept_id: str
    rule: str
    from_state: str | None = None
    to_state: str | None = None


class WeeklyLexiconCount(BaseModel):
    count: int = Field(ge=0)
    lemmas: list[str] = Field(default_factory=list)


class WeeklyTopGrammarCategory(BaseModel):
    category_id: str
    count: int = Field(ge=1)


class WeeklyNextFocus(BaseModel):
    activity: str
    title: str
    reason: str = ""


class WeeklySummaryFacts(BaseModel):
    minutes: float = Field(ge=0)
    sessions: int = Field(ge=0)
    words: int = Field(ge=0)
    grammar_state_changes: list[WeeklyGrammarStateChange] = Field(default_factory=list)
    lexicon_kept: WeeklyLexiconCount
    lexicon_established: WeeklyLexiconCount
    top_grammar_category: WeeklyTopGrammarCategory | None = None
    next_focus: WeeklyNextFocus | None = None


class WeeklySummaryResponse(BaseModel):
    week_start: str
    facts: WeeklySummaryFacts
    prose: str
    prose_source: WeeklyProseSource


LexiconItemStatus = Literal[
    "proposed",
    "learning",
    "used_unprompted",
    "established",
    "skipped",
]


class LexiconItemResponse(BaseModel):
    id: int
    lemma: str
    status: LexiconItemStatus
    source: Literal["gap", "above_level"] | None = None
    cefr_band: str | None = None
    zipf: float | None = None
    fsrs_due: str | None = None


class ScenarioGoalResponse(BaseModel):
    id: str
    text: str


class ScenarioLevelSteersResponse(BaseModel):
    easier: str
    default: str
    harder: str


class ScenarioCatalogEntry(BaseModel):
    id: str
    title: str
    reviewed_by_owner: bool
    goals: list[ScenarioGoalResponse]
    steer: str
    level_steers: ScenarioLevelSteersResponse
