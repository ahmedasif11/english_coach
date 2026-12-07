from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field, ValidationError, field_validator

from backend.core.errors import ConfigError
from backend.providers.util import models_yaml_path

ProviderRoleName = Literal[
    "conversation_llm",
    "analysis_llm",
    "asr_a",
    "asr_b",
    "tts_coach",
    "vad",
]

PROVIDER_ROLE_NAMES: tuple[ProviderRoleName, ...] = (
    "conversation_llm",
    "analysis_llm",
    "asr_a",
    "asr_b",
    "tts_coach",
    "vad",
)

_CREDENTIALS_ENV_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def parse_ollama_model(ref: str) -> str:
    if ref.startswith("ollama:"):
        return ref.removeprefix("ollama:")
    return ref


class ProviderRole(BaseModel):
    provider: str
    model: str
    endpoint: str | None = None
    credentials_env: str | None = None
    options: dict[str, Any] = Field(default_factory=dict)
    fallback: str | None = None
    est_rss_mb: int | None = None

    @field_validator("credentials_env")
    @classmethod
    def _validate_credentials_env(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not _CREDENTIALS_ENV_RE.fullmatch(value):
            msg = (
                "credentials_env must be an environment variable name "
                f"(letters, digits, underscore); got {value!r}"
            )
            raise ValueError(msg)
        return value


class ModelsYamlDocument(BaseModel):
    version: str | int
    updated: str | None = None
    profiles: dict[str, Any] = Field(default_factory=dict)
    budgets_mb: dict[str, int] = Field(default_factory=dict)
    roles: dict[str, Any] = Field(default_factory=dict)

    def provider_role(self, name: ProviderRoleName) -> ProviderRole:
        return self._provider_roles[name]

    @property
    def _provider_roles(self) -> dict[ProviderRoleName, ProviderRole]:
        return _provider_roles_from_raw(self.roles)


def _provider_roles_from_raw(roles_raw: dict[str, Any]) -> dict[ProviderRoleName, ProviderRole]:
    out: dict[ProviderRoleName, ProviderRole] = {}
    for role_name in PROVIDER_ROLE_NAMES:
        block = roles_raw.get(role_name)
        if not isinstance(block, dict):
            raise ConfigError(f"roles.{role_name} missing or invalid in models.yaml")
        try:
            role = ProviderRole.model_validate(block)
        except ValidationError as exc:
            raise ConfigError(f"roles.{role_name} invalid in models.yaml: {exc}") from exc
        if not role.provider or not role.model:
            raise ConfigError(f"roles.{role_name} requires provider and model in models.yaml")
        if role.est_rss_mb is None:
            raise ConfigError(f"roles.{role_name}.est_rss_mb missing in models.yaml")
        _validate_role_options(role_name, role.options)
        out[role_name] = role
    return out


def _validate_role_options(role_name: ProviderRoleName, options: dict[str, Any]) -> None:
    if role_name == "analysis_llm":
        temps = options.get("temperature")
        if not isinstance(temps, list) or not temps:
            raise ConfigError("analysis_llm.options.temperature must be a non-empty list")
        for entry in temps:
            if not isinstance(entry, (int, float)):
                raise ConfigError("analysis_llm.options.temperature entries must be numbers")
    if role_name == "conversation_llm" and "num_ctx" not in options:
        raise ConfigError("conversation_llm.options.num_ctx missing in models.yaml")


def load_models_yaml(path: Path | None = None) -> ModelsYamlDocument:
    """Single production entrypoint that reads config/models.yaml."""
    cfg_path = path or models_yaml_path()
    if not cfg_path.is_file():
        raise ConfigError(f"models config not found: {cfg_path}")
    with cfg_path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    try:
        doc = ModelsYamlDocument.model_validate(data)
    except ValidationError as exc:
        raise ConfigError(f"models.yaml invalid: {exc}") from exc
    # Force provider-role validation (raises ConfigError with stable messages).
    _ = doc._provider_roles
    return doc


def conversation_num_ctx(path: Path | None = None) -> int:
    role = load_models_yaml(path).provider_role("conversation_llm")
    return int(role.options["num_ctx"])


@dataclass(frozen=True)
class VadRoleConfig:
    hangover_ms: int = 2000
    min_segment_ms: int = 400
    threshold: float = 0.5


@dataclass(frozen=True)
class ModelsRoleConfig:
    conversation_llm: str
    tts_default_voice: str
    asr_a_id: str
    asr_b_id: str
    vad_id: str
    vad: VadRoleConfig


def load_models_roles(path: Path | None = None) -> ModelsRoleConfig:
    doc = load_models_yaml(path)
    conv = doc.provider_role("conversation_llm")
    tts = doc.provider_role("tts_coach")
    asr_a = doc.provider_role("asr_a")
    asr_b = doc.provider_role("asr_b")
    vad_role = doc.provider_role("vad")
    vad_opts = vad_role.options
    vad_cfg = VadRoleConfig(
        hangover_ms=int(vad_opts.get("hangover_ms") or 2000),
        min_segment_ms=int(vad_opts.get("min_segment_ms") or 400),
        threshold=float(vad_opts.get("threshold") or 0.5),
    )
    return ModelsRoleConfig(
        conversation_llm=parse_ollama_model(conv.model),
        tts_default_voice=str(tts.options.get("voice") or "af_sarah"),
        asr_a_id=asr_a.model,
        asr_b_id=asr_b.model,
        vad_id=vad_role.model,
        vad=vad_cfg,
    )


def default_vad_config():
    from backend.providers.vad_silero import VadConfig

    v = load_models_roles().vad
    return VadConfig(
        hangover_ms=v.hangover_ms,
        min_segment_ms=v.min_segment_ms,
        threshold=v.threshold,
    )


def analysis_llm_temperatures(path: Path | None = None) -> tuple[float, ...]:
    opts = load_models_yaml(path).provider_role("analysis_llm").options
    temps = opts.get("temperature")
    if not isinstance(temps, list) or not temps:
        raise ConfigError("analysis_llm.options.temperature must be a non-empty list")
    return tuple(float(t) for t in temps)


def analysis_llm_model_name(path: Path | None = None) -> str:
    return parse_ollama_model(load_models_yaml(path).provider_role("analysis_llm").model)