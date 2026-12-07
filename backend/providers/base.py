from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Literal, Protocol, runtime_checkable


@dataclass(frozen=True)
class Word:
    """ASR word span. ``conf`` may be NaN when the engine exposes no per-word score."""

    text: str
    start_ms: int
    end_ms: int
    conf: float


@dataclass(frozen=True)
class Transcript:
    """``avg_conf`` is NaN when no word carried a numeric confidence."""

    text: str
    words: list[Word]
    avg_conf: float
    model: str
    verbatim: bool


@dataclass(frozen=True)
class Msg:
    role: Literal["system", "user", "assistant"]
    content: str


@dataclass(frozen=True)
class ProviderCapabilities:
    """Declared engine features (doc 10 §10); engines read these in T-041+."""

    streaming: bool = False
    structured_output: bool = False
    seed: bool = False
    prewarm: bool = False
    word_timestamps: bool = False
    word_confidence: bool = False
    verbatim: bool = False
    audio_in: bool = False
    audio_out: bool = False
    voices: bool = False


@dataclass(frozen=True)
class Usage:
    """Normalised token/audio usage (doc 10 §10); replaces vendor stream stats."""

    input_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0
    audio_seconds: float = 0.0
    characters: int = 0


@dataclass(frozen=True, kw_only=True)
class LLMOptions:
    temperature: float = 0.0
    max_tokens: int | None = None
    seed: int | None = None
    stop: tuple[str, ...] | None = None
    extra: dict[str, object] | None = None


@dataclass(frozen=True)
class VADEvent:
    kind: Literal["speech_start", "speech_end"]
    offset_ms: int = 0


@runtime_checkable
class ASRProvider(Protocol):
    name: str

    async def transcribe(
        self,
        pcm16: bytes,
        sr: int = 16_000,
        *,
        hints: list[str] | None = None,
    ) -> Transcript: ...


@runtime_checkable
class TTSProvider(Protocol):
    sample_rate: int

    async def synthesize(
        self,
        text: str,
        *,
        voice: str,
        speed: float = 1.0,
    ) -> AsyncIterator[bytes]: ...


@runtime_checkable
class LLMProvider(Protocol):
    async def chat(
        self,
        messages: list[Msg],
        *,
        schema: dict | None = None,
        stream: bool = False,
        options: LLMOptions,
    ) -> str | AsyncIterator[str]: ...

    async def prewarm(
        self,
        messages: list[Msg],
        *,
        options: LLMOptions | None = None,
    ) -> None: ...


@runtime_checkable
class VADProvider(Protocol):
    def feed(self, frame: bytes) -> VADEvent | None: ...

    def reset(self) -> None: ...
