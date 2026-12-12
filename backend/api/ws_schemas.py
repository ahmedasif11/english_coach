from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


class PttFrame(BaseModel):
    model_config = ConfigDict(extra="forbid")

    t: Literal["ptt"] = "ptt"
    on: bool


class ModeFrame(BaseModel):
    model_config = ConfigDict(extra="forbid")

    t: Literal["mode"] = "mode"
    handsfree: bool


class TextFrame(BaseModel):
    model_config = ConfigDict(extra="forbid")

    t: Literal["text"] = "text"
    text: str = Field(..., max_length=4000)


class EndFrame(BaseModel):
    model_config = ConfigDict(extra="forbid")

    t: Literal["end"] = "end"


class EndTurnFrame(BaseModel):
    model_config = ConfigDict(extra="forbid")

    t: Literal["end_turn"] = "end_turn"


ClientFrame = Annotated[
    PttFrame | ModeFrame | TextFrame | EndFrame | EndTurnFrame,
    Field(discriminator="t"),
]


class AnalysisEvent(BaseModel):
    t: Literal["analysis"] = "analysis"
    job: int
    progress: float = Field(..., ge=0.0, le=1.0)
