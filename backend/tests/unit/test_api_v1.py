from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker
from starlette.websockets import WebSocketDisconnect

from backend.main import create_app
from backend.storage.models import Turn
from backend.tests.unit.test_api_rest import (
    _API_BASE,
    _auth_headers,
    _client,
    _test_settings,
)
from backend.tests.unit.test_api_ws import (
    _install_fake_factory,
    _recv_json,
    _voice_settings,
    _ws_headers,
    _ws_subprotocols,
)

_REPO = Path(__file__).resolve().parents[3]
_OPENAPI_SNAPSHOT = _REPO / "contracts" / "openapi.v1.json"
_WS_SNAPSHOT = _REPO / "contracts" / "ws.v1.json"
_GEN_SCRIPT = _REPO / "scripts" / "gen_api_clients.py"
_TS_CLIENT = _REPO / "clients" / "ts" / "api_v1.ts"
_DART_CLIENT = _REPO / "clients" / "dart" / "api_v1.dart"


def _v1_headers(token: str) -> dict[str, str]:
    return _auth_headers(token)


def test_v1_health_and_meta_no_token() -> None:
    with _client(_test_settings(offline_guard=False))[0] as client:
        health = client.get("/api/v1/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"
        meta = client.get("/api/v1/meta")
        assert meta.status_code == 200
        body = meta.json()
        assert body["protocol"] == 1
        assert body["min_client_version"] == "1.0.0"
        assert body["audio_in"] == ["pcm16_16k"]
        assert body["audio_out"] == ["pcm16_24k"]
        assert body["voices"] == ["af_sarah"]
        assert body["features"] == {"practice": False, "pronunciation": False}


def test_unversioned_session_relative_ws_url() -> None:
    with _client(_test_settings(offline_guard=False))[0] as client, client as c:
        token = c.app.state.api_token
        resp = c.post(
            "/api/sessions",
            headers=_auth_headers(token),
            json={"mode": "conversation"},
        )
        assert resp.status_code == 201
        ws_url = resp.json()["ws_url"]
        assert ws_url.startswith("/ws/session/")
        assert "://" not in ws_url


def test_v1_session_absolute_ws_url() -> None:
    with _client(_test_settings(offline_guard=False))[0] as client, client as c:
        token = c.app.state.api_token
        resp = c.post(
            "/api/v1/sessions",
            headers=_v1_headers(token),
            json={"mode": "conversation"},
        )
        assert resp.status_code == 201
        ws_url = resp.json()["ws_url"]
        assert ws_url.startswith("ws://127.0.0.1:8765/ws/v1/session/")


def test_v1_idempotency_replay_create() -> None:
    settings = _test_settings(offline_guard=False)
    app = create_app(settings)
    token = app.state.api_token
    with TestClient(app, base_url=_API_BASE) as client:
        headers = {**_v1_headers(token), "Idempotency-Key": "create-once"}
        body = {"mode": "conversation", "scenario": "cafe"}
        first = client.post("/api/v1/sessions", headers=headers, json=body)
        second = client.post("/api/v1/sessions", headers=headers, json=body)
        assert first.status_code == 201
        assert second.status_code == 201
        assert first.json() == second.json()
        third = client.get("/api/v1/sessions", headers=_v1_headers(token))
        assert len(third.json()["sessions"]) == 1


def test_v1_idempotency_conflict_body() -> None:
    with _client(_test_settings(offline_guard=False))[0] as client, client as c:
        token = c.app.state.api_token
        headers = {**_v1_headers(token), "Idempotency-Key": "same-key"}
        first = c.post(
            "/api/v1/sessions",
            headers=headers,
            json={"mode": "conversation", "scenario": "a"},
        )
        assert first.status_code == 201
        conflict = c.post(
            "/api/v1/sessions",
            headers=headers,
            json={"mode": "conversation", "scenario": "b"},
        )
        assert conflict.status_code == 409
        assert conflict.json()["error"]["code"] == "CONFLICT"


def _hello_json(**kwargs: Any) -> dict[str, Any]:
    base = {
        "t": "hello",
        "v": 1,
        "audio_in": "pcm16_16k",
        "audio_out": ["pcm16_24k"],
        "resume_after": None,
    }
    base.update(kwargs)
    return base


def test_v1_hello_ok_pcm16_24k(tmp_path: Path) -> None:
    settings = _voice_settings(tmp_path)
    app = create_app(settings)
    token = app.state.api_token
    with TestClient(app, base_url=_API_BASE) as client:
        sid = int(
            client.post(
                "/api/v1/sessions",
                headers=_v1_headers(token),
                json={"mode": "conversation"},
            ).json()["id"]
        )
        with client.websocket_connect(
            f"/ws/v1/session/{sid}",
            headers=_ws_headers(),
            subprotocols=_ws_subprotocols(token),
        ) as ws:
            ws.send_json(_hello_json())
            hello_ok = _recv_json(ws)
            assert hello_ok["t"] == "hello_ok"
            assert hello_ok["audio_out"] == "pcm16_24k"
            assert "session_state" in hello_ok


def test_v1_opus_only_closes_1003(tmp_path: Path) -> None:
    settings = _voice_settings(tmp_path)
    app = create_app(settings)
    token = app.state.api_token
    with TestClient(app, base_url=_API_BASE) as client:
        sid = int(
            client.post(
                "/api/v1/sessions",
                headers=_v1_headers(token),
                json={"mode": "conversation"},
            ).json()["id"]
        )
        with client.websocket_connect(
            f"/ws/v1/session/{sid}",
            headers=_ws_headers(),
            subprotocols=_ws_subprotocols(token),
        ) as ws:
            ws.send_json(_hello_json(audio_out=["opus"]))
            err = _recv_json(ws)
            assert err["t"] == "error"
            assert err["code"] == "UNSUPPORTED_CODEC"
            closed = ws.receive()
            assert closed.get("type") in ("websocket.disconnect", "websocket.close")
            assert closed.get("code") == 1003


def test_v1_resume_after_replays_coach_text_only(tmp_path: Path) -> None:
    settings = _voice_settings(tmp_path)
    app = create_app(settings)
    token = app.state.api_token
    with TestClient(app, base_url=_API_BASE) as client:
        sid = int(
            client.post(
                "/api/v1/sessions",
                headers=_v1_headers(token),
                json={"mode": "conversation"},
            ).json()["id"]
        )
        session_factory: sessionmaker[Session] = client.app.state.db
        with session_factory() as db:
            db.add(
                Turn(
                    session_id=sid,
                    idx=0,
                    speaker="coach",
                    text_display="Hello there",
                )
            )
            db.add(
                Turn(
                    session_id=sid,
                    idx=2,
                    speaker="coach",
                    text_display="Second coach line",
                )
            )
            db.commit()

        with client.websocket_connect(
            f"/ws/v1/session/{sid}",
            headers=_ws_headers(),
            subprotocols=_ws_subprotocols(token),
        ) as ws:
            ws.send_json(_hello_json(resume_after=0))
            frames: list[dict[str, Any]] = []
            while True:
                msg = _recv_json(ws)
                frames.append(msg)
                if msg.get("t") == "hello_ok":
                    break
            coach_frames = [m for m in frames if m.get("t") in ("coach", "coach_done", "audio")]
            assert coach_frames == [
                {"t": "coach", "delta": "Second coach line", "turn": 2},
                {"t": "coach_done", "turn": 2},
            ]


def test_local_offline_ws_token_and_host(tmp_path: Path) -> None:
    settings = _voice_settings(tmp_path)
    app = create_app(settings)
    token = app.state.api_token
    with TestClient(app, base_url=_API_BASE) as client:
        _install_fake_factory(client.app, tmp_path=tmp_path)
        sid = int(
            client.post(
                "/api/sessions",
                headers=_auth_headers(token),
                json={"mode": "conversation"},
            ).json()["id"]
        )
        with client.websocket_connect(
            f"/ws/session/{sid}",
            headers=_ws_headers(origin=None),
            subprotocols=_ws_subprotocols(token),
        ) as ws:
            assert ws.accepted_subprotocol == "coach.v1"
        with pytest.raises(WebSocketDisconnect) as exc_info, client.websocket_connect(
            f"/ws/session/{sid}",
            headers=_ws_headers(host="evil.test:8765"),
            subprotocols=_ws_subprotocols(token),
        ):
            pass
        assert exc_info.value.code == 1008


def test_openapi_snapshot_matches_app() -> None:
    app = create_app(_test_settings(offline_guard=False))
    live = json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"
    assert _OPENAPI_SNAPSHOT.is_file(), "run openapi export to create contracts/openapi.v1.json"
    expected = _OPENAPI_SNAPSHOT.read_text(encoding="utf-8")
    assert live == expected


def test_ws_contract_snapshot_exists() -> None:
    assert _WS_SNAPSHOT.is_file()
    doc = json.loads(_WS_SNAPSHOT.read_text(encoding="utf-8"))
    assert doc["protocol"] == 1
    assert "hello" in doc["client_frames"]
    assert "hello_ok" in doc["server_frames"]
    assert doc["binary_audio_header"]["codec_pcm16_24k"] == 1


def test_generated_clients_match_openapi() -> None:
    ts_before = _TS_CLIENT.read_text(encoding="utf-8")
    dart_before = _DART_CLIENT.read_text(encoding="utf-8")
    subprocess.run([sys.executable, str(_GEN_SCRIPT)], check=True, cwd=_REPO)
    assert _TS_CLIENT.read_text(encoding="utf-8") == ts_before
    assert _DART_CLIENT.read_text(encoding="utf-8") == dart_before
    assert "/api/v1/meta" in ts_before
    assert "/api/v1/meta" in dart_before


def test_no_api_meta_on_unversioned() -> None:
    with _client(_test_settings(offline_guard=False))[0] as client:
        resp = client.get("/api/meta")
        assert resp.status_code == 404