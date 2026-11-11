from __future__ import annotations

from pathlib import Path

from backend.app.providers.util import resolve_models_root


def sherpa_asr_dir(models_root: Path, engine: str) -> Path:
    """Resolve sherpa ONNX ASR tree (parakeet / moonshine)."""
    root = models_root / engine
    if not root.is_dir():
        return root
    if any(root.rglob("tokens.txt")):
        return root
    nested = sorted(root.glob("sherpa-onnx-*"))
    if nested:
        return nested[0]
    return root


def pick_onnx(model_dir: Path, stem: str) -> Path:
    candidates = sorted(model_dir.rglob(f"{stem}*.onnx"))
    if not candidates:
        msg = f"no ONNX for {stem!r} under {model_dir}"
        raise FileNotFoundError(msg)
    preferred = [p for p in candidates if "int8" in p.name]
    return preferred[0] if preferred else candidates[0]


def tokens_path(model_dir: Path) -> Path:
    hits = sorted(model_dir.rglob("tokens.txt"))
    if not hits:
        msg = f"tokens.txt missing under {model_dir}"
        raise FileNotFoundError(msg)
    return hits[0]


def kokoro_paths(models_root: Path | None = None) -> tuple[Path, Path]:
    root = (models_root or resolve_models_root()) / "kokoro"
    return root / "kokoro-v1.0.onnx", root / "voices-v1.0.bin"


def wav2vec_asr_dir(models_root: Path | None = None) -> Path:
    return (models_root or resolve_models_root()) / "wav2vec2-base-960h"


def silero_vad_path(models_root: Path | None = None) -> Path:
    root = models_root or resolve_models_root()
    direct = root / "silero" / "silero_vad.onnx"
    if direct.is_file():
        return direct
    hits = sorted(root.rglob("silero_vad.onnx"))
    if hits:
        return hits[0]
    return direct
