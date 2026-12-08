from __future__ import annotations

import io
import wave
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from backend.conversation.engine import ConversationEngine
from backend.core.clock import FixedClock
from backend.core.config import load_settings
from backend.main import create_app
from backend.models_mgr.manager import ModelManager
from backend.models_mgr.registry import ModelRegistry, RoleName
from backend.providers.base import Usage
from backend.providers.fakes import FakeTTS, ScriptedFakeLLM
from backend.providers.models_config import ProviderRole
from backend.storage.db import create_engine_for_settings, run_migrations
from backend.storage.models import Session as SessionRow
from backend.storage.models import Turn, User
from backend.storage.models import Usage as UsageRow
from backend.tests.unit.manager_yaml_stub import stub_manager_yaml_config
from backend.tests.unit.test_api_rest import _API_BASE, _auth_headers, _test_settings
from backend.tests.unit.test_auth import (
    _ORIGIN,
    _bearer,
    _google_id,
    _hosted_client,
    _hosted_settings,
)
from backend.tests.unit.test_voice_loop import SpyASR
from backend.usage import meter as usage_meter
from backend.usage.meter import (
    maybe_record_conversation_llm_usage,
    session_elapsed_seconds,
    session_over_cap_sync,
)
from backend.voice.events import AudioEvent, ErrorEvent
from backend.voice.loop import VoiceLoop


def _wav_bytes(*, frames: int = 160) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16_000)
        wf.writeframes(b"\x00\x00" * frames)
    return buf.getvalue()


def _remote_conv_role() -> ProviderRole:
    return ProviderRole(
        provider="openai",
        model="gpt-test",
        endpoint="https://api.example.com/v1",
        est_rss_mb=100,
    )


def _loopback_conv_role() -> ProviderRole:
    return ProviderRole(
        provider="ollama",
        model="qwen3:4b-instruct",
        endpoint="http://127.0.0.1:11434",
        est_rss_mb=100,
    )


@pytest.fixture(autouse=True)
def _clear_usage_alert_state() -> None:
    with usage_meter._ALERT_LOG_LOCK:
        usage_meter._ALERT_LOGGED.clear()


def _hosted_db(tmp_path) -> tuple[sessionmaker[Session], FixedClock]:
    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    settings = _hosted_settings(data_dir=tmp_path, session_cap_s=600)
    run_migrations(settings)
    engine = create_engine_for_settings(settings)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    return factory, clock


def _sign_in_hosted(client: TestClient, clock: FixedClock) -> str:
    resp = client.post(
        "/api/v1/auth/google",
        headers={"Origin": _ORIGIN},
        json={"id_token": _google_id(clock)},
    )
    assert resp.status_code == 200
    return str(resp.json()["access_token"])


def _manager(llm: Any, tts: FakeTTS | None = None) -> ModelManager:
    tts = tts or FakeTTS()
    vad = __import__("backend.providers.fakes", fromlist=["FakeVAD"]).FakeVAD(
        min_segment_ms=400
    )
    asr = SpyASR()
    cfg = stub_manager_yaml_config()

    def create(role: RoleName) -> Any:
        if role == "vad":
            return vad
        if role == "conversation_llm":
            return llm
        if role == "tts_coach":
            return tts
        if role == "asr_a":
            return asr
        return SpyASR(name=f"fake-{role}")

    reg = ModelRegistry(
        config=cfg,
        create=create,
        load=lambda _p, _r: None,
        unload=lambda _p, _r: None,
    )
    return ModelManager(registry=reg, initial_profile="live")


def test_session_elapsed_and_cap_boundary() -> None:
    now = datetime(2026, 6, 1, 12, 10, 0, tzinfo=UTC)
    started = "2026-06-01T12:00:00Z"
    assert session_elapsed_seconds(started, now) == 600.0
    assert session_elapsed_seconds(started, now) <= 600.0
    later = datetime(2026, 6, 1, 12, 10, 1, tzinfo=UTC)
    assert session_elapsed_seconds(started, later) == 601.0


