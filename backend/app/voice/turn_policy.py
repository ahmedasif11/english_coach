from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from backend.app.providers.base import VADEvent

_SAMPLE_RATE = 16_000
_MAX_FRAME_BYTES = 3200


def frame_duration_ms(frame: bytes) -> int:
    n_samples = len(frame) // 2
    return n_samples * 1000 // _SAMPLE_RATE


def validate_frame(frame: bytes) -> bool:
    n = len(frame)
    return 1 <= n <= _MAX_FRAME_BYTES and n % 2 == 0


@dataclass(frozen=True)
class CompletedUtterance:
    pcm: bytes
    started_ms: int
    ended_ms: int


@dataclass(frozen=True)
class TurnPolicyResult:
    bad_frame: bool = False
    utterance: CompletedUtterance | None = None


@dataclass
class TurnPolicy:
    """Pure utterance segmentation: VAD hands-free, PTT, and frame validation."""

    default_handsfree: bool
    min_utterance_ms: int
    max_utterance_ms: int
    preroll_ms: int
    vad_min_segment_ms: int

    def __post_init__(self) -> None:
        self._handsfree = self.default_handsfree
        self._stream_ms = 0
        self._ring: deque[tuple[int, bytes]] = deque()
        self._capturing = False
        self._ptt_active = False
        self._utterance_start_ms = 0
        self._utterance_pcm = bytearray()
        self._ring_keep_ms = self.preroll_ms + self.vad_min_segment_ms

    @property
    def handsfree(self) -> bool:
        return self._handsfree

    @property
    def stream_ms(self) -> int:
        return self._stream_ms

    def reset_stream(self) -> None:
        self._stream_ms = 0
        self._ring.clear()
        self._discard_capture()

    def set_handsfree(self, handsfree: bool) -> TurnPolicyResult:
        if handsfree == self._handsfree:
            return TurnPolicyResult()
        if self._capturing:
            self._discard_capture()
        self._handsfree = handsfree
        return TurnPolicyResult()

    def on_ptt(self, on: bool) -> TurnPolicyResult:
        if self._handsfree:
            return TurnPolicyResult()
        if on:
            if not self._capturing:
                self._begin_capture(self._stream_ms)
            self._ptt_active = True
            return TurnPolicyResult()
        if self._ptt_active and self._capturing:
            self._ptt_active = False
            return self._try_complete(end_ms=self._stream_ms, force_end=True)
        self._ptt_active = False
        return TurnPolicyResult()

    def on_frame(
        self,
        frame: bytes,
        *,
        vad_event: VADEvent | None = None,
    ) -> TurnPolicyResult:
        if not validate_frame(frame):
            return TurnPolicyResult(bad_frame=True)

        start_ms = self._stream_ms
        duration_ms = frame_duration_ms(frame)
        self._stream_ms += duration_ms
        end_ms = self._stream_ms

        self._ring.append((start_ms, frame))
        self._trim_ring()

        if self._handsfree:
            return self._on_frame_handsfree(frame, start_ms, end_ms, duration_ms, vad_event)
        return self._on_frame_ptt(frame, duration_ms)

    def discard_partial(self) -> None:
        self._discard_capture()

    def _on_frame_handsfree(
        self,
        frame: bytes,
        start_ms: int,
        _end_ms: int,
        _duration_ms: int,
        vad_event: VADEvent | None,
    ) -> TurnPolicyResult:
        if self._capturing:
            self._utterance_pcm.extend(frame)
            if self._stream_ms - self._utterance_start_ms >= self.max_utterance_ms:
                return self._try_complete(end_ms=self._stream_ms, force_end=True)

        if vad_event is None:
            return TurnPolicyResult()

        if vad_event.kind == "speech_start" and not self._capturing:
            self._begin_capture(vad_event.offset_ms)
            self._utterance_pcm.extend(self._pcm_from_ring(vad_event.offset_ms, start_ms, frame))
            return TurnPolicyResult()

        if vad_event.kind == "speech_end" and self._capturing:
            return self._try_complete(end_ms=vad_event.offset_ms, force_end=True)

        return TurnPolicyResult()

    def _on_frame_ptt(self, frame: bytes, _duration_ms: int) -> TurnPolicyResult:
        if not self._capturing:
            return TurnPolicyResult()
        self._utterance_pcm.extend(frame)
        if self._stream_ms - self._utterance_start_ms >= self.max_utterance_ms:
            return self._try_complete(end_ms=self._stream_ms, force_end=True)
        return TurnPolicyResult()

    def _trim_ring(self) -> None:
        cutoff = self._stream_ms - self._ring_keep_ms
        while self._ring and self._ring[0][0] < cutoff:
            self._ring.popleft()

    def _pcm_from_ring(self, offset_ms: int, current_start_ms: int, current_frame: bytes) -> bytes:
        parts: list[bytes] = []
        for start_ms, chunk in self._ring:
            dur = frame_duration_ms(chunk)
            end_ms = start_ms + dur
            if end_ms <= offset_ms:
                continue
            if start_ms >= current_start_ms:
                break
            if start_ms < offset_ms:
                skip_samples = (offset_ms - start_ms) * _SAMPLE_RATE // 1000
                byte_off = skip_samples * 2
                parts.append(chunk[byte_off:])
            else:
                parts.append(chunk)
        if current_start_ms >= offset_ms:
            parts.append(current_frame)
        return b"".join(parts)

    def _begin_capture(self, started_ms: int) -> None:
        self._capturing = True
        self._utterance_start_ms = started_ms
        self._utterance_pcm = bytearray()

    def _discard_capture(self) -> None:
        self._capturing = False
        self._ptt_active = False
        self._utterance_start_ms = 0
        self._utterance_pcm = bytearray()

    def _try_complete(self, *, end_ms: int, force_end: bool) -> TurnPolicyResult:
        if not self._capturing:
            return TurnPolicyResult()
        duration = end_ms - self._utterance_start_ms
        if duration < self.min_utterance_ms:
            self._discard_capture()
            return TurnPolicyResult()
        _ = force_end
        pcm = bytes(self._utterance_pcm)
        utterance = CompletedUtterance(
            pcm=pcm,
            started_ms=self._utterance_start_ms,
            ended_ms=end_ms,
        )
        self._discard_capture()
        return TurnPolicyResult(utterance=utterance)
