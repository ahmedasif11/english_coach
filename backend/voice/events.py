from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class StateEvent(BaseModel):
    t: Literal["state"] = "state"
    v: Literal["listening", "transcribing", "thinking", "speaking", "idle"]


class AsrEvent(BaseModel):
    t: Literal["asr"] = "asr"
    text: str
    final: Literal[True] = True
    turn: int


class ErrorEvent(BaseModel):
    t: Literal["error"] = "error"
    code: str
    message: str


class CoachEvent(BaseModel):
    t: Literal["coach"] = "coach"
    delta: str
    turn: int


class CoachDoneEvent(BaseModel):
    t: Literal["coach_done"] = "coach_done"
    turn: int


class AudioEvent(BaseModel):
    t: Literal["audio"] = "audio"
    turn: int
    sr: int


class MetricsEvent(BaseModel):
    t: Literal["metrics"] = "metrics"
    turn: int
    asr_ms: int | None
    llm_first_ms: int | None
    tts_first_ms: int | None
    total_ms: int


class TalkEndEvent(BaseModel):
    t: Literal["talk_end"] = "talk_end"
    reason: Literal["user", "timer"]


class CorrectionEvent(BaseModel):
    t: Literal["correction"] = "correction"
    turn: int
    original: str
    corrected: str
    note: str | None = None
    explanation: str | None = None


VoiceEvent = (
    StateEvent
    | AsrEvent
    | ErrorEvent
    | CoachEvent
    | CoachDoneEvent
    | AudioEvent
    | MetricsEvent
    | TalkEndEvent
    | CorrectionEvent
)
