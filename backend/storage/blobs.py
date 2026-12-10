from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from backend.core.errors import CoachError

if TYPE_CHECKING:
    from backend.core.config import Settings


class BlobStore(Protocol):
    def put(self, key: str, data: bytes) -> None: ...

    def get(self, key: str) -> bytes: ...

    def delete(self, key: str) -> bool: ...


def _validate_key(key: str) -> None:
    if not key or key.startswith("/") or "\\" in key:
        raise CoachError("invalid blob key")
    parts = key.split("/")
    if any(p in ("", ".", "..") for p in parts):
        raise CoachError("invalid blob key")


class FileBlobStore:
    """File-backed blobs under ``data_dir``; keys are relative paths such as ``audio/1/0.wav``."""

    def __init__(self, data_dir: Path) -> None:
        self._root = data_dir.resolve()

    def _path_for(self, key: str) -> Path:
        _validate_key(key)
        target = (self._root / key).resolve()
        if not target.is_relative_to(self._root):
            raise CoachError("blob key escapes data directory")
        return target

    def put(self, key: str, data: bytes) -> None:
        path = self._path_for(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        os.chmod(path.parent, 0o700)
        tmp = path.with_name(f".{path.name}.tmp")
        tmp.write_bytes(data)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
        os.chmod(path, 0o600)

    def get(self, key: str) -> bytes:
        path = self._path_for(key)
        if not path.is_file():
            msg = f"blob not found: {key}"
            raise CoachError(msg)
        return path.read_bytes()

    def delete(self, key: str) -> bool:
        path = self._path_for(key)
        if not path.is_file():
            return False
        path.unlink()
        return True


class MemoryBlobStore:
    """In-memory blob store for tests (hosted key layout)."""

    def __init__(self) -> None:
        self._data: dict[str, bytes] = {}

    def put(self, key: str, data: bytes) -> None:
        _validate_key(key)
        self._data[key] = data

    def get(self, key: str) -> bytes:
        _validate_key(key)
        if key not in self._data:
            msg = f"blob not found: {key}"
            raise CoachError(msg)
        return self._data[key]

    def delete(self, key: str) -> bool:
        _validate_key(key)
        if key not in self._data:
            return False
        del self._data[key]
        return True


def open_blob_store(settings: Settings) -> BlobStore:
    """Return the app's blob store for the active deployment profile."""
    if settings.hosted_blob_storage_enabled():
        from backend.storage.s3blob import S3BlobStore

        return S3BlobStore(
            settings.blob_endpoint or "",
            settings.blob_bucket or "",
            settings.blob_region,
            settings.blob_access_key_id or "",
            settings.blob_secret_access_key or "",
        )
    return FileBlobStore(settings.data_dir)