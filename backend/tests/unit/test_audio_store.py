from __future__ import annotations

import pytest

from backend.app.core.config import load_settings
from backend.app.core.errors import CoachError, NotFound
from backend.app.storage.audio_store import AudioStore


@pytest.fixture
def audio_store() -> AudioStore:
    return AudioStore(load_settings().data_dir)


def test_save_read_delete_round_trip(audio_store: AudioStore) -> None:
    payload = b"fake-opus-bytes"
    path = audio_store.save(42, 3, payload)
    assert path.is_file()
    assert audio_store.read(42, 3) == payload
    assert audio_store.delete(42, 3) is True
    assert audio_store.delete(42, 3) is False
    with pytest.raises(NotFound):
        audio_store.read(42, 3)


def test_rejects_negative_ids(audio_store: AudioStore) -> None:
    with pytest.raises(CoachError):
        audio_store.save(-1, 0, b"x")
