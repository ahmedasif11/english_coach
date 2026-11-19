from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from backend.app.core.errors import ConfigError
from backend.app.providers.util import models_yaml_path


def parse_ollama_model(ref: str) -> str:
    if ref.startswith("ollama:"):
        return ref.removeprefix("ollama:")
    return ref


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
    cfg_path = path or models_yaml_path()
    if not cfg_path.is_file():
        raise ConfigError(f"models config not found: {cfg_path}")
    with cfg_path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    roles = data.get("roles") or {}
    conv = roles.get("conversation_llm") or {}
    tts = roles.get("tts_coach") or {}
    tts_primary = tts.get("primary") or {}
    asr_a = roles.get("asr_a") or {}
    asr_a_primary = asr_a.get("primary") or {}
    asr_b = roles.get("asr_b") or {}
    asr_b_primary = asr_b.get("primary") or {}
    vad = roles.get("vad") or {}
    conv_primary = conv.get("primary") or ""
    if not conv_primary:
        raise ConfigError("conversation_llm.primary missing in models.yaml")
    vad_cfg = VadRoleConfig(
        hangover_ms=int(vad.get("hangover_ms") or 2000),
        min_segment_ms=int(vad.get("min_segment_ms") or 400),
        threshold=float(vad.get("threshold") or 0.5),
    )
    return ModelsRoleConfig(
        conversation_llm=parse_ollama_model(str(conv_primary)),
        tts_default_voice=str(tts_primary.get("default_voice") or "af_sarah"),
        asr_a_id=str(asr_a_primary.get("id") or "sherpa-parakeet-tdt-0.6b-v2-int8"),
        asr_b_id=str(asr_b_primary.get("id") or "wav2vec2-base-960h"),
        vad_id=str(vad.get("id") or "silero-vad-onnx"),
        vad=vad_cfg,
    )


def default_vad_config():
    from backend.app.providers.vad_silero import VadConfig

    v = load_models_roles().vad
    return VadConfig(
        hangover_ms=v.hangover_ms,
        min_segment_ms=v.min_segment_ms,
        threshold=v.threshold,
    )
