from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel

from backend.core.errors import CoachError

ObservationKind = Literal[
    "error",
    "correct_use",
    "avoidance",
    "self_repair",
    "gap",
    "pron",
]
ObservationContext = Literal["conversation", "exercise", "delayed_probe", "baseline"]
ObservationScaffold = Literal["S0", "S1", "S2", "S3"]
ObservationStatus = Literal["confirmed", "suspected", "disputed", "rejected"]
DisputeReason = Literal["not_an_error", "did_not_say", "asr_wrong", "other"]

_KINDS = frozenset(
    {"error", "correct_use", "avoidance", "self_repair", "gap", "pron"},
)
_CONTEXTS = frozenset({"conversation", "exercise", "delayed_probe", "baseline"})
_SCAFFOLDS = frozenset({"S0", "S1", "S2", "S3"})
_STATUSES_INSERT = frozenset({"confirmed", "suspected", "rejected"})
_DISPUTE_REASONS = frozenset({"not_an_error", "did_not_say", "asr_wrong", "other"})

FACT_KEY_MAX = 60
FACT_VALUE_MAX = 300
DISPUTE_NOTE_MAX = 500


class LearnerValidationError(CoachError):
    code = "LEARNER_VALIDATION"
    http_status = 422


class ConceptSeedEntry(BaseModel):
    id: str
    domain: str
    title: str
    level: str | None = None


class ObservationDetail(BaseModel):
    confirmed_by: list[str] | None = None
    history: list[dict[str, Any]] | None = None

    model_config = {"extra": "allow"}


class NewObservation(BaseModel):
    concept_id: str
    kind: str
    context: str
    scaffold: str
    status: str
    confidence: float | None = None
    weight: float | None = None
    ts: str | None = None
    created_at: str | None = None
    session_id: int | None = None
    turn_id: int | None = None
    span_start: int | None = None
    span_end: int | None = None
    original_text: str | None = None
    corrected_text: str | None = None
    explanation: str | None = None
    detail: ObservationDetail | dict[str, Any] | None = None
    detector: str | None = None
    prompt_version: str | None = None
    model_name: str | None = None


class DisputeResult(BaseModel):
    observation_id: int
    dispute_id: int
    status: Literal["disputed"] = "disputed"


class PromotionResult(BaseModel):
    promoted_ids: list[int]


class PracticeItemRef(BaseModel):
    item_id: int


class MasteryChange(BaseModel):
    concept_id: str
    from_state: str | None
    to_state: str
    regressed: bool


class ConceptState(BaseModel):
    concept_id: str
    title: str | None
    state: str
    regressed: bool
    p_mean: float | None
    p_low: float | None
    n_eff: float | None
    next_probe_due: str | None
    updated_at: str | None


class EvidenceObservation(BaseModel):
    id: int
    ts: str | None
    kind: str | None
    context: str | None
    scaffold: str | None
    quote: str | None
    detail: dict[str, Any]


class EvidenceBundle(BaseModel):
    concept_id: str
    state: ConceptState | None
    observations: list[EvidenceObservation]
    criteria: dict[str, Any] | None = None


class ProbeDue(BaseModel):
    concept_id: str
    title: str | None
    next_probe_due: str
    state: str | None


class DetectorUseInput(BaseModel):
    concept_id: str
    turn_id: int
    span_start: int | None = None
    span_end: int | None = None
    original_text: str | None = None
    status: str
    opportunity_rule: str
    card_version: int | str
    span_agree: bool
    votes_unchanged: bool
    scaffold: ObservationScaffold = "S0"
    context: ObservationContext = "conversation"
    confidence: float = 1.0


class ProfileFactView(BaseModel):
    id: int
    key: str
    value: str
    pinned: bool
    source_turn_id: int | None = None
    confidence: float
    updated_at: str


class AddFactInput(BaseModel):
    key: str
    value: str
    pinned: bool = False
    source_turn_id: int | None = None
    confidence: float = 1.0


