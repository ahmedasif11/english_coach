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


VoiceEvent = StateEvent | AsrEvent | ErrorEvent
