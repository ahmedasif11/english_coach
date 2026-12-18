from __future__ import annotations

from typing import Any


class CoachError(Exception):
    """Base application error with API mapping metadata."""

    code: str = "COACH_ERROR"
    retryable: bool = False
    http_status: int = 500

    def __init__(self, message: str, *, api_extras: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.api_extras = api_extras


class ConfigError(CoachError):
    code = "CONFIG_ERROR"
    http_status = 500


class NotFound(CoachError):
    code = "NOT_FOUND"
    http_status = 404


class AudioNotRetained(CoachError):
    code = "AUDIO_NOT_RETAINED"
    http_status = 404


class NoCard(CoachError):
    code = "NO_CARD"
    http_status = 404


class SessionActive(CoachError):
    code = "SESSION_ACTIVE"
    http_status = 409


class AudioLater(CoachError):
    code = "AUDIO_LATER"
    http_status = 422


class Conflict(CoachError):
    code = "CONFLICT"
    http_status = 409


class AuthKind(Conflict):
    code = "AUTH_KIND"

    def __init__(self, message: str = "account uses Google sign-in") -> None:
        super().__init__(message)


class ModelUnavailable(CoachError):
    code = "MODEL_UNAVAILABLE"
    retryable = True
    http_status = 503


class ProviderTimeout(CoachError):
    code = "PROVIDER_TIMEOUT"
    retryable = True
    http_status = 504


class ProviderUnavailable(CoachError):
    code = "PROVIDER_UNAVAILABLE"
    retryable = True
    http_status = 503


class OfflineViolation(CoachError):
    code = "OFFLINE_VIOLATION"
    http_status = 503


class PayloadTooLarge(CoachError):
    code = "PAYLOAD_TOO_LARGE"
    http_status = 413


class UnsupportedAudio(CoachError):
    code = "UNSUPPORTED_AUDIO"
    http_status = 415


class AudioTooLong(CoachError):
    code = "AUDIO_TOO_LONG"
    http_status = 422


class InvalidTopicId(CoachError):
    code = "INVALID_TOPIC_ID"
    http_status = 422


class InvalidScenarioId(CoachError):
    code = "INVALID_SCENARIO"
    http_status = 422


class InvalidTimedTalk(CoachError):
    code = "INVALID_TIMED_TALK"
    http_status = 422


class DecoderUnavailable(CoachError):
    code = "DECODER_UNAVAILABLE"
    retryable = True
    http_status = 503
