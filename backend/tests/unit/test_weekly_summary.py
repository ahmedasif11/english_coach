from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from backend.core.clock import Clock
from backend.core.config import load_settings
from backend.learner.concepts import load_concepts, sync_concepts
from backend.learner.service import LearnerService
from backend.main import create_app
from backend.planner.planner import utc_plan_date
from backend.storage.db import create_engine_for_settings, run_migrations
from backend.storage.models import (
    Concept,
    Job,
    LexiconEvent,
    LexiconItem,
    MasteryHistory,
    Observation,
    Profile,
    Recommendation,
    User,
    WeeklySummary,
)
from backend.storage.models import Session as SessionRow
from backend.tests.unit.test_api_rest import _API_BASE, _auth_headers
from backend.weekly import (
    build_weekly_facts,
    choose_prose,
    prose_numbers_allowed,
    template_prose,
    utc_monday,
    week_bounds,
)


class _AdvancingClock(Clock):
    def __init__(self, start: datetime) -> None:
        self._now = start

    def now(self) -> datetime:
        return self._now


@pytest.fixture
def weekly_stack(tmp_path, monkeypatch):
    repo = Path(__file__).resolve().parents[3]
    cfg_path = tmp_path / "app.yaml"
    app_yaml = (repo / "config" / "app.yaml").read_text(encoding="utf-8")
    cfg_path.write_text(app_yaml, encoding="utf-8")
    monkeypatch.setenv("ENGLISH_COACH_CONFIG", str(cfg_path))
    monkeypatch.setenv("ENGLISH_COACH_DATA_DIR", str(tmp_path / "data"))
    settings = load_settings(cfg_path)
    run_migrations(settings)
    engine = create_engine_for_settings(settings)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    clock = _AdvancingClock(datetime(2026, 1, 7, 15, 0, tzinfo=UTC))
    with factory() as db:
        sync_concepts(db, load_concepts())
        user = User(created_at=clock.now().isoformat().replace("+00:00", "Z"))
        db.add(user)
        db.flush()
        user_id = int(user.id)
        db.add(
            Profile(
                user_id=user_id,
                created_at=clock.now().isoformat().replace("+00:00", "Z"),
                available_min_per_day=30,
            ),
        )
        db.commit()
    learner = LearnerService(factory, clock, user_id=user_id)
    yield factory, clock, learner, user_id, settings
    engine.dispose()


_GRAM = "gram.verb.past_simple"


def _session(
    db,
    *,
    user_id: int,
    ended_at: str,
    words: int = 100,
    started_at: str | None = None,
) -> int:
    if started_at is None:
        end_dt = datetime.fromisoformat(ended_at.replace("Z", "+00:00"))
        start = (end_dt - timedelta(hours=1)).isoformat().replace("+00:00", "Z")
    else:
        start = started_at
    sess = SessionRow(
        user_id=user_id,
        mode="conversation",
        status="analyzed",
        started_at=start,
        ended_at=ended_at,
        metrics_json=json.dumps({"fluency": {"words": words}}, separators=(",", ":")),
    )
    db.add(sess)
    db.flush()
    return int(sess.id)


def test_utc_monday_and_bounds() -> None:
    assert utc_monday("2026-01-07") == "2026-01-05"
    start, end = week_bounds("2026-01-05")
    assert start.endswith("T00:00:00Z")
    assert end == "2026-01-12T00:00:00Z"


def test_prose_numbers_allow_integers_and_decimals() -> None:
    facts = {"minutes": 12.5, "sessions": 2, "words": 400}
    facts_json = json.dumps(facts, separators=(",", ":"))
    assert prose_numbers_allowed("You had 2 sessions and 12.5 minutes.", facts)
    assert prose_numbers_allowed("400 words this week.", facts)
    assert not prose_numbers_allowed("You had 3 sessions.", facts)
    assert not prose_numbers_allowed("About 12.50 minutes.", facts)
    assert "12.5" in facts_json


