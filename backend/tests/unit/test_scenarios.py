from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.analysis.review import load_review_categories, load_review_prompts, run_review_stage
from backend.analysis.scenario_goals import (
    quote_matches_learner_turn,
    resolve_scenario_goals,
)
from backend.conversation.brief import (
    CoachConversationPrompt,
    ProfileSnapshot,
    build_brief,
)
from backend.conversation.engine import ConversationEngine
from backend.conversation.persist import load_session_context
from backend.conversation.scenarios import (
    clear_scenario_catalog_cache,
    load_scenario_catalog,
    lookup_scenario,
    scenario_brief_line,
)
from backend.core.clock import FixedClock
from backend.core.config import load_settings
from backend.core.errors import ConfigError
from backend.main import create_app
from backend.models_mgr.manager import ModelManager
from backend.models_mgr.registry import ModelRegistry, RoleName
from backend.providers.fakes import FakeLLM, FakeTTS, FakeVAD
from backend.storage.db import create_engine_for_settings, run_migrations
from backend.storage.models import Observation, ScenarioResult, Turn
from backend.storage.models import Session as SessionRow
from backend.tests.unit.manager_yaml_stub import stub_manager_yaml_config
from backend.tests.unit.test_api_rest import _API_BASE, _auth_headers, _test_settings
from backend.tests.unit.test_grammar_stages import _manager_with_gec_llm
from backend.tests.unit.test_voice_loop import SpyASR
from backend.voice.events import VoiceEvent

_API = _API_BASE


def _prompt() -> CoachConversationPrompt:
    return CoachConversationPrompt(
        version="conv.v1",
        role="Role text here.",
        style="warm",
        greeting="Hi {name}!",
        greeting_no_name="Hi!",
    )


def test_catalog_loads_five_scenarios() -> None:
    clear_scenario_catalog_cache()
    catalog = load_scenario_catalog()
    assert len(catalog) == 5
    assert set(catalog) == {
        "scn.interview",
        "scn.meeting",
        "scn.small_talk",
        "scn.phone",
        "scn.presentation_qa",
    }


def test_each_shipped_scenario_line_at_most_40_tokens() -> None:
    clear_scenario_catalog_cache()
    for sid, pack in load_scenario_catalog().items():
        for level in ("easier", "default", "harder"):
            line = scenario_brief_line(pack, level)
            est = len(line) // 4
            assert est <= 40, f"{sid} {level} est={est} line={line!r}"


def test_fixture_41_token_scenario_line_raises_config_error(tmp_path: Path) -> None:
    steer = "x" * 164
    assert len(f"SCENARIO: T. {steer}") // 4 >= 41
    d = tmp_path / "scenarios"
    d.mkdir()
    base = {
        "title": "T",
        "reviewed_by_owner": False,
        "steer": steer,
        "goals": [{"id": "g1", "text": "G"}],
        "level_steers": {"easier": steer, "default": steer, "harder": steer},
    }
    for sid in (
        "scn.interview",
        "scn.meeting",
        "scn.small_talk",
        "scn.phone",
        "scn.presentation_qa",
    ):
        doc = {"id": sid, **base}
        (d / f"{sid}.yaml").write_text(yaml.dump(doc), encoding="utf-8")
    with pytest.raises(ConfigError):
        load_scenario_catalog(d)


def test_quote_checker_cases() -> None:
    four = "one two three four"
    three = "one two three"
    assert quote_matches_learner_turn("two three", [four]) is True
    assert quote_matches_learner_turn("two three", [three]) is False
    assert quote_matches_learner_turn("missing", [four]) is False
    assert quote_matches_learner_turn("", [four]) is False
    assert quote_matches_learner_turn("two", [four]) is True


def test_resolve_ignores_unknown_goal_ids() -> None:
    rows = resolve_scenario_goals(
        ["a", "b"],
        [{"id": "a", "quote": "one two three four"}, {"id": "zzz", "quote": "nope"}],
        ["one two three four"],
    )
    assert rows[0]["met"] is True
    assert rows[1]["met"] is False


