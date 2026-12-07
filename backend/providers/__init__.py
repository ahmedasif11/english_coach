"""Speech and LLM provider Protocols and adapters."""

from backend.providers.base import (
    ASRProvider,
    LLMOptions,
    LLMProvider,
    Msg,
    Transcript,
    TTSProvider,
    Usage,
    VADEvent,
    VADProvider,
    Word,
)
from backend.providers.fakes import FakeASR, FakeLLM, FakeTTS, FakeVAD

__all__ = [
    "ASRProvider",
    "FakeASR",
    "FakeLLM",
    "FakeTTS",
    "FakeVAD",
    "LLMOptions",
    "LLMProvider",
    "Usage",
    "Msg",
    "TTSProvider",
    "Transcript",
    "VADEvent",
    "VADProvider",
    "Word",
]