def test_build_facts_from_stored_rows(weekly_stack) -> None:
    factory, clock, _learner, user_id, _settings = weekly_stack
    with factory() as db:
        _session(db, user_id=user_id, ended_at="2026-01-06T14:00:00Z", words=120)
        _session(db, user_id=user_id, ended_at="2026-01-08T10:00:00Z", words=80)
        concept = db.get(Concept, _GRAM)
        assert concept is not None
        db.add(
            MasteryHistory(
                user_id=user_id,
                concept_id=_GRAM,
                ts="2026-01-06T16:00:00Z",
                from_state="unassessed",
                to_state="needs_practice",
                reason_json='{"n_eff":1}',
            ),
        )
        db.add(
            Observation(
                user_id=user_id,
                session_id=1,
                turn_id=1,
                concept_id=_GRAM,
                kind="error",
                status="confirmed",
                context="conversation",
                scaffold="S0",
                ts="2026-01-06T16:00:00Z",
                detail_json=json.dumps({"category_id": "R:VERB:TENSE"}),
            ),
        )
        db.add(
            Observation(
                user_id=user_id,
                session_id=1,
                turn_id=2,
                concept_id=_GRAM,
                kind="error",
                status="confirmed",
                context="conversation",
                scaffold="S0",
                ts="2026-01-07T10:00:00Z",
                detail_json=json.dumps({"category_id": "R:VERB:TENSE"}),
            ),
        )
        db.add(
            Observation(
                user_id=user_id,
                session_id=1,
                turn_id=3,
                concept_id=_GRAM,
                kind="error",
                status="confirmed",
                context="conversation",
                scaffold="S0",
                ts="2026-01-07T11:00:00Z",
                detail_json=json.dumps({"category_id": "R:PREP"}),
            ),
        )
        item = LexiconItem(
            user_id=user_id,
            lemma="deadline",
            status="learning",
            created_at="2026-01-01T00:00:00Z",
        )
        db.add(item)
        db.flush()
        db.add(
            LexiconEvent(
                user_id=user_id,
                lexicon_item_id=int(item.id),
                kind="kept",
                ts="2026-01-06T12:00:00Z",
            ),
        )
        est = LexiconItem(
            user_id=user_id,
            lemma="collaborate",
            status="established",
            established_at="2026-01-08T09:00:00Z",
            created_at="2026-01-01T00:00:00Z",
        )
        db.add(est)
        db.add(
            Recommendation(
                user_id=user_id,
                plan_date=utc_plan_date(clock.now()),
                activity="practice",
                concept_id=_GRAM,
                status="open",
                rank=1,
                reason_json=json.dumps({"text": "Recent errors on past simple."}),
            ),
        )
        db.commit()

    with factory() as db:
        facts = build_weekly_facts(db, user_id=user_id, week_start="2026-01-05", clock=clock)
    assert facts["sessions"] == 2
    assert facts["words"] == 200
    assert facts["minutes"] > 0
    assert len(facts["grammar_state_changes"]) == 1
    change = facts["grammar_state_changes"][0]
    assert change["concept_id"] == _GRAM
    assert change["rule"] == concept.title
    assert change["from_state"] == "unassessed"
    assert change["to_state"] == "needs_practice"
    assert facts["lexicon_kept"]["count"] == 1
    assert facts["lexicon_kept"]["lemmas"] == ["deadline"]
    assert facts["lexicon_established"]["count"] == 1
    assert facts["lexicon_established"]["lemmas"] == ["collaborate"]
    assert facts["top_grammar_category"]["category_id"] == "R:VERB:TENSE"
    assert facts["top_grammar_category"]["count"] == 2
    assert facts["next_focus"]["reason"] == "Recent errors on past simple."


def test_choose_prose_falls_back_to_template() -> None:
    facts = {"sessions": 1, "words": 50, "minutes": 5.0}
    template = template_prose(facts)
    chosen, source = choose_prose(facts, llm_prose=lambda _f: "You did 9 sessions.")
    assert source == "template"
    assert chosen == template