def test_api_scenario_id_validation() -> None:
    app = create_app(_test_settings(offline_guard=False))
    token = app.state.api_token
    with TestClient(app, base_url=_API) as client:
        h = _auth_headers(token)
        ok = client.post(
            "/api/sessions",
            headers=h,
            json={"mode": "conversation", "scenario_id": "scn.meeting"},
        )
        assert ok.status_code == 201
        sid = ok.json()["id"]
        row = client.get(f"/api/sessions/{sid}", headers=h).json()
        assert row["scenario_id"] == "scn.meeting"
        assert row["scenario"] is None
        assert row["topic_id"] is None
        client.post(f"/api/sessions/{sid}/end", headers=h)

        free = client.post(
            "/api/sessions",
            headers=h,
            json={"mode": "conversation"},
        )
        assert free.status_code == 201
        client.post(f"/api/sessions/{free.json()['id']}/end", headers=h)

        for body in (
            {"mode": "conversation", "scenario_id": "nope"},
            {"mode": "conversation", "scenario_id": "   "},
            {"mode": "conversation", "scenario_id": "scn.meeting", "topic_id": "food"},
            {"mode": "conversation", "scenario_id": "scn.meeting", "level": "extreme"},
            {"mode": "conversation", "level": "harder"},
            {"mode": "practice", "scenario_id": "scn.meeting"},
        ):
            bad = client.post("/api/sessions", headers=h, json=body)
            assert bad.status_code == 422
            assert bad.json()["error"]["code"] == "INVALID_SCENARIO"

        unreviewed = client.post(
            "/api/sessions",
            headers=h,
            json={"mode": "conversation", "scenario_id": "scn.interview"},
        )
        assert unreviewed.status_code == 201
        client.post(f"/api/sessions/{unreviewed.json()['id']}/end", headers=h)


def test_brief_scenario_line_order_and_level_harder() -> None:
    clear_scenario_catalog_cache()
    pack = lookup_scenario("scn.meeting")
    assert pack is not None
    profile = ProfileSnapshot(None, [], [], "B1", None)
    brief_default = build_brief(
        profile,
        [],
        {},
        _prompt(),
        scenario=pack,
        scenario_level="default",
    )
    lines = brief_default.text.split("\n")
    level_i = next(i for i, line in enumerate(lines) if line.startswith("LEVEL:"))
    assert lines[level_i + 1].startswith("SCENARIO:")
    assert "TOPIC:" not in brief_default.text
    assert pack.level_steers.default in brief_default.text

    brief_hard = build_brief(
        profile,
        [],
        {},
        _prompt(),
        scenario=pack,
        scenario_level="harder",
    )
    assert pack.level_steers.harder in brief_hard.text


def test_brief_tiny_cap_keeps_scenario_line() -> None:
    from backend.conversation.brief import FactSnapshot

    clear_scenario_catalog_cache()
    pack = lookup_scenario("scn.phone")
    assert pack is not None
    facts = [FactSnapshot(i, "k" * 60, "v" * 60, False) for i in range(15)]
    profile = ProfileSnapshot("Alex", ["cricket"], ["work"], "B1", None)
    brief = build_brief(
        profile,
        facts,
        {},
        _prompt(),
        scenario=pack,
        scenario_level="default",
        brief_token_cap=30,
    )
    assert "SCENARIO:" in brief.text
    lines = brief.text.split("\n")
    level_i = next(i for i, line in enumerate(lines) if line.startswith("LEVEL:"))
    assert lines[level_i + 1].startswith("SCENARIO:")


class _Ctx:
    job_id: int | None = None

    def is_cancelled(self) -> bool:
        return False

    def is_stopping(self) -> bool:
        return False


@pytest.fixture
def session_factory() -> sessionmaker[Session]:
    settings = load_settings()
    run_migrations(settings)
    engine = create_engine_for_settings(settings)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    yield factory
    engine.dispose()


class GoalsLLM(FakeLLM):
    def __init__(self, *, goals_reply: str | None = None, calls: list[str] | None = None):
        super().__init__()
        self.goals_reply = goals_reply
        self.calls = calls if calls is not None else []
        self.chat_count = 0

    async def chat(self, messages, *, schema=None, stream=False, options=None):
        self.chat_count += 1
        content = messages[0].content if messages else ""
        self.calls.append(content)
        if self.goals_reply is not None and "Learner turns" in content:
            return self.goals_reply
        return json.dumps({"summary": "You practiced well today."})


def _minimal_stages() -> dict[str, Any]:
    return {
        "stage1": {"turns": []},
        "stage3": {"turns": []},
        "stage4": {"gec": "skipped"},
        "stage6": {"findings": []},
        "stage7": {"metrics": {"words": 10, "learner_turns": 1, "longest_run": 5}},
        "stage8": {"new_words": []},
    }


