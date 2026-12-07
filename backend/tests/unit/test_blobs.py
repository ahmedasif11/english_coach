from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest

from backend.core.errors import CoachError
from backend.storage.blobs import FileBlobStore, MemoryBlobStore


def test_memory_blob_store_round_trip() -> None:
    store = MemoryBlobStore()
    key = "audio/7/42/3.wav"
    payload = b"wav-bytes"
    store.put(key, payload)
    assert store.get(key) == payload
    assert store.delete(key) is True
    assert store.delete(key) is False
    with pytest.raises(CoachError):
        store.get(key)


def test_file_blob_store_rejects_escape(tmp_path: Path) -> None:
    store = FileBlobStore(tmp_path)
    with pytest.raises(CoachError):
        store.put("../escape.wav", b"x")


def test_file_blob_store_writes_private_mode(tmp_path: Path) -> None:
    store = FileBlobStore(tmp_path)
    key = "audio/1/0.wav"
    store.put(key, b"data")
    path = tmp_path / key
    mode = stat.S_IMODE(os.stat(path).st_mode)
    assert mode == 0o600
    assert store.get(key) == b"data"