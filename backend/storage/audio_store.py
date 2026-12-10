from __future__ import annotations

import os
from pathlib import Path

from backend.core.errors import CoachError, NotFound


class AudioStore:
    """Learner temp audio under ``<data_dir>/tmp/audio/<session_id>/<turn_idx>.wav``."""

    def __init__(self, data_dir: Path) -> None:
        self._root = (data_dir / "tmp" / "audio").resolve()

    @property
    def root(self) -> Path:
        return self._root

    def _path_for(self, session_id: int, turn_idx: int, *, suffix: str = "opus") -> Path:
        if session_id < 0 or turn_idx < 0:
            raise CoachError("session_id and turn_idx must be non-negative integers")
        if "/" in suffix or "\\" in suffix or ".." in suffix:
            raise CoachError("invalid audio file suffix")

        session_dir = self._root / str(session_id)
        target = (session_dir / f"{turn_idx}.{suffix}").resolve()
        if not target.is_relative_to(self._root):
            raise CoachError("audio path escapes data directory")
        return target

    def save(self, session_id: int, turn_idx: int, data: bytes, *, suffix: str = "opus") -> Path:
        path = self._path_for(session_id, turn_idx, suffix=suffix)
        session_dir = path.parent
        session_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(session_dir, 0o700)

        tmp = path.with_name(f".{path.name}.tmp")
        tmp.write_bytes(data)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
        os.chmod(path, 0o600)
        return path

    def read(self, session_id: int, turn_idx: int, *, suffix: str = "opus") -> bytes:
        path = self._path_for(session_id, turn_idx, suffix=suffix)
        if not path.is_file():
            raise NotFound(f"audio not found: {path.relative_to(self._root)}")
        return path.read_bytes()

    def delete(self, session_id: int, turn_idx: int, *, suffix: str = "opus") -> bool:
        path = self._path_for(session_id, turn_idx, suffix=suffix)
        if not path.is_file():
            return False
        path.unlink()
        return True