def test_stage11_scenario_goals_elapsed_570_no_llm(session_factory: sessionmaker[Session]) -> None:
    from backend.learner.service import LearnerService

    settings = load_settings()
    clock = FixedClock(datetime(2026, 6, 10, 12, 9, 30, tzinfo=UTC))
    llm = GoalsLLM()
    mgr = _manager_with_gec_llm(llm, include_asr=False)
    learner = LearnerService(session_factory, clock=clock)
    with session_factory() as db:
        s = SessionRow(
            mode="conversation",
            status="analyzing",
            scenario_id="scn.meeting",
            started_at="2026-06-10T12:00:00Z",
            ended_at="2026-06-10T12:05:00Z",
        )
        db.add(s)
        db.commit()
        db.refresh(s)
        sid = int(s.id)

    stages = _minimal_stages()
    asyncio.run(
        run_review_stage(
            _Ctx(),
            session_factory=session_factory,
            model_manager=mgr,
            settings=settings,
            categories=load_review_categories(),
            prompts=load_review_prompts(),
            session_id=sid,
            clock=clock,
            learner=learner,
            job_started_at="2026-06-10T12:00:00Z",
            **stages,
        )
    )
    assert llm.chat_count <= 1
    with session_factory() as db:
        review = db.scalars(select(Observation).where(Observation.session_id == sid)).all()
        assert review == []


def test_stage11_retry_preserves_met_goal_no_second_goals_call(
    session_factory: sessionmaker[Session],
) -> None:
    from backend.learner.service import LearnerService

    settings = load_settings()
    clock = FixedClock(datetime(2026, 6, 10, 12, 2, tzinfo=UTC))
    calls: list[str] = []
    llm = GoalsLLM(
        goals_reply=json.dumps({"goals": [{"id": "point", "quote": "We shipped it today"}]}),
        calls=calls,
    )
    mgr = _manager_with_gec_llm(llm, include_asr=False)
    learner = LearnerService(session_factory, clock=clock)
    with session_factory() as db:
        s = SessionRow(
            mode="conversation",
            status="analyzing",
            scenario_id="scn.meeting",
            started_at="2026-06-10T12:00:00Z",
            ended_at="2026-06-10T12:05:00Z",
        )
        db.add(s)
        db.flush()
        sid = int(s.id)
        db.add(
            Turn(
                session_id=sid,
                idx=0,
                speaker="learner",
                text_display="We shipped it today for sure",
            )
        )
        db.commit()

    stages = _minimal_stages()
    kwargs = dict(
        session_factory=session_factory,
        model_manager=mgr,
        settings=settings,
        categories=load_review_categories(),
        prompts=load_review_prompts(),
        session_id=sid,
        clock=clock,
        learner=learner,
        job_started_at="2026-06-10T12:00:00Z",
        **stages,
    )
    asyncio.run(run_review_stage(_Ctx(), **kwargs))
    goals_calls_after_first = sum(1 for c in calls if "Learner turns" in c)
    assert goals_calls_after_first == 1
    asyncio.run(run_review_stage(_Ctx(), **kwargs))
    assert sum(1 for c in calls if "Learner turns" in c) == goals_calls_after_first
    with session_factory() as db:
        row = db.scalars(
            select(ScenarioResult).where(
                ScenarioResult.session_id == sid,
                ScenarioResult.goal_id == "point",
            )
        ).first()
        assert row is not None
        assert row.met == 1


def test_scenario_goals_module_has_no_text_live() -> None:
    from pathlib import Path

    text = Path("backend/analysis/scenario_goals.py").read_text(encoding="utf-8")
    assert "text_live" not in text


async def _noop_audio(_ev: object, _data: bytes) -> None:
    return None


def test_engine_starts_with_scenario_id(tmp_path: Path) -> None:
    async def _run() -> None:
        settings = load_settings().model_copy(update={"data_dir": tmp_path})
        run_migrations(settings)
        engine_db = create_engine_for_settings(settings)
        factory = sessionmaker(bind=engine_db, autoflush=False, autocommit=False)
        from backend.storage.local_user import ensure_local_user_and_profile

        clock = FixedClock(datetime(2026, 6, 1, tzinfo=UTC))
        with factory() as db:
            uid, _ = ensure_local_user_and_profile(db, clock)
            row = SessionRow(
                user_id=uid,
                mode="conversation",
                status="active",
                scenario_id="scn.small_talk",
                plan_json=json.dumps({"scenario_level": "default"}),
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            sid = int(row.id)

        events: list[VoiceEvent] = []

        async def _emit(ev: VoiceEvent) -> None:
            events.append(ev)

        from backend.providers.fakes import ScriptedFakeLLM

        llm = ScriptedFakeLLM()
        cfg = stub_manager_yaml_config()

        def create(role: RoleName) -> object:
            if role == "conversation_llm":
                return llm
            if role == "tts_coach":
                return FakeTTS()
            if role == "vad":
                return FakeVAD(min_segment_ms=400)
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
            clock=clock,
        )
        await eng.start()
        assert eng._brief is not None
        assert "SCENARIO: Social chat." in eng._brief.text
        ctx = await load_session_context(factory, sid)
        assert ctx.scenario_id == "scn.small_talk"
        await eng.close()

    asyncio.run(_run())