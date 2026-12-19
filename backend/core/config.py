from __future__ import annotations

import ipaddress
import logging
import os
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlparse

import yaml
from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator
from sqlalchemy.engine.url import make_url

from backend.core.errors import ConfigError

_CONFIG_ENV = "ENGLISH_COACH_CONFIG"
_DATA_DIR_ENV = "ENGLISH_COACH_DATA_DIR"
_DATABASE_URL_ENV = "ENGLISH_COACH_DATABASE_URL"
_PROFILE_ENV = "ENGLISH_COACH_PROFILE"
_AUTH_SECRET_ENV = "ENGLISH_COACH_AUTH_SECRET"
_GOOGLE_CLIENT_ID_ENV = "ENGLISH_COACH_GOOGLE_CLIENT_ID"
_ALLOWED_HOSTS_ENV = "ENGLISH_COACH_ALLOWED_HOSTS"
_CORS_ORIGINS_ENV = "ENGLISH_COACH_CORS_ORIGINS"
_EMBED_WORKER_ENV = "ENGLISH_COACH_EMBED_WORKER"
_RETENTION_INTERVAL_ENV = "ENGLISH_COACH_RETENTION_INTERVAL_S"
_TEMP_AUDIO_TTL_ENV = "ENGLISH_COACH_TEMP_AUDIO_TTL_S"
_DEFAULT_TEMP_AUDIO_TTL_S = 86400
_LOG = logging.getLogger(__name__)
_BLOB_ENDPOINT_ENV = "ENGLISH_COACH_BLOB_ENDPOINT"
_BLOB_BUCKET_ENV = "ENGLISH_COACH_BLOB_BUCKET"
_BLOB_REGION_ENV = "ENGLISH_COACH_BLOB_REGION"
_BLOB_ACCESS_KEY_ID_ENV = "ENGLISH_COACH_BLOB_ACCESS_KEY_ID"
_BLOB_SECRET_ACCESS_KEY_ENV = "ENGLISH_COACH_BLOB_SECRET_ACCESS_KEY"
_SESSION_CAP_ENV = "ENGLISH_COACH_SESSION_CAP_S"
_USAGE_ALERT_TOKENS_ENV = "ENGLISH_COACH_USAGE_ALERT_TOKENS"
_DEFAULT_BLOB_REGION = "us-east-1"
_DEFAULT_SESSION_CAP_S = 600
_DEFAULT_USAGE_ALERT_TOKENS = 100_000
DeploymentProfile = Literal["local-offline", "hosted"]
_DEFAULT_DATABASE_URL = "postgresql+psycopg://coach:coach@127.0.0.1:5433/english_coach"
_REPO_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_CONFIG = _REPO_ROOT / "config" / "app.yaml"


def _is_loopback_host(host: str) -> bool:
    if host in ("localhost", "::1"):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _default_database_url() -> str:
    return os.environ.get(_DATABASE_URL_ENV, _DEFAULT_DATABASE_URL)


