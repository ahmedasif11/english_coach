from __future__ import annotations

import subprocess
from pathlib import Path

from fastapi.testclient import TestClient

from backend.core.config import load_settings
from backend.main import create_app

_REPO_ROOT = Path(__file__).resolve().parents[3]
_REAL_DATA_DIR = Path("~/.local/share/english_coach").expanduser()
_AUDIO_UI_PREFIX = "frontend/src/audio/"
_MOBILE_AUDIO_UI_PREFIX = "mobile/lib/audio/"
_INGEST_AUDIO_PREFIX = "backend/audio/"
_ALLOWED_AUDIO_PREFIXES = (_AUDIO_UI_PREFIX, _MOBILE_AUDIO_UI_PREFIX, _INGEST_AUDIO_PREFIX)

_BANNED_SUFFIXES = (
    ".wav",
    ".flac",
    ".opus",
    ".mp3",
    ".m4a",
    ".ogg",
    ".webm",
    ".sqlite",
    ".sqlite-wal",
    ".sqlite-shm",
    ".gguf",
    ".onnx",
    ".pt",
    ".pth",
    ".ckpt",
    ".safetensors",
)


def _tracked_repo_files() -> list[str]:
    raw = subprocess.check_output(
        ["git", "ls-files", "-z"],
        cwd=_REPO_ROOT,
        text=True,
    )
    if not raw:
        return []
    return [p for p in raw.split("\0") if p]


def _path_has_forbidden_segment(path: str) -> bool:
    parts = path.split("/")
    if "data" in parts:
        return True
    if "audio" not in parts:
        return False
    return not any(path.startswith(prefix) for prefix in _ALLOWED_AUDIO_PREFIXES)


def test_git_tracks_no_personal_or_model_artifacts() -> None:
    offenders: list[str] = []
    for path in _tracked_repo_files():
        if any(path.endswith(suffix) for suffix in _BANNED_SUFFIXES):
            offenders.append(path)
            continue
        if _path_has_forbidden_segment(path):
            offenders.append(path)
    assert offenders == []


def test_app_data_dir_stays_in_test_tmp_not_owner_home(tmp_path: Path) -> None:
    settings = load_settings().model_copy(update={"data_dir": tmp_path})
    app = create_app(settings)
    resolved = app.state.settings.data_dir.resolve()
    assert resolved.is_relative_to(tmp_path.resolve())
    assert resolved != _REAL_DATA_DIR.resolve()
    with TestClient(app, base_url="http://127.0.0.1:8765"):
        pass