def test_record_usage_hosted_non_loopback_only(tmp_path) -> None:
    factory, clock = _hosted_db(tmp_path)
    with factory() as db:
        user = User(created_at="2026-06-01T12:00:00Z")
        db.add(user)
        db.flush()
        sess = SessionRow(
            user_id=user.id,
            mode="conversation",
            status="active",
            started_at="2026-06-01T12:00:00Z",
        )
        db.add(sess)
        db.commit()
        session_id = int(sess.id)
        user_id = int(user.id)

    settings = _hosted_settings(data_dir=tmp_path)
    usage = Usage(input_tokens=40, output_tokens=60)

    roles = {
        "conversation_llm": _remote_conv_role(),
    }
    with patch(
        "backend.usage.meter.load_models_yaml",
        return_value=SimpleNamespace(
            provider_role=lambda name: roles[name],
        ),
    ):
        maybe_record_conversation_llm_usage(
            session_factory=factory,
            settings=settings,
            session_id=session_id,
            usage=usage,
            clock=clock,
        )

    with factory() as db:
        rows = db.scalars(select(UsageRow).where(UsageRow.user_id == user_id)).all()
        assert len(rows) == 1
        assert rows[0].units == 100
        assert rows[0].unit_kind == "tokens"
        assert rows[0].role == "conversation_llm"
        assert rows[0].provider == "openai"

    local_settings = load_settings().model_copy(update={"data_dir": tmp_path})
    maybe_record_conversation_llm_usage(
        session_factory=factory,
        settings=local_settings,
        session_id=session_id,
        usage=usage,
        clock=clock,
    )
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(UsageRow)) == 1

    roles["conversation_llm"] = _loopback_conv_role()
    with patch(
        "backend.usage.meter.load_models_yaml",
        return_value=SimpleNamespace(
            provider_role=lambda name: roles[name],
        ),
    ):
        maybe_record_conversation_llm_usage(
            session_factory=factory,
            settings=settings,
            session_id=session_id,
            usage=Usage(input_tokens=5, output_tokens=5),
            clock=clock,
        )
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(UsageRow)) == 1


def test_engine_records_usage_on_hosted_remote_stub(tmp_path) -> None:
    async def _run() -> None:
        factory, clock = _hosted_db(tmp_path)
        with factory() as db:
            user = User(created_at="2026-06-01T12:00:00Z")
            db.add(user)
            db.flush()
            row = SessionRow(
                user_id=user.id,
                mode="conversation",
                status="active",
                scenario="cafe",
                started_at="2026-06-01T12:00:00Z",
                brief_json='{"version":"v0","text":"You are the coach.","est_tokens":10}',
                plan_json="[]",
                model_info_json='{"llm":"qwen3:4b-instruct"}',
            )
            db.add(row)
            db.commit()
            sid = int(row.id)

        llm = ScriptedFakeLLM(reply_text="Nice work today.")
        tts = FakeTTS()
        settings = _hosted_settings(data_dir=tmp_path, offline_guard=False)
        events: list[Any] = []

        async def emit(ev: Any) -> None:
            events.append(ev)

        roles_patch = _remote_conv_role()

        doc_roles = {"conversation_llm": roles_patch}
        yaml_mock = SimpleNamespace(
            provider_role=lambda name: doc_roles.get(name, _loopback_conv_role()),
        )
        with (
            patch("backend.usage.meter.load_models_yaml", return_value=yaml_mock),
            patch("backend.conversation.engine.load_models_yaml", return_value=yaml_mock),
        ):
            engine = ConversationEngine(
                sid,
                session_factory=factory,
                model_manager=_manager(llm, tts),
                settings=settings,
                emit=emit,
                emit_audio=_noop_audio,
                clock=clock,
            )
            await engine.start()
            await engine.reply(
                __import__(
                    "backend.voice.loop",
                    fromlist=["LearnerTurn"],
                ).LearnerTurn(
                    session_id=sid,
                    turn_id=1,
                    idx=0,
                    text="hello",
                    utterance_end_monotonic=0.0,
                    asr_ms=10,
                )
            )
            await engine.close()

        with factory() as db:
            count = db.scalar(select(func.count()).select_from(UsageRow))
            assert count == 1

    import asyncio

    asyncio.run(_run())


async def _noop_audio(_ev: AudioEvent, _data: bytes) -> None:
    return None


def test_http_turn_upload_409_when_over_session_cap(tmp_path) -> None:
    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    with _hosted_client(clock, data_dir=tmp_path, session_cap_s=600)[0] as client:
        access = _sign_in_hosted(client, clock)
        create = client.post(
            "/api/v1/sessions",
            headers=_bearer(access),
            json={"mode": "conversation"},
        )
        assert create.status_code == 201
        session_id = int(create.json()["id"])
        factory = client.app.state.db
        with factory() as db:
            row = db.get(SessionRow, session_id)
            assert row is not None
            row.started_at = (
                clock.now() - timedelta(seconds=601)
            ).isoformat().replace("+00:00", "Z")
            db.commit()

        upload = client.post(
            f"/api/v1/sessions/{session_id}/turns",
            headers={**_bearer(access), "Content-Type": "audio/wav"},
            content=_wav_bytes(),
        )
        assert upload.status_code == 409


