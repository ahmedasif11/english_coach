from __future__ import annotations

import json
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

_MAX_STR = 200
_MAX_LIST = 20
_MAX_SETTINGS_JSON = 4096

ShortStr = Annotated[str, Field(max_length=_MAX_STR)]
ShortStrList = list[ShortStr]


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

    mode: Literal["conversation", "baseline"]
    scenario: str | None = Field(default=None, max_length=_MAX_STR)
    topic_id: str | None = Field(default=None, max_length=32)
    concept_id: str | None = Field(default=None, max_length=_MAX_STR)


class SessionCreatedResponse(BaseModel):
    id: int
    ws_url: str


class SessionSummary(BaseModel):
    id: int
    mode: str | None = None
    scenario: str | None = None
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
    status: Literal["analyzing"]
    job_id: int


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
    practice: bool = False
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