def _non_negative_int_env(
    environ: dict[str, str],
    key: str,
    default: int,
) -> int:
    raw = environ.get(key, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ConfigError(f"{key} must be a non-negative integer; got {raw!r}") from exc
    if value < 0:
        raise ConfigError(f"{key} must be >= 0; got {value}")
    return value


def _database_url_from_environ(environ: dict[str, str]) -> str:
    return environ.get(_DATABASE_URL_ENV, _DEFAULT_DATABASE_URL)


def _csv_tuple(value: str | None) -> tuple[str, ...]:
    if not value:
        return ()
    return tuple(part.strip() for part in value.split(",") if part.strip())


def _embed_worker_from_environ(environ: dict[str, str]) -> bool:
    raw = environ.get(_EMBED_WORKER_ENV)
    if raw is None:
        return True
    return raw.strip().lower() not in ("0", "false", "no")


def _optional_env_str(environ: dict[str, str], name: str) -> str | None:
    raw = environ.get(name)
    if raw is None:
        return None
    value = raw.strip()
    return value or None


def _blob_settings_from_environ(environ: dict[str, str]) -> dict[str, Any]:
    endpoint = _optional_env_str(environ, _BLOB_ENDPOINT_ENV)
    bucket = _optional_env_str(environ, _BLOB_BUCKET_ENV)
    region = _optional_env_str(environ, _BLOB_REGION_ENV) or _DEFAULT_BLOB_REGION
    access_key_id = _optional_env_str(environ, _BLOB_ACCESS_KEY_ID_ENV)
    secret_access_key = _optional_env_str(environ, _BLOB_SECRET_ACCESS_KEY_ENV)
    return {
        "blob_endpoint": endpoint,
        "blob_bucket": bucket,
        "blob_region": region,
        "blob_access_key_id": access_key_id,
        "blob_secret_access_key": secret_access_key,
    }


def _validate_blob_configuration(settings: Settings) -> None:
    endpoint = settings.blob_endpoint
    if not endpoint:
        return
    host = urlparse(endpoint).hostname
    if settings.profile == "local-offline":
        if host and not _is_loopback_host(host):
            msg = (
                "profile local-offline does not allow non-loopback blob endpoint; "
                f"got host {host!r}"
            )
            raise ConfigError(msg)
        return
    missing: list[str] = []
    if not settings.blob_bucket:
        missing.append(_BLOB_BUCKET_ENV)
    if not settings.blob_access_key_id:
        missing.append(_BLOB_ACCESS_KEY_ID_ENV)
    if not settings.blob_secret_access_key:
        missing.append(_BLOB_SECRET_ACCESS_KEY_ENV)
    if missing:
        raise ConfigError(
            f"hosted blob storage requires {', '.join(missing)} when "
            f"{_BLOB_ENDPOINT_ENV} is set"
        )


def _retention_interval_from_environ(environ: dict[str, str]) -> int:
    raw = environ.get(_RETENTION_INTERVAL_ENV)
    if raw is None:
        return 86400
    value = int(raw)
    if value < 1:
        msg = "ENGLISH_COACH_RETENTION_INTERVAL_S must be >= 1"
        raise ValueError(msg)
    return value


def _validate_database_url(value: str) -> str:
    parsed = make_url(value)
    driver = parsed.drivername
    if driver not in ("postgresql", "postgresql+psycopg"):
        msg = f"database_url must use postgresql or postgresql+psycopg; got {driver!r}"
        raise ValueError(msg)
    host = parsed.host
    if host is None:
        msg = "database_url must include a host"
        raise ValueError(msg)
    if not _is_loopback_host(host):
        msg = f"database_url host must be loopback (127.0.0.0/8, ::1, or localhost); got {host!r}"
        raise ValueError(msg)
    return value


class GrammarSettings(BaseModel):
    seeds: list[int] = Field(default_factory=lambda: [42, 43, 44])
    min_votes: int = Field(default=2, gt=0)
    num_predict: int = Field(default=512, gt=0)
    min_words: int = Field(default=3, gt=0)
    max_words: int = Field(default=60, gt=0)
    span_conf_min: float = Field(default=0.7, ge=0.0, le=1.0)
    max_consecutive_failures: int = Field(default=3, gt=0)

    @model_validator(mode="after")
    def grammar_settings_consistent(self) -> GrammarSettings:
        if self.min_words >= self.max_words:
            msg = "grammar.min_words must be less than grammar.max_words"
            raise ValueError(msg)
        if self.min_votes > len(self.seeds):
            msg = "grammar.min_votes must be <= len(grammar.seeds)"
            raise ValueError(msg)
        return self


class FluencySettings(BaseModel):
    pause_min_ms: int = Field(default=250, gt=0)
    long_pause_ms: int = Field(default=1000, gt=0)
    mtld_min_tokens: int = Field(default=50, gt=0)

    @model_validator(mode="after")
    def pause_order(self) -> FluencySettings:
        if self.pause_min_ms >= self.long_pause_ms:
            msg = "fluency.pause_min_ms must be less than fluency.long_pause_ms"
            raise ValueError(msg)
        return self


class ReviewSettings(BaseModel):
    temperature: float = Field(default=0.3, ge=0.0, le=1.0)
    seed: int = Field(default=7)
    num_predict: int = Field(default=200, gt=0)
    new_words_max: int = Field(default=20, gt=0)


class RepeatFilterSettings(BaseModel):
    question_jaccard: float = Field(default=0.6, ge=0.0, le=1.0)
    sentence_jaccard: float = Field(default=0.8, ge=0.0, le=1.0)
    min_words: int = Field(default=4, ge=1)


class NudgeSettings(BaseModel):
    min_learner_turn: int = Field(default=3, ge=1)
    turns_since_last: int = Field(default=4, ge=0)
    max_per_target: int = Field(default=2, ge=1)
    min_learner_words: int = Field(default=4, ge=1)


class GuidedTalkSettings(BaseModel):
    correction_tts_speed: float = Field(default=0.9, gt=0)
    corrector_timeout_s: float = Field(default=8.0, gt=0)
    max_scan_sentences: int = Field(default=3, ge=1)
    lead_in: str = "Here's a clearer way to say that."
    pause_ms: int = Field(default=700, ge=0)
    praise_every: int = Field(default=3, ge=0)
    praises: list[str] = Field(
        default_factory=lambda: [
            "Nicely said.",
            "That sounded natural.",
            "Clear and correct — good.",
        ]
    )


class ConversationSettings(BaseModel):
    temperature: float = Field(default=0.7, gt=0)
    num_predict: int = Field(default=90, gt=0)
    keep_alive: str = "30m"
    history_token_budget: int = Field(default=900, gt=0)
    truncate_block_turns: int = Field(default=6, gt=0)
    brief_token_cap: int = Field(default=500, gt=0)
    min_chunk_words: int = Field(default=6, gt=0)
    max_chunk_chars: int = Field(default=220, gt=0)
    first_token_timeout_s: float = Field(default=20.0, gt=0)
    reply_timeout_s: float = Field(default=60.0, gt=0)
    tts_speed: float = Field(default=1.0, gt=0)
    repeat_filter: RepeatFilterSettings = Field(default_factory=RepeatFilterSettings)
    nudge: NudgeSettings = Field(default_factory=NudgeSettings)
    guided_talk: GuidedTalkSettings = Field(default_factory=GuidedTalkSettings)


class PlannerNeedWeights(BaseModel):
    needs_practice: float = Field(default=1.0, gt=0)
    regressed: float = Field(default=0.9, gt=0)
    improving: float = Field(default=0.5, gt=0)
    unassessed: float = Field(default=0.4, gt=0)
    mastered: float = Field(default=0.1, gt=0)
    lexicon_due: float = Field(default=0.6, gt=0)


class PlannerSettings(BaseModel):
    need: PlannerNeedWeights = Field(default_factory=PlannerNeedWeights)
    evidence_confidence_divisor: int = Field(default=3, gt=0)
    evidence_window_days: int = Field(default=30, ge=1)
    due_multiplier: float = Field(default=1.5, gt=0)
    variety_recent_multiplier: float = Field(default=0.3, gt=0)
    variety_lookback_days: int = Field(default=1, ge=0)
    conversation_base_score: float = Field(default=0.5, gt=0)
    practice_est_min: int = Field(default=12, ge=1)
    lexicon_est_min: int = Field(default=5, ge=1)
    conversation_est_min: int = Field(default=10, ge=1)
    default_available_min_per_day: int = Field(default=20, ge=1)
    max_items: int = Field(default=3, ge=1)
    min_items: int = Field(default=1, ge=1)
    reason_error_sessions: int = Field(default=3, ge=1)
    cold_start_conversation_sessions: int = Field(default=3, ge=0)


class TurnPolicySettings(BaseModel):
    default_handsfree: bool = True
    min_utterance_ms: int = Field(default=400, gt=0)
    max_utterance_ms: int = Field(default=30_000, gt=0)
    preroll_ms: int = Field(default=300, gt=0)

    @model_validator(mode="after")
    def min_below_max(self) -> TurnPolicySettings:
        if self.min_utterance_ms >= self.max_utterance_ms:
            msg = "turn_policy.min_utterance_ms must be less than max_utterance_ms"
            raise ValueError(msg)
        return self


class Settings(BaseModel):
    profile: DeploymentProfile = "local-offline"
    host: str = "127.0.0.1"
    port: int = 8765
    data_dir: Path = Field(default=Path("~/.local/share/english_coach"))
    database_url: str = Field(default_factory=_default_database_url)
    frontend_dir: Path = Field(default_factory=lambda: _REPO_ROOT / "frontend" / "out")
    log_level: str = "INFO"
    offline_guard: bool = True
    auth_secret: str | None = None
    google_client_id: str | None = None
    allowed_hosts: tuple[str, ...] = ()
    cors_origins: tuple[str, ...] = ()
    temp_audio_ttl_s: int = Field(default=_DEFAULT_TEMP_AUDIO_TTL_S, ge=0)
    asr_conf_floor: float = 0.40
    turn_policy: TurnPolicySettings = Field(default_factory=TurnPolicySettings)
    grammar: GrammarSettings = Field(default_factory=GrammarSettings)
    fluency: FluencySettings = Field(default_factory=FluencySettings)
    review: ReviewSettings = Field(default_factory=ReviewSettings)
    conversation: ConversationSettings = Field(default_factory=ConversationSettings)
    planner: PlannerSettings = Field(default_factory=PlannerSettings)
    embed_worker: bool = True
    retention_interval_s: int = Field(default=86400, ge=1)
    blob_endpoint: str | None = None
    blob_bucket: str | None = None
    blob_region: str = _DEFAULT_BLOB_REGION
    blob_access_key_id: str | None = None
    blob_secret_access_key: str | None = None
    session_cap_s: int = Field(default=_DEFAULT_SESSION_CAP_S, ge=0)
    usage_alert_tokens: int = Field(default=_DEFAULT_USAGE_ALERT_TOKENS, ge=0)

    def hosted_blob_storage_enabled(self) -> bool:
        return self.profile == "hosted" and bool(self.blob_endpoint)

    @field_validator("database_url")
    @classmethod
    def database_url_loopback_postgres(cls, value: str) -> str:
        return _validate_database_url(value)

    @model_validator(mode="after")
    def host_loopback_only_in_local_offline(self) -> Settings:
        if self.profile == "local-offline" and not _is_loopback_host(self.host):
            msg = (
                f"host must be loopback (127.0.0.0/8, ::1, or localhost) "
                f"when profile is local-offline; got {self.host!r}"
            )
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def hosted_requires_auth_config(self) -> Settings:
        if self.profile != "hosted":
            return self
        if not self.auth_secret:
            msg = "auth_secret is required when profile is hosted"
            raise ValueError(msg)
        if not self.google_client_id:
            msg = "google_client_id is required when profile is hosted"
            raise ValueError(msg)
        return self

    @field_validator("data_dir", mode="before")
    @classmethod
    def expand_data_dir(cls, value: Any) -> Path:
        if isinstance(value, str):
            return Path(value).expanduser()
        if isinstance(value, Path):
            return value.expanduser()
        return Path(value)

    @field_validator("frontend_dir", mode="before")
    @classmethod
    def expand_frontend_dir(cls, value: Any) -> Path:
        if value is None:
            return _REPO_ROOT / "frontend" / "out"
        if isinstance(value, str):
            path = Path(value).expanduser()
        elif isinstance(value, Path):
            path = value.expanduser()
        else:
            path = Path(value)
        if not path.is_absolute():
            return (_REPO_ROOT / path).resolve()
        return path.resolve()


def load_settings(
    config_path: Path | None = None,
    *,
    env: dict[str, str] | None = None,
) -> Settings:
    """Load settings from YAML with optional env overrides (for tests)."""
    environ = os.environ if env is None else env
    path = config_path
    if path is None:
        raw = environ.get(_CONFIG_ENV)
        path = Path(raw) if raw else _DEFAULT_CONFIG
    if not path.is_file():
        raise ConfigError(f"config file not found: {path}")

    with path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}

    if "audio_retention_days" in data:
        _LOG.warning(
            "audio_retention_days in %s is ignored (ADR-024); use env %s instead",
            path,
            _TEMP_AUDIO_TTL_ENV,
        )
        data.pop("audio_retention_days", None)

    data_dir_override = environ.get(_DATA_DIR_ENV)
    if data_dir_override:
        data["data_dir"] = data_dir_override

    profile_override = environ.get(_PROFILE_ENV)
    if profile_override:
        data["profile"] = profile_override

    data["database_url"] = _database_url_from_environ(environ)

    auth_secret = environ.get(_AUTH_SECRET_ENV)
    if auth_secret:
        data["auth_secret"] = auth_secret
    google_client_id = environ.get(_GOOGLE_CLIENT_ID_ENV)
    if google_client_id:
        data["google_client_id"] = google_client_id
    allowed_hosts = _csv_tuple(environ.get(_ALLOWED_HOSTS_ENV))
    if allowed_hosts:
        data["allowed_hosts"] = allowed_hosts
    cors_origins = _csv_tuple(environ.get(_CORS_ORIGINS_ENV))
    if cors_origins:
        data["cors_origins"] = cors_origins

    data["embed_worker"] = _embed_worker_from_environ(environ)
    try:
        data["retention_interval_s"] = _retention_interval_from_environ(environ)
    except ValueError as exc:
        raise ConfigError(str(exc)) from exc

    data.update(_blob_settings_from_environ(environ))
    data["session_cap_s"] = _non_negative_int_env(
        environ, _SESSION_CAP_ENV, _DEFAULT_SESSION_CAP_S
    )
    data["usage_alert_tokens"] = _non_negative_int_env(
        environ, _USAGE_ALERT_TOKENS_ENV, _DEFAULT_USAGE_ALERT_TOKENS
    )
    data["temp_audio_ttl_s"] = _non_negative_int_env(
        environ, _TEMP_AUDIO_TTL_ENV, _DEFAULT_TEMP_AUDIO_TTL_S
    )

    try:
        settings = Settings.model_validate(data)
    except ValidationError as exc:
        raise ConfigError(f"invalid configuration: {exc}") from exc
    _validate_blob_configuration(settings)
    return settings
