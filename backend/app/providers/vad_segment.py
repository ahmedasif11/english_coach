from __future__ import annotations

from dataclasses import dataclass

from backend.app.providers.base import VADEvent


@dataclass
class VadSegmentTracker:
    """Pair speech_start/speech_end; defer start until min_segment_ms; drop short blips."""

    hangover_ms: int
    min_segment_ms: int
    offset_ms: int = 0
    _bout_ms: int = 0
    _bout_start_ms: int = 0
    _start_emitted: bool = False
    _hangover_ms: int = 0

    def feed(self, *, speech: bool, frame_ms: int) -> VADEvent | None:
        if frame_ms <= 0:
            return None

        if speech:
            if self._start_emitted:
                self._hangover_ms = self.hangover_ms
            if not self._start_emitted:
                if self._bout_ms == 0:
                    self._bout_start_ms = self.offset_ms
                self._bout_ms += frame_ms
                self.offset_ms += frame_ms
                if self._bout_ms >= self.min_segment_ms:
                    self._start_emitted = True
                    self._hangover_ms = self.hangover_ms
                    return VADEvent(kind="speech_start", offset_ms=self._bout_start_ms)
                return None
            self._bout_ms += frame_ms
            self.offset_ms += frame_ms
            return None

        # silence
        if self._start_emitted:
            self._hangover_ms -= frame_ms
            self.offset_ms += frame_ms
            if self._hangover_ms <= 0:
                end_ms = self.offset_ms
                self._reset_bout()
                return VADEvent(kind="speech_end", offset_ms=end_ms)
            return None

        if self._bout_ms > 0:
            self._reset_bout()
        self.offset_ms += frame_ms
        return None

    def _reset_bout(self) -> None:
        self._bout_ms = 0
        self._bout_start_ms = 0
        self._start_emitted = False
        self._hangover_ms = 0
