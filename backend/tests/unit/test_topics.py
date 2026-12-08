from __future__ import annotations

import asyncio
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from backend.conversation.engine import ConversationEngine
from backend.conversation.persist import load_session_context
from backend.conversation.topics import clear_topic_catalog_cache, load_topic_catalog, lookup_topic
from backend.core.config import load_settings
from backend.main import create_app
from backend.models_mgr.manager import ModelManager
from backend.models_mgr.registry import ModelRegistry, RoleName
from backend.providers.fakes import FakeTTS, FakeVAD, ScriptedFakeLLM
from backend.storage.db import create_engine_for_settings, run_migrations
from backend.storage.models import Session as SessionRow
from backend.tests.unit.manager_yaml_stub import stub_manager_yaml_config
from backend.tests.unit.test_api_rest import _API_BASE, _auth_headers, _test_settings
from backend.tests.unit.test_voice_loop import SpyASR
from backend.voice.events import VoiceEvent

_API = _API_BASE


async def _noop_audio(_ev: object, _data: bytes) -> None:
    return None


def test_catalog_loads_ten_unique_ids() -> None:
    clear_topic_catalog_cache()
    catalog = load_topic_catalog()
    assert catalog.version == 1
    ids = [p.id for p in catalog.packs]
    assert len(ids) == 10
    assert len(set(ids)) == 10


def test_lookup_known_and_unknown() -> None:
    clear_topic_catalog_cache()
    travel = lookup_topic("travel")
    assert travel is not None
    assert travel.title == "A trip"
    assert lookup_topic("not_a_pack") is None


def test_post_known_topic_stores_and_brief_has_topic_line(tmp_path: Path) -> None:
    async def _run() -> None:
        settings = load_settings().model_copy(update={"data_dir": tmp_path})
        run_migrations(settings)
        engine = create_engine_for_settings(settings)
        factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

        from datetime import UTC, datetime

        from backend.core.clock import FixedClock
        from backend.storage.local_user import ensure_local_user_and_profile

        with factory() as db:
            clock = FixedClock(datetime(2026, 6, 1, tzinfo=UTC))
            _uid, _profile = ensure_local_user_and_profile(db, clock)
            row = SessionRow(
                user_id=_uid,
                mode="conversation",
                status="active",
                topic_id="travel",
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            sid = int(row.id)

        events: list[VoiceEvent] = []

        async def _emit(ev: VoiceEvent) -> None:
            events.append(ev)

        llm = ScriptedFakeLLM()
        tts = FakeTTS()
        vad = FakeVAD(min_segment_ms=400)
        asr = SpyASR()
        cfg = stub_manager_yaml_config()

        def create(role: RoleName) -> object:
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
        mgr = ModelManager(registry=reg, initial_profile="live")
        eng = ConversationEngine(
            sid,
            session_factory=factory,
            model_manager=mgr,
            settings=settings,
            emit=_emit,
            emit_audio=_noop_audio,
            clock=FixedClock(datetime(2026, 6, 1, tzinfo=UTC)),
        )
        await eng.start()
        ctx = await load_session_context(factory, sid)
        assert ctx.topic_id == "travel"
        assert eng._brief is not None
        assert "TOPIC: A trip." in eng._brief.text
        await eng.close()

    asyncio.run(_run())


def test_api_topic_id_storage_and_validation() -> None:
    app = create_app(_test_settings(offline_guard=False))
    token = app.state.api_token

    with TestClient(app, base_url=_API) as client:
        h = _auth_headers(token)
        created = client.post(
            "/api/sessions",
            headers=h,
            json={"mode": "conversation", "topic_id": "food"},
        )
        assert created.status_code == 201
        sid = created.json()["id"]
        one = client.get(f"/api/sessions/{sid}", headers=h).json()
        assert one["topic_id"] == "food"
        client.post(f"/api/sessions/{sid}/end", headers=h)

        omitted = client.post(
            "/api/sessions",
            headers=h,
            json={"mode": "baseline"},
        )
        assert omitted.status_code == 201
        omit_id = omitted.json()["id"]
        assert client.get(f"/api/sessions/{omit_id}", headers=h).json()["topic_id"] is None
        client.post(f"/api/sessions/{omit_id}/end", headers=h)

        list_len_before_bad = len(client.get("/api/sessions", headers=h).json()["sessions"])

        bad = client.post(
            "/api/sessions",
            headers=h,
            json={"mode": "conversation", "topic_id": "no_such_topic"},
        )
        assert bad.status_code == 422
        assert bad.json()["error"]["code"] == "INVALID_TOPIC_ID"

        assert (
            len(client.get("/api/sessions", headers=h).json()["sessions"]) == list_len_before_bad
        )

        blank = client.post(
            "/api/sessions",
            headers=h,
            json={"mode": "conversation", "topic_id": "   "},
        )
        assert blank.status_code == 422

        null_body = client.post(
            "/api/sessions",
            headers=h,
            json={"mode": "conversation", "topic_id": None},
        )
        assert null_body.status_code == 201
        assert client.get(f"/api/sessions/{null_body.json()['id']}", headers=h).json()[
            "topic_id"
        ] is None