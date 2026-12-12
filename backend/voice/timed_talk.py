"""Timed-talk single-buffer turn policy (no VAD hangover end)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Literal

from backend.voice.turn_policy import CompletedUtterance, frame_duration_ms, validate_frame

TalkEndReason = Literal["user", "timer"]


@dataclass(frozen=True)
class TimedTalkFrameResult:
    bad_frame: bool = False


@dataclass(frozen=True)
class TimedTalkCompleteResult:
    reason: TalkEndReason
    utterance: CompletedUtterance | None


@dataclass
class TimedTalkBuffer:
    """Accumulates one learner utterance until end_turn or server timer."""

    target_s: int
    deadline: datetime
    stream_ms: int = 0
    _pcm: bytearray = field(default_factory=bytearray)
    _completed: bool = False
    _reason: TalkEndReason | None = None

    @classmethod
    def create(
        cls,
        *,
        target_s: int,
        started_at: datetime,
    ) -> TimedTalkBuffer:
        return cls(target_s=target_s, deadline=started_at + timedelta(seconds=target_s))

    @property
    def completed(self) -> bool:
        return self._completed

    @property
    def reason(self) -> TalkEndReason | None:
        return self._reason

    def on_frame(self, frame: bytes) -> TimedTalkFrameResult:
        if self._completed:
            return TimedTalkFrameResult()
        if not validate_frame(frame):
            return TimedTalkFrameResult(bad_frame=True)
        self._pcm.extend(frame)
        self.stream_ms += frame_duration_ms(frame)
        return TimedTalkFrameResult()

    def on_ptt(self, _on: bool) -> None:
        return

    def end_turn(self) -> TimedTalkCompleteResult | None:
        if self._completed:
            return None
        return self._finish("user")

    def try_timer(self, now: datetime) -> TimedTalkCompleteResult | None:
        if self._completed:
            return None
        if now < self.deadline:
            return None
        return self._finish("timer")

    def _finish(self, reason: TalkEndReason) -> TimedTalkCompleteResult:
        self._completed = True
        self._reason = reason
        pcm = bytes(self._pcm)
        if not pcm:
            return TimedTalkCompleteResult(reason=reason, utterance=None)
        utterance = CompletedUtterance(
            pcm=pcm,
            started_ms=0,
            ended_ms=self.stream_ms,
        )
        return TimedTalkCompleteResult(reason=reason, utterance=utterance)