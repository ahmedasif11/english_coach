from __future__ import annotations

import re
import struct
from collections.abc import AsyncIterator, Iterator

from backend.app.providers.base import LLMOptions, Msg, Transcript, VADEvent, Word
from backend.app.providers.vad_segment import VadSegmentTracker


class FakeASR:
    name = "fake-asr"

    def __init__(self, *, text: str = "hello world", verbatim: bool = False) -> None:
        self._text = text
        self._verbatim = verbatim
        self.last_hints: list[str] | None = None

    async def transcribe(
        self,
        pcm16: bytes,
        sr: int = 16_000,
        *,
        hints: list[str] | None = None,
    ) -> Transcript:
        self.last_hints = hints
        duration_ms = max(1, (len(pcm16) // 2) * 1000 // sr)
        words = [
            Word(text=w, start_ms=0, end_ms=duration_ms, conf=0.95)
            for w in self._text.split()
        ]
        return Transcript(
            text=self._text,
            words=words,
            avg_conf=0.95,
            model=self.name,
            verbatim=self._verbatim,
        )


class FakeTTS:
    async def synthesize(
        self,
        text: str,
        *,
        voice: str,
        speed: float = 1.0,
    ) -> AsyncIterator[bytes]:
        sentences = [s.strip() for s in re.split(r"[.!?]+", text) if s.strip()]
        if not sentences:
            sentences = [text or " "]
        for sentence in sentences:
            n = max(160, len(sentence) * 80)
            base = hash((voice, speed, sentence)) & 0xFFFF
            vals = [(base + i) % 997 - 498 for i in range(n)]
            yield struct.pack("<" + "h" * n, *vals)


class FakeLLM:
    def __init__(self) -> None:
        self.last_messages: list[Msg] | None = None
        self.last_schema: dict | None = None
        self.last_options: LLMOptions | None = None

    async def chat(
        self,
        messages: list[Msg],
        *,
        schema: dict | None = None,
        stream: bool = False,
        options: LLMOptions,
    ) -> str | AsyncIterator[str]:
        self.last_messages = list(messages)
        self.last_schema = schema
        self.last_options = options
        content = " ".join(m.content for m in messages if m.role == "user") or "ok"
        if schema is not None:
            content = '{"ok":true}'
        if stream:

            async def _gen() -> AsyncIterator[str]:
                for part in content.split():
                    yield part + " "

            return _gen()
        return content

    async def prewarm(self, messages: list[Msg]) -> None:
        self.last_messages = list(messages)


class FakeVAD:
    """Energy-based or scripted VAD for deterministic tests."""

    def __init__(
        self,
        *,
        energy_threshold: int = 500,
        script: Iterator[VADEvent] | None = None,
        min_segment_ms: int = 400,
        hangover_ms: int = 700,
    ) -> None:
        self._threshold = energy_threshold
        self._script_source = script
        self._script = script
        self._hangover_ms = hangover_ms
        self._min_segment_ms = min_segment_ms
        self.reset_calls = 0
        self._tracker = VadSegmentTracker(
            hangover_ms=hangover_ms,
            min_segment_ms=min_segment_ms,
        )

    def reset(self) -> None:
        self.reset_calls += 1
        self._script = self._script_source
        self._tracker = VadSegmentTracker(
            hangover_ms=self._hangover_ms,
            min_segment_ms=self._min_segment_ms,
        )

    def feed(self, frame: bytes) -> VADEvent | None:
        if self._script is not None:
            try:
                return next(self._script)
            except StopIteration:
                return None

        n = len(frame) // 2
        if n == 0:
            return None
        samples = struct.unpack("<" + "h" * n, frame)
        energy = sum(abs(s) for s in samples) // max(1, n)
        frame_ms = n * 1000 // 16_000
        speech = energy >= self._threshold
        return self._tracker.feed(speech=speech, frame_ms=frame_ms)