class UpdateFactInput(BaseModel):
    key: str | None = None
    value: str | None = None
    pinned: bool | None = None


def default_observation_weight(context: str, scaffold: str) -> float:
    if scaffold == "S0":
        if context == "delayed_probe":
            return 1.5
        return 1.0
    if scaffold == "S1":
        return 0.8
    if scaffold == "S2":
        return 0.5
    if scaffold == "S3":
        return 0.25
    msg = f"unknown scaffold: {scaffold}"
    raise LearnerValidationError(msg)


def validate_new_observation(obs: NewObservation, *, concept_ids: frozenset[str]) -> NewObservation:
    if obs.concept_id not in concept_ids:
        raise LearnerValidationError(f"unknown concept_id: {obs.concept_id}")
    if obs.kind not in _KINDS:
        raise LearnerValidationError(f"invalid kind: {obs.kind}")
    if obs.context not in _CONTEXTS:
        raise LearnerValidationError(f"invalid context: {obs.context}")
    if obs.scaffold not in _SCAFFOLDS:
        raise LearnerValidationError(f"invalid scaffold: {obs.scaffold}")
    if obs.status == "disputed":
        raise LearnerValidationError("disputed status not allowed on insert")
    if obs.status not in _STATUSES_INSERT:
        raise LearnerValidationError(f"invalid status: {obs.status}")
    if obs.confidence is not None and not (0.0 <= obs.confidence <= 1.0):
        raise LearnerValidationError("confidence must be in [0, 1]")
    if obs.status == "confirmed":
        detail = obs.detail
        confirmed_by: list[str] | None = None
        if isinstance(detail, ObservationDetail):
            confirmed_by = detail.confirmed_by
        elif isinstance(detail, dict):
            raw = detail.get("confirmed_by")
            if isinstance(raw, list):
                confirmed_by = [str(x) for x in raw if isinstance(x, str)]
        if not confirmed_by:
            raise LearnerValidationError(
                "confirmed status requires non-empty detail.confirmed_by",
            )
    if obs.weight is None:
        obs = obs.model_copy(
            update={"weight": default_observation_weight(obs.context, obs.scaffold)},
        )
    return obs


def normalize_fact_key_value(key: str, value: str) -> tuple[str, str]:
    k = key.strip()
    v = value.strip()
    if not k or not v:
        raise LearnerValidationError("key and value must be non-empty after strip")
    if len(k) > FACT_KEY_MAX:
        raise LearnerValidationError(f"key must be at most {FACT_KEY_MAX} characters")
    if len(v) > FACT_VALUE_MAX:
        raise LearnerValidationError(f"value must be at most {FACT_VALUE_MAX} characters")
    return k, v


def validate_dispute_reason(reason: str) -> None:
    if reason not in _DISPUTE_REASONS:
        raise LearnerValidationError(f"invalid dispute reason: {reason}")


def validate_dispute_note(note: str | None) -> None:
    if note is not None and len(note) > DISPUTE_NOTE_MAX:
        raise LearnerValidationError(f"note must be at most {DISPUTE_NOTE_MAX} characters")


LexiconSource = Literal["gap", "above_level"]


class LexiconCandidate(BaseModel):
    lemma: str
    source: LexiconSource
    source_turn_id: int | None = None
    source_session_id: int | None = None
    zipf: float | None = None
    cefr_band: str | None = None


class ScenarioResultInput(BaseModel):
    goal_id: str
    met: int
    quote: str | None = None


class TimedTalkInput(BaseModel):
    prompt_id: str
    target_s: Literal[60, 90, 120]
    word_count: int | None = None
    fillers_per_100: float | None = None
    markers_json: str | None = None
    retell_of_session_id: int | None = None


class TimedTalkView(BaseModel):
    session_id: int
    prompt_id: str
    target_s: int
    word_count: int | None = None
    fillers_per_100: float | None = None
    markers_json: str | None = None
    retell_of_session_id: int | None = None