def test_api_week_summary_route(weekly_stack, monkeypatch) -> None:
    factory, clock, _learner, _fixture_user_id, settings = weekly_stack
    app = create_app(settings)
    app.state.clock = clock

    llm_calls: list[dict] = []

    def _fake_llm(facts: dict) -> str:
        llm_calls.append(facts)
        return f"This week: {facts['sessions']} sessions and {facts['words']} words."

    monkeypatch.setattr("backend.api.summary._llm_prose_sync", _fake_llm)

    with TestClient(app, base_url=_API_BASE) as client:
        user_id = int(app.state.user_id)
        with factory() as db:
            _session(db, user_id=user_id, ended_at="2026-01-06T14:00:00Z", words=90)
            db.commit()
        token = app.state.api_token
        before_jobs = client.get("/api/v1/sessions", headers=_auth_headers(token))
        assert before_jobs.status_code == 200
        with factory() as db:
            jobs_before = db.scalar(select(func.count()).select_from(Job)) or 0

        bad = client.get(
            "/api/v1/summary/week",
            headers=_auth_headers(token),
            params={"start": "not-a-date"},
        )
        assert bad.status_code == 422

        resp = client.get(
            "/api/v1/summary/week",
            headers=_auth_headers(token),
            params={"start": "2026-01-07"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["week_start"] == "2026-01-05"
        assert body["facts"]["sessions"] == 1
        assert body["facts"]["words"] == 90
        assert body["prose_source"] == "llm"
        assert "1 sessions" in body["prose"] or "1 session" in body["prose"]

        with factory() as db:
            jobs_after = db.scalar(select(func.count()).select_from(Job)) or 0
            row = db.scalars(
                select(WeeklySummary).where(
                    WeeklySummary.user_id == user_id,
                    WeeklySummary.week_start == "2026-01-05",
                ),
            ).first()
        assert jobs_after == jobs_before
        assert row is not None
        assert llm_calls


def test_api_week_default_start_current_week(weekly_stack, monkeypatch) -> None:
    factory, _clock, _learner, _fixture_user_id, settings = weekly_stack
    clock = _AdvancingClock(datetime(2026, 1, 7, 12, 0, tzinfo=UTC))
    app = create_app(settings)
    app.state.clock = clock
    monkeypatch.setattr("backend.api.summary._llm_prose_sync", lambda _f: None)

    with TestClient(app, base_url=_API_BASE) as client:
        user_id = int(app.state.user_id)
        with factory() as db:
            _session(db, user_id=user_id, ended_at="2026-01-07T11:00:00Z", words=10)
            db.commit()
        token = app.state.api_token
        resp = client.get("/api/v1/summary/week", headers=_auth_headers(token))
        assert resp.status_code == 200
        assert resp.json()["week_start"] == "2026-01-05"


def test_two_user_isolation_on_week_route(weekly_stack, monkeypatch) -> None:
    factory, clock, _learner, _fixture_user_id, settings = weekly_stack
    app = create_app(settings)
    app.state.clock = clock
    monkeypatch.setattr("backend.api.summary._llm_prose_sync", lambda _f: None)

    with TestClient(app, base_url=_API_BASE) as client:
        user_id = int(app.state.user_id)
        with factory() as db:
            other = User(created_at="2026-01-01T00:00:00Z")
            db.add(other)
            db.flush()
            other_id = int(other.id)
            _session(db, user_id=other_id, ended_at="2026-01-06T14:00:00Z", words=999)
            _session(db, user_id=user_id, ended_at="2026-01-06T14:00:00Z", words=11)
            db.commit()
        token = app.state.api_token
        resp = client.get(
            "/api/v1/summary/week",
            headers=_auth_headers(token),
            params={"start": "2026-01-05"},
        )
        assert resp.json()["facts"]["words"] == 11
        assert resp.json()["facts"]["words"] != 999