def test_ws_text_turn_error_frame_when_over_cap(tmp_path) -> None:
    async def _run() -> None:
        factory, clock = _hosted_db(tmp_path)
        with factory() as db:
            user = User(created_at="2026-06-01T12:00:00Z")
            db.add(user)
            db.flush()
            row = SessionRow(
                user_id=user.id,
                mode="conversation",
                status="active",
                started_at=(
                    clock.now() - timedelta(seconds=601)
                ).isoformat().replace("+00:00", "Z"),
            )
            db.add(row)
            db.commit()
            sid = int(row.id)

        events: list[Any] = []

        async def emit(ev: Any) -> None:
            events.append(ev)

        settings = _hosted_settings(data_dir=tmp_path, session_cap_s=600, offline_guard=False)
        loop = VoiceLoop(
            sid,
            session_factory=factory,
            model_manager=_manager(ScriptedFakeLLM()),
            audio_store=__import__(
                "backend.storage.audio_store", fromlist=["AudioStore"]
            ).AudioStore(tmp_path),
            settings=settings,
            emit=emit,
            reply=None,
            clock=clock,
        )
        await loop.start()
        await loop.on_text("hello there")
        await loop.close()

        err = [e for e in events if isinstance(e, ErrorEvent)]
        assert any(e.code == "SESSION_CAP_EXCEEDED" for e in err)
        with factory() as db:
            turns = db.scalars(select(Turn).where(Turn.session_id == sid)).all()
            assert turns == []
            sess = db.get(SessionRow, sid)
            assert sess is not None
            assert sess.status == "active"

    import asyncio

    asyncio.run(_run())


def test_get_usage_tokens_and_alert_once(tmp_path) -> None:
    clock = FixedClock(datetime(2026, 6, 1, 15, 0, 0, tzinfo=UTC))
    with _hosted_client(
        clock,
        data_dir=tmp_path,
        usage_alert_tokens=100,
    )[0] as client:
        sign_in = client.post(
            "/api/v1/auth/google",
            headers={"Origin": _ORIGIN},
            json={"id_token": _google_id(clock, sub="usage-alert-user")},
        )
        assert sign_in.status_code == 200
        access = str(sign_in.json()["access_token"])
        factory = client.app.state.db
        with factory() as db:
            user = db.scalars(
                select(User).where(User.auth_subject == "usage-alert-user")
            ).first()
            assert user is not None
            db.add(
                UsageRow(
                    user_id=int(user.id),
                    ts="2026-06-01T10:00:00Z",
                    role="conversation_llm",
                    provider="openai",
                    units=150,
                    unit_kind="tokens",
                )
            )
            db.commit()

        first = client.get("/api/v1/me/usage", headers=_bearer(access))
        assert first.status_code == 200
        body = first.json()
        assert body["tokens_today"] == 150
        assert body["alert"] is True
        with usage_meter._ALERT_LOG_LOCK:
            logged_once = len(usage_meter._ALERT_LOGGED)

        second = client.get("/api/v1/me/usage", headers=_bearer(access))
        assert second.status_code == 200
        assert second.json()["alert"] is True
        with usage_meter._ALERT_LOG_LOCK:
            assert len(usage_meter._ALERT_LOGGED) == logged_once == 1


def test_usage_route_local_404_and_hosted_401(tmp_path) -> None:
    settings = _test_settings(data_dir=tmp_path, offline_guard=False)
    run_migrations(settings)
    local_app = create_app(settings)
    with TestClient(local_app, base_url=_API_BASE) as client:
        token = local_app.state.api_token
        resp = client.get("/api/v1/me/usage", headers=_auth_headers(token))
        assert resp.status_code == 404

    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    with _hosted_client(clock, data_dir=tmp_path)[0] as client:
        denied = client.get("/api/v1/me/usage", headers={"Origin": _ORIGIN})
        assert denied.status_code == 401


def test_session_cap_zero_disables(tmp_path) -> None:
    factory, clock = _hosted_db(tmp_path)
    settings = _hosted_settings(data_dir=tmp_path, session_cap_s=0)
    with factory() as db:
        row = SessionRow(
            user_id=1,
            mode="conversation",
            status="active",
            started_at="2020-01-01T00:00:00Z",
        )
        db.add(User(created_at="2026-01-01T00:00:00Z"))
        db.flush()
        row.user_id = 1
        db.add(row)
        db.commit()
        sid = int(row.id)
    assert not session_over_cap_sync(factory, sid, clock.now(), settings.session_cap_s)