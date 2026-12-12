from __future__ import annotations

import struct
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker
from starlette.websockets import WebSocketDisconnect

from backend.api.live_slot import user_is_live_sync
from backend.conversation.engine import ConversationEngine
from backend.core.config import Settings, TurnPolicySettings, load_settings
from backend.core.errors import ModelUnavailable
from backend.main import create_app
from backend.providers.fakes import FakeTTS, FakeVAD, ScriptedFakeLLM
from backend.storage.audio_store import AudioStore
from backend.storage.models import Session as SessionRow
from backend.storage.models import Turn
from backend.tests.unit.test_api_rest import (
    _API_BASE,
    _ORIGIN_OK,
    _auth_headers,
    _client,
    _test_settings,
)
from backend.tests.unit.test_voice_loop import SpyASR, _manager
from backend.voice.events import VoiceEvent
from backend.voice.loop import VoiceLoop

_PORT = 8765


def _frame_20ms(*, loud: bool = False) -> bytes:
    n = 320
    value = 9000 if loud else 0
    return struct.pack(f"<{n}h", *([value] * n))


def _ws_headers(
    *,
    host: str = f"127.0.0.1:{_PORT}",
    origin: str | None = _ORIGIN_OK,
) -> dict[str, str]:
    headers: dict[str, str] = {"Host": host}
    if origin is not None:
        headers["Origin"] = origin
    return headers


def _ws_subprotocols(token: str) -> list[str]:
    return ["coach.v1", f"coach.token.{token}"]


def _voice_settings(tmp_path: Path) -> Settings:
    return load_settings().model_copy(
        update={
            "data_dir": tmp_path,
            "offline_guard": False,
            "turn_policy": TurnPolicySettings(
                default_handsfree=False,
                min_utterance_ms=400,
                max_utterance_ms=30_000,
                preroll_ms=300,
            ),
        }
    )


def _install_fake_factory(
    app: Any,
    *,
    tmp_path: Path,
    vad: FakeVAD | None = None,
    asr: SpyASR | None = None,
    manager: Any | None = None,
) -> tuple[FakeVAD, SpyASR]:
    session_factory: sessionmaker[Session] = app.state.db
    vad = vad or FakeVAD(min_segment_ms=400)
    asr = asr or SpyASR(session_factory=session_factory, data_dir=tmp_path)
    asr.session_factory = session_factory
    asr.data_dir = tmp_path
    mgr = manager or _manager(vad, asr)
    settings = app.state.settings

    def factory(
        session_id: int,
        emit: Callable[[VoiceEvent], Any],
        _emit_audio: Any = None,
        **_: Any,
    ) -> VoiceLoop:
        return VoiceLoop(
            session_id,
            session_factory=session_factory,
            model_manager=mgr,
            audio_store=AudioStore(tmp_path),
            settings=settings,
            emit=emit,
            reply=None,
            clock=app.state.clock,
        )

    app.state.voice_loop_factory = factory
    return vad, asr


def _install_conversation_factory(
    app: Any,
    *,
    tmp_path: Path,
    llm: ScriptedFakeLLM | None = None,
    tts: FakeTTS | None = None,
) -> tuple[FakeVAD, SpyASR, ScriptedFakeLLM]:
    session_factory: sessionmaker[Session] = app.state.db
    vad = FakeVAD(min_segment_ms=400)
    asr = SpyASR(session_factory=session_factory, data_dir=tmp_path)
    asr.session_factory = session_factory
    asr.data_dir = tmp_path
    llm = llm or ScriptedFakeLLM()
    tts = tts or FakeTTS()
    mgr = _manager(vad, asr, llm=llm, tts=tts)
    settings = app.state.settings
    clock = app.state.clock

    def factory(
        session_id: int,
        emit: Callable[[VoiceEvent], Any],
        emit_audio: Any,
        **_: Any,
    ) -> VoiceLoop:
        conv_engine = ConversationEngine(
            session_id,
            session_factory=session_factory,
            model_manager=mgr,
            settings=settings,
            emit=emit,
            emit_audio=emit_audio,
            clock=clock,
        )
        return VoiceLoop(
            session_id,
            session_factory=session_factory,
            model_manager=mgr,
            audio_store=AudioStore(tmp_path),
            settings=settings,
            emit=emit,
            reply=conv_engine.reply,
            on_start=conv_engine.start,
            on_close=conv_engine.close,
            clock=clock,
        )

    app.state.voice_loop_factory = factory
    return vad, asr, llm


