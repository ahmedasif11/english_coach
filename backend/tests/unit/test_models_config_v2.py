from __future__ import annotations

import ast
from pathlib import Path

import pytest
import yaml

from backend.core.config import load_settings
from backend.core.errors import ConfigError
from backend.providers.models_config import (
    load_models_roles,
    load_models_yaml,
    parse_ollama_model,
)
from backend.providers.util import models_yaml_path

_REPO_ROOT = Path(__file__).resolve().parents[3]
_BACKEND_ROOT = _REPO_ROOT / "backend"


def test_committed_models_yaml_v2_effective_values() -> None:
    doc = load_models_yaml()
    conv = doc.provider_role("conversation_llm")
    analysis = doc.provider_role("analysis_llm")
    tts = doc.provider_role("tts_coach")
    asr_a = doc.provider_role("asr_a")
    asr_b = doc.provider_role("asr_b")
    vad = doc.provider_role("vad")

    assert doc.version in (2, "2")
    assert conv.provider == "ollama"
    assert conv.model == "qwen3:4b-instruct"
    assert conv.endpoint == "http://127.0.0.1:11434"
    assert conv.options.get("num_ctx") == 4096
    assert conv.options.get("keep_alive") == "30m"
    assert conv.options.get("think") is False

    assert analysis.provider == "ollama"
    assert analysis.model == "qwen3:4b-instruct"
    assert analysis.endpoint == "http://127.0.0.1:11434"
    assert analysis.options.get("temperature") == [0.0, 0.5, 0.5]
    assert analysis.options.get("think") is False

    assert asr_a.provider == "parakeet"
    assert asr_a.model == "sherpa-parakeet-tdt-0.6b-v2-int8"
    assert asr_b.provider == "wav2vec2_worker"
    assert asr_b.model == "wav2vec2-base-960h"
    assert asr_b.options.get("hf_id") == "facebook/wav2vec2-base-960h"

    assert tts.provider == "kokoro"
    assert tts.model == "kokoro-82m-onnx"
    assert tts.options.get("voice") == "af_sarah"

    assert vad.provider == "silero"
    assert vad.model == "silero-vad-onnx"
    assert vad.options.get("hangover_ms") == 2000
    assert vad.options.get("min_segment_ms") == 400
    assert vad.options.get("threshold") == 0.5

    roles_cfg = load_models_roles()
    assert roles_cfg.conversation_llm == "qwen3:4b-instruct"
    assert roles_cfg.tts_default_voice == "af_sarah"
    assert roles_cfg.asr_a_id == "sherpa-parakeet-tdt-0.6b-v2-int8"
    assert roles_cfg.asr_b_id == "wav2vec2-base-960h"
    assert roles_cfg.vad_id == "silero-vad-onnx"

    settings = load_settings()
    from backend.analysis.grammar import load_grammar_runtime

    runtime = load_grammar_runtime(grammar_seeds=settings.grammar.seeds)
    assert runtime.llm_extra.get("num_ctx") == 4096
    assert runtime.llm_extra.get("keep_alive") == settings.conversation.keep_alive
    assert runtime.llm_extra.get("keep_alive") == "30m"
    assert runtime.llm_extra.get("keep_alive") != "managed"
    assert runtime.analysis_model == "qwen3:4b-instruct"
    assert runtime.temperatures == (0.0, 0.5, 0.5)


def test_committed_models_yaml_has_no_inline_secrets() -> None:
    text = models_yaml_path().read_text(encoding="utf-8")
    lowered = text.lower()
    assert "sk-" not in lowered
    assert "api_key:" not in lowered
    assert "openai_api" not in lowered


def test_invalid_role_missing_provider_raises(tmp_path: Path) -> None:
    base = yaml.safe_load(models_yaml_path().read_text(encoding="utf-8"))
    base["roles"]["conversation_llm"] = {"model": "x"}
    path = tmp_path / "bad.yaml"
    path.write_text(yaml.dump(base), encoding="utf-8")
    with pytest.raises(ConfigError):
        load_models_yaml(path)


def test_invalid_role_missing_model_raises(tmp_path: Path) -> None:
    base = yaml.safe_load(models_yaml_path().read_text(encoding="utf-8"))
    base["roles"]["asr_a"] = {"provider": "parakeet"}
    path = tmp_path / "bad.yaml"
    path.write_text(yaml.dump(base), encoding="utf-8")
    with pytest.raises(ConfigError):
        load_models_yaml(path)


def test_invalid_temperature_type_raises(tmp_path: Path) -> None:
    base = yaml.safe_load(models_yaml_path().read_text(encoding="utf-8"))
    base["roles"]["analysis_llm"]["options"]["temperature"] = "0.5"
    path = tmp_path / "bad.yaml"
    path.write_text(yaml.dump(base), encoding="utf-8")
    with pytest.raises(ConfigError):
        load_models_yaml(path)


def test_credentials_env_must_be_env_var_name(tmp_path: Path) -> None:
    base = yaml.safe_load(models_yaml_path().read_text(encoding="utf-8"))
    base["roles"]["conversation_llm"]["credentials_env"] = "not-a-valid name"
    path = tmp_path / "bad.yaml"
    path.write_text(yaml.dump(base), encoding="utf-8")
    with pytest.raises(ConfigError):
        load_models_yaml(path)


def test_only_loader_opens_models_yaml_in_production_backend() -> None:
    allowed = {
        (_BACKEND_ROOT / "providers" / "models_config.py").resolve(),
        (_BACKEND_ROOT / "providers" / "util.py").resolve(),
    }
    offenders: list[str] = []
    for py_file in _BACKEND_ROOT.rglob("*.py"):
        if py_file.resolve() in allowed:
            continue
        rel = py_file.relative_to(_BACKEND_ROOT)
        if rel.parts and rel.parts[0] == "app":
            continue
        if rel.parts and rel.parts[0] == "tests":
            continue
        text = py_file.read_text(encoding="utf-8")
        if "models.yaml" not in text:
            continue
        tree = ast.parse(text, filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and node.value == "models.yaml":
                offenders.append(f"{py_file.relative_to(_REPO_ROOT)}:{node.lineno}")
            if isinstance(node, ast.JoinedStr):
                for part in node.values:
                    if isinstance(part, ast.Constant) and part.value == "models.yaml":
                        offenders.append(f"{py_file.relative_to(_REPO_ROOT)}:{node.lineno}")
    assert offenders == [], f"production modules reference models.yaml: {offenders}"


def test_parse_ollama_model_backward_compat() -> None:
    assert parse_ollama_model("ollama:qwen3:4b-instruct") == "qwen3:4b-instruct"
    assert parse_ollama_model("qwen3:4b-instruct") == "qwen3:4b-instruct"