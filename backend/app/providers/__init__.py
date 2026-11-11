"""Speech and LLM provider Protocols and adapters."""

from backend.app.providers.base import (
    ASRProvider,
    LLMOptions,
    LLMProvider,
    Msg,
    Transcript,
    TTSProvider,
    VADEvent,
    VADProvider,
    Word,
)
from backend.app.providers.fakes import FakeASR, FakeLLM, FakeTTS, FakeVAD

__all__ = [
    "ASRProvider",
    "FakeASR",
    "FakeLLM",
    "FakeTTS",
    "FakeVAD",
    "LLMOptions",
    "LLMProvider",
    "Msg",
    "TTSProvider",
    "Transcript",
    "VADEvent",
    "VADProvider",
    "Word",
]