def _until_listening(ws: Any, *, timeout: float = 15.0) -> list[dict[str, Any] | str]:
    frames: list[dict[str, Any] | str] = []
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        msg = ws.receive_json()
        frames.append(msg)
        if msg.get("t") == "audio":
            data = ws.receive_bytes()
            frames.append("bytes")
            assert data
        if msg.get("t") == "state" and msg.get("v") == "listening":
            return frames
    raise AssertionError(f"timed out waiting for listening; saw {frames!r}")


def _turn_until_listening(ws: Any, *, timeout: float = 12.0) -> list[dict[str, Any] | str]:
    frames: list[dict[str, Any] | str] = []
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        msg = ws.receive_json()
        frames.append(msg)
        if msg.get("t") == "audio":
            pcm = ws.receive_bytes()
            frames.append("bytes")
            assert pcm
        if msg.get("t") == "state" and msg.get("v") == "listening":
            return frames
    raise AssertionError(f"turn did not finish; frames={frames!r}")


def _create_session(client: TestClient, token: str) -> int:
    resp = client.post(
        "/api/sessions",
        headers=_auth_headers(token),
        json={"mode": "conversation", "scenario": "cafe"},
    )
    assert resp.status_code == 201
    return int(resp.json()["id"])


def _recv_json(ws: Any, *, timeout: float = 5.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        data = ws.receive_json()
        return data
    raise AssertionError("timed out waiting for ws json")


def _drain_until(
    ws: Any,
    predicate: Callable[[dict[str, Any]], bool],
    *,
    timeout: float = 8.0,
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        msg = ws.receive_json()
        out.append(msg)
        if predicate(msg):
            return out
    raise AssertionError(f"timed out; frames={out!r}")


def _ptt_turn(ws: Any) -> list[dict[str, Any]]:
    ws.send_json({"t": "ptt", "on": True})
    for _ in range(25):
        ws.send_bytes(_frame_20ms(loud=True))
    ws.send_json({"t": "ptt", "on": False})
    return _drain_until(ws, lambda m: m.get("t") == "state" and m.get("v") == "listening")


def _expect_ws_upgrade_rejected(client: TestClient, path: str, **connect_kw: Any) -> None:
    with (
        pytest.raises(WebSocketDisconnect) as exc_info,
        client.websocket_connect(path, **connect_kw),
    ):
        pass
    assert exc_info.value.code == 1008


def test_ws_reject_bad_host(tmp_path: Path) -> None:
    settings = _voice_settings(tmp_path)
    app = create_app(settings)
    token = app.state.api_token
    with TestClient(app, base_url=_API_BASE) as client:
        sid = _create_session(client, token)
        _expect_ws_upgrade_rejected(
            client,
            f"/ws/session/{sid}",
            headers=_ws_headers(host="evil.test:8765"),
            subprotocols=_ws_subprotocols(token),
        )
        assert not user_is_live_sync(client.app.state.db_engine, int(client.app.state.user_id))


def test_ws_reject_bad_origin(tmp_path: Path) -> None:
    settings = _voice_settings(tmp_path)
    app = create_app(settings)
    token = app.state.api_token
    with TestClient(app, base_url=_API_BASE) as client:
        sid = _create_session(client, token)
        _expect_ws_upgrade_rejected(
            client,
            f"/ws/session/{sid}",
            headers=_ws_headers(origin="http://evil:8765"),
            subprotocols=_ws_subprotocols(token),
        )


def test_ws_reject_missing_token_subprotocol(tmp_path: Path) -> None:
    settings = _voice_settings(tmp_path)
    app = create_app(settings)
    token = app.state.api_token
    with TestClient(app, base_url=_API_BASE) as client:
        sid = _create_session(client, token)
        _expect_ws_upgrade_rejected(
            client,
            f"/ws/session/{sid}",
            headers=_ws_headers(),
            subprotocols=["coach.v1"],
        )
        assert not user_is_live_sync(client.app.state.db_engine, int(client.app.state.user_id))


def test_ws_reject_wrong_token(tmp_path: Path) -> None:
    settings = _voice_settings(tmp_path)
    app = create_app(settings)
    token = app.state.api_token
    with TestClient(app, base_url=_API_BASE) as client:
        sid = _create_session(client, token)
        _expect_ws_upgrade_rejected(
            client,
            f"/ws/session/{sid}",
            headers=_ws_headers(),
            subprotocols=["coach.v1", "coach.token.wrong"],
        )


def test_ws_reject_without_coach_v1(tmp_path: Path) -> None:
    settings = _voice_settings(tmp_path)
    app = create_app(settings)
    token = app.state.api_token
    with TestClient(app, base_url=_API_BASE) as client:
        sid = _create_session(client, token)
        _expect_ws_upgrade_rejected(
            client,
            f"/ws/session/{sid}",
            headers=_ws_headers(),
            subprotocols=[f"coach.token.{token}"],
        )


def test_ws_accept_origin_variants_and_subprotocol(tmp_path: Path) -> None:
    settings = _voice_settings(tmp_path)
    app = create_app(settings)
    token = app.state.api_token
    with TestClient(app, base_url=_API_BASE) as client:
        _install_fake_factory(client.app, tmp_path=tmp_path)
        sid = _create_session(client, token)
        with client.websocket_connect(
            f"/ws/session/{sid}",
            headers=_ws_headers(origin=None),
            subprotocols=_ws_subprotocols(token),
        ) as ws:
            assert ws.accepted_subprotocol == "coach.v1"
            first = _recv_json(ws)
            assert first == {"t": "state", "v": "listening"}
        with client.websocket_connect(
            f"/ws/session/{sid}",
            headers=_ws_headers(origin="http://localhost:8765"),
            subprotocols=_ws_subprotocols(token),
        ) as ws:
            assert ws.accepted_subprotocol == "coach.v1"
            assert _recv_json(ws)["v"] == "listening"


def test_ws_ptt_audio_turn_sequence(tmp_path: Path) -> None:
    settings = _voice_settings(tmp_path)
    app = create_app(settings)
    token = app.state.api_token
    with TestClient(app, base_url=_API_BASE) as client:
        _vad, asr = _install_fake_factory(client.app, tmp_path=tmp_path)
        sid = _create_session(client, token)
        with client.websocket_connect(
            f"/ws/session/{sid}",
            headers=_ws_headers(),
            subprotocols=_ws_subprotocols(token),
        ) as ws:
            assert _recv_json(ws)["v"] == "listening"
            frames = _ptt_turn(ws)
            states = [m["v"] for m in frames if m.get("t") == "state"]
            assert "transcribing" in states
            assert "thinking" in states
            assert frames[-1]["v"] == "listening"
            asr_msg = next(m for m in frames if m.get("t") == "asr")
            assert asr_msg["final"] is True
            assert asr_msg["text"] == "hello there"
        assert asr.saw_wav_before_call


def test_ws_typed_text_asr_frame(tmp_path: Path) -> None:
    settings = _voice_settings(tmp_path)
    app = create_app(settings)
    token = app.state.api_token
    with TestClient(app, base_url=_API_BASE) as client:
        _install_fake_factory(client.app, tmp_path=tmp_path)
        sid = _create_session(client, token)
        with client.websocket_connect(
            f"/ws/session/{sid}",
            headers=_ws_headers(),
            subprotocols=_ws_subprotocols(token),
        ) as ws:
            _recv_json(ws)
            ws.send_json({"t": "text", "text": "typed hello"})
            frames = _drain_until(
                ws,
                lambda m: m.get("t") == "state" and m.get("v") == "listening",
            )
            asr_msg = next(m for m in frames if m.get("t") == "asr")
            assert asr_msg["text"] == "typed hello"


def test_ws_bad_message_keeps_socket(tmp_path: Path) -> None:
    settings = _voice_settings(tmp_path)
    app = create_app(settings)
    token = app.state.api_token
    with TestClient(app, base_url=_API_BASE) as client:
        _install_fake_factory(client.app, tmp_path=tmp_path)
        sid = _create_session(client, token)
        with client.websocket_connect(
            f"/ws/session/{sid}",
            headers=_ws_headers(),
            subprotocols=_ws_subprotocols(token),
        ) as ws:
            _recv_json(ws)
            ws.send_text("not-json")
            err = _recv_json(ws)
            assert err["code"] == "BAD_MESSAGE"
            ws.send_json({"t": "bogus"})
            err2 = _recv_json(ws)
            assert err2["code"] == "BAD_MESSAGE"
            ws.send_json({"t": "text", "text": "ok", "extra": 1})
            err3 = _recv_json(ws)
            assert err3["code"] == "BAD_MESSAGE"
            ws.send_json({"t": "text", "text": "still works"})
            _drain_until(ws, lambda m: m.get("t") == "asr")


def test_ws_session_busy_second_socket(tmp_path: Path) -> None:
    settings = _voice_settings(tmp_path)
    app = create_app(settings)
    token = app.state.api_token
    with TestClient(app, base_url=_API_BASE) as client:
        _install_fake_factory(client.app, tmp_path=tmp_path)
        sid = _create_session(client, token)
        with client.websocket_connect(
            f"/ws/session/{sid}",
            headers=_ws_headers(),
            subprotocols=_ws_subprotocols(token),
        ) as ws1:
            _recv_json(ws1)
            with client.websocket_connect(
                f"/ws/session/{sid}",
                headers=_ws_headers(),
                subprotocols=_ws_subprotocols(token),
            ) as ws2:
                err = _recv_json(ws2)
                assert err == {
                    "t": "error",
                    "code": "SESSION_BUSY",
                    "message": "another live session is connected",
                }


def test_ws_unknown_session_4404(tmp_path: Path) -> None:
    settings = _voice_settings(tmp_path)
    app = create_app(settings)
    token = app.state.api_token
    with TestClient(app, base_url=_API_BASE) as client:
        _install_fake_factory(client.app, tmp_path=tmp_path)
        with client.websocket_connect(
            "/ws/session/424242",
            headers=_ws_headers(),
            subprotocols=_ws_subprotocols(token),
        ) as ws:
            err = _recv_json(ws)
            assert err["code"] == "NOT_FOUND"
            with pytest.raises(WebSocketDisconnect):
                ws.receive_json()


def test_ws_non_active_session_4409(tmp_path: Path) -> None:
    settings = _voice_settings(tmp_path)
    app = create_app(settings)
    token = app.state.api_token
    with TestClient(app, base_url=_API_BASE) as client:
        _install_fake_factory(client.app, tmp_path=tmp_path)
        factory = client.app.state.db
        with factory() as db:
            row = SessionRow(mode="conversation", status="ended")
            db.add(row)
            db.commit()
            db.refresh(row)
            sid = int(row.id)
        with client.websocket_connect(
            f"/ws/session/{sid}",
            headers=_ws_headers(),
            subprotocols=_ws_subprotocols(token),
        ) as ws:
            err = _recv_json(ws)
            assert err["code"] == "CONFLICT"


def test_ws_model_unavailable_releases_handles(tmp_path: Path) -> None:
    settings = _voice_settings(tmp_path)
    app = create_app(settings)
    token = app.state.api_token
    with TestClient(app, base_url=_API_BASE) as client:
        vad = FakeVAD(min_segment_ms=400)
        asr = SpyASR(session_factory=client.app.state.db, data_dir=tmp_path)
        mgr = _manager(vad, asr)

        async def fail_acquire(role: str) -> Any:
            raise ModelUnavailable("down")

        mgr.acquire = fail_acquire  # type: ignore[method-assign]
        _install_fake_factory(client.app, tmp_path=tmp_path, manager=mgr)
        sid = _create_session(client, token)
        with client.websocket_connect(
            f"/ws/session/{sid}",
            headers=_ws_headers(),
            subprotocols=_ws_subprotocols(token),
        ) as ws:
            err = _recv_json(ws)
            assert err["code"] == "MODEL_UNAVAILABLE"
        assert mgr.health()["roles"]["vad"]["refcount"] == 0
        assert mgr.health()["roles"]["asr_a"]["refcount"] == 0


def test_ws_end_persists_and_analysis_progress(tmp_path: Path) -> None:
    settings = _voice_settings(tmp_path)
    app = create_app(settings)
    token = app.state.api_token
    with TestClient(app, base_url=_API_BASE) as client:
        _install_fake_factory(client.app, tmp_path=tmp_path)
        sid = _create_session(client, token)
        with client.websocket_connect(
            f"/ws/session/{sid}",
            headers=_ws_headers(),
            subprotocols=_ws_subprotocols(token),
        ) as ws:
            _recv_json(ws)
            _ptt_turn(ws)
            ws.send_json({"t": "end"})
            progress_frames: list[dict[str, Any]] = []
            deadline = time.monotonic() + 30.0
            while time.monotonic() < deadline:
                msg = ws.receive_json()
                if msg.get("t") == "analysis":
                    progress_frames.append(msg)
                    if msg.get("progress") == 1.0:
                        break
            assert progress_frames
            assert progress_frames[-1]["progress"] == 1.0
        row = client.get(f"/api/sessions/{sid}", headers=_auth_headers(token)).json()
        assert row["status"] == "analyzed"
        factory = client.app.state.db
        with factory() as db:
            turns = db.scalars(select(Turn).where(Turn.session_id == sid)).all()
        assert turns
        assert not user_is_live_sync(client.app.state.db_engine, int(client.app.state.user_id))


def test_ws_disconnect_mid_turn_keeps_session_active(tmp_path: Path) -> None:
    settings = _voice_settings(tmp_path)
    app = create_app(settings)
    token = app.state.api_token
    with TestClient(app, base_url=_API_BASE) as client:
        _install_fake_factory(client.app, tmp_path=tmp_path)
        sid = _create_session(client, token)
        with client.websocket_connect(
            f"/ws/session/{sid}",
            headers=_ws_headers(),
            subprotocols=_ws_subprotocols(token),
        ) as ws:
            _recv_json(ws)
            ws.send_json({"t": "ptt", "on": True})
            for _ in range(25):
                ws.send_bytes(_frame_20ms(loud=True))
            ws.send_json({"t": "ptt", "on": False})
            _drain_until(
                ws,
                lambda m: m.get("t") == "state" and m.get("v") == "transcribing",
                timeout=3.0,
            )
            ws.close(1000)
        deadline = time.monotonic() + 8.0
        turn = None
        audio_path = ""
        slot_clear_deadline = time.monotonic() + 8.0
        while time.monotonic() < deadline:
            factory = client.app.state.db
            with factory() as db:
                turn = db.scalars(select(Turn).where(Turn.session_id == sid)).first()
            if turn is not None and turn.audio_path:
                audio_path = turn.audio_path
                break
            time.sleep(0.02)
        assert turn is not None and audio_path
        assert (tmp_path / audio_path).is_file()
        while time.monotonic() < slot_clear_deadline:
            if not user_is_live_sync(client.app.state.db_engine, int(client.app.state.user_id)):
                break
            client.get("/api/health")
            time.sleep(0.02)
        with client.app.state.db() as db:
            row = db.get(SessionRow, sid)
            assert row is not None
            assert row.status == "active"
        assert not user_is_live_sync(client.app.state.db_engine, int(client.app.state.user_id))


def test_ws_conversation_greeting_and_three_turns(tmp_path: Path) -> None:
    settings = _voice_settings(tmp_path)
    app = create_app(settings)
    token = app.state.api_token
    with TestClient(app, base_url=_API_BASE) as client:
        _install_conversation_factory(client.app, tmp_path=tmp_path)
        sid = _create_session(client, token)
        with client.websocket_connect(
            f"/ws/session/{sid}",
            headers=_ws_headers(),
            subprotocols=_ws_subprotocols(token),
        ) as ws:
            greet = _until_listening(ws)
            assert any(m.get("t") == "coach" for m in greet if isinstance(m, dict))
            assert any(m.get("t") == "coach_done" for m in greet if isinstance(m, dict))
            assert any(m.get("t") == "metrics" for m in greet if isinstance(m, dict))
            assert "bytes" in greet
            ws.send_json({"t": "text", "text": "typed one"})
            t1 = _turn_until_listening(ws)
            assert any(m.get("t") == "asr" for m in t1 if isinstance(m, dict))
            assert any(m.get("v") == "thinking" for m in t1 if isinstance(m, dict))
            assert any(m.get("t") == "coach" for m in t1 if isinstance(m, dict))
            assert "bytes" in t1
            ws.send_json({"t": "ptt", "on": True})
            for _ in range(25):
                ws.send_bytes(_frame_20ms(loud=True))
            ws.send_json({"t": "ptt", "on": False})
            t2 = _turn_until_listening(ws)
            assert any(m.get("t") == "metrics" for m in t2 if isinstance(m, dict))
            ws.send_json({"t": "text", "text": "typed three"})
            t3 = _turn_until_listening(ws)
            assert any(m.get("t") == "coach_done" for m in t3 if isinstance(m, dict))
            ws.send_json({"t": "end"})
            deadline = time.monotonic() + 30.0
            while time.monotonic() < deadline:
                msg = ws.receive_json()
                if msg.get("t") == "analysis" and msg.get("progress") == 1.0:
                    break
        factory = client.app.state.db
        with factory() as db:
            turns = db.scalars(
                select(Turn).where(Turn.session_id == sid).order_by(Turn.idx.asc())
            ).all()
        assert len(turns) == 7
        speakers = [t.speaker for t in turns]
        assert speakers == [
            "coach",
            "learner",
            "coach",
            "learner",
            "coach",
            "learner",
            "coach",
        ]
        assert [t.idx for t in turns] == list(range(7))


def test_rest_security_still_green() -> None:
    with _client(_test_settings(offline_guard=False))[0] as client:
        assert client.get("/api/health").status_code == 200
