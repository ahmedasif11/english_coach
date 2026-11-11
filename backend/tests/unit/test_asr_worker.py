from __future__ import annotations

import asyncio
import os
import signal

import pytest

from backend.app.core.errors import ProviderTimeout, ProviderUnavailable
from backend.app.models_mgr.manager import ModelManager
from backend.app.models_mgr.registry import ModelRegistry, RoleName
from backend.app.models_mgr.workers.client import AsrWorkerClient, process_alive
from backend.app.providers.paths import wav2vec_asr_dir
from backend.app.providers.util import resolve_models_root
from backend.tests.unit.test_model_manager import FakeProvider, _test_config

FAKE_TARGET = "backend.app.models_mgr.workers.fake_target:factory"
SLOW_TARGET = "backend.app.models_mgr.workers.fake_target:slow_factory"


def _pcm(n_samples: int = 8000) -> bytes:
    return b"\x01\x00" * n_samples


@pytest.fixture
def client() -> AsrWorkerClient:
    c = AsrWorkerClient(target_spec=FAKE_TARGET, timeout_s=5.0, ready_timeout_s=30.0)
    yield c
    c.unload()


def test_round_trip_transcript(client: AsrWorkerClient) -> None:
    client.load()
    pcm = _pcm()
    tr = asyncio.run(client.transcribe(pcm))
    assert tr.text == f"pcm_{len(pcm)}"
    assert tr.verbatim is True
    assert tr.model == "fake-worker-asr"


def test_evict_terminates_child(client: AsrWorkerClient) -> None:
    client.load()
    pid = client.pid()
    assert pid is not None
    client.unload()
    assert not process_alive(pid)


def test_kill_worker_then_respawn(client: AsrWorkerClient) -> None:
    client.load()
    pid = client.pid()
    assert pid is not None
    os.kill(pid, signal.SIGKILL)
    pcm = _pcm()
    with pytest.raises(ProviderUnavailable):
        asyncio.run(client.transcribe(pcm))
    tr = asyncio.run(client.transcribe(pcm))
    assert tr.text == f"pcm_{len(pcm)}"
    new_pid = client.pid()
    assert new_pid is not None
    assert new_pid != pid


def test_transcribe_timeout() -> None:
    slow = AsrWorkerClient(
        target_spec=SLOW_TARGET,
        timeout_s=0.5,
        ready_timeout_s=30.0,
    )
    try:
        slow.load()
        with pytest.raises(ProviderTimeout):
            asyncio.run(slow.transcribe(_pcm()))
    finally:
        slow.unload()


def test_offline_guard_active_in_child(client: AsrWorkerClient) -> None:
    client.load()
    assert client.ping_offline_guard() is True


def test_model_manager_acquire_evict_frees_worker() -> None:
    cfg = _test_config()
    holders: dict[RoleName, FakeProvider] = {}

    def create(role: RoleName) -> object:
        if role == "asr_b":
            return AsrWorkerClient(target_spec=FAKE_TARGET, timeout_s=5.0)
        if role not in holders:
            holders[role] = FakeProvider(role=role)
        return holders[role]

    def load(provider: object, _role: RoleName) -> None:
        load_fn = getattr(provider, "load", None)
        if callable(load_fn):
            load_fn()

    async def unload(provider: object, _role: RoleName) -> None:
        unload_fn = getattr(provider, "unload", None)
        if callable(unload_fn):
            unload_fn()

    reg = ModelRegistry(config=cfg, create=create, load=load, unload=unload)
    mgr = ModelManager(registry=reg, initial_profile="analysis")

    async def _run() -> None:
        handle = await mgr.acquire("asr_b")
        provider = handle.provider
        assert isinstance(provider, AsrWorkerClient)
        pid = provider.pid()
        assert pid is not None
        await handle.provider.transcribe(_pcm())
        await mgr.release(handle)
        await mgr.use_profile("live")
        assert not process_alive(pid)

    asyncio.run(_run())


@pytest.mark.skipif(
    not wav2vec_asr_dir(resolve_models_root()).is_dir()
    or not any(wav2vec_asr_dir(resolve_models_root()).iterdir()),
    reason="wav2vec2 ASR-B model files not present",
)
def test_real_wav2vec2_worker_smoke() -> None:
    client = AsrWorkerClient(timeout_s=120.0, ready_timeout_s=180.0)
    try:
        client.load()
        pcm = _pcm(16_000)
        tr = asyncio.run(client.transcribe(pcm))
        assert tr.verbatim is True
        assert isinstance(tr.text, str)
    finally:
        client.unload()
