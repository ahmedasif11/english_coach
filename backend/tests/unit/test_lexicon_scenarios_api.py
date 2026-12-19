"""Lexicon/scenario HTTP routes and review lexicon_candidates (T-097)."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from backend.analysis.review import load_review_categories, load_review_prompts, run_review_stage
from backend.conversation.scenarios import clear_scenario_catalog_cache, load_scenario_catalog
from backend.core.clock import FixedClock
from backend.core.config import load_settings
from backend.learner.schemas import LexiconCandidate
from backend.learner.service import LearnerService
from backend.main import create_app
from backend.storage.db import create_engine_for_settings, run_migrations
from backend.storage.models import LexiconItem, Review, User
from backend.storage.models import Session as SessionRow
from backend.tests.unit.test_api_rest import _API_BASE, _auth_headers, _test_settings
from backend.tests.unit.test_scenarios import GoalsLLM, _Ctx, _manager_with_gec_llm, _minimal_stages


@pytest.fixture
def lexicon_api_stack(tmp_path, monkeypatch):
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
    clock = FixedClock(datetime(2026, 7, 1, 12, 0, tzinfo=UTC))
    app = create_app(settings)
    yield app, factory, clock, settings
    engine.dispose()


def test_get_scenarios_returns_five_with_goals() -> None:
    clear_scenario_catalog_cache()
    app = create_app(_test_settings(offline_guard=False))
    token = app.state.api_token
    with TestClient(app, base_url=_API_BASE) as client:
        resp = client.get("/api/v1/scenarios", headers=_auth_headers(token))
    assert resp.status_code == 200
    body = resp.json()
    assert isinstance(body, list)
    assert len(body) == 5
    ids = {row["id"] for row in body}
    assert ids == set(load_scenario_catalog())
    meeting = next(r for r in body if r["id"] == "scn.meeting")
    assert meeting["goals"]
    assert meeting["goals"][0]["id"] == "point"
    assert meeting["level_steers"]["default"]


def test_lexicon_list_keep_skip_and_isolation(lexicon_api_stack) -> None:
    app, factory, clock, settings = lexicon_api_stack
    with factory() as db:
        other = User(created_at="2026-01-01T00:00:00Z")
        db.add(other)
        db.flush()
        other_id = int(other.id)
        db.commit()

    app.state.clock = clock
    with TestClient(app, base_url=_API_BASE) as client:
        learner: LearnerService = client.app.state.learner
        user_id = int(client.app.state.user_id)
        sid = 101
        learner.propose_lexicon(
            user_id,
            [
                LexiconCandidate(lemma="how do you say", source="gap", source_session_id=sid),
                LexiconCandidate(lemma="stakeholder", source="above_level", source_session_id=sid),
            ],
            session_id=sid,
        )
        items = learner.list_lexicon(user_id, status="proposed")
        assert len(items) == 2
        item_id = int(items[0].id)

        token = client.app.state.api_token
        h = _auth_headers(token)

        all_rows = client.get("/api/v1/lexicon", headers=h)
        assert all_rows.status_code == 200
        assert len(all_rows.json()) == 2

        proposed = client.get("/api/v1/lexicon", headers=h, params={"status": "proposed"})
        assert proposed.status_code == 200
        assert len(proposed.json()) == 2

        kept = client.post(f"/api/v1/lexicon/{item_id}/keep", headers=h)
        assert kept.status_code == 200
        assert kept.json()["status"] == "learning"
        assert kept.json()["fsrs_due"] is not None

        again = client.post(f"/api/v1/lexicon/{item_id}/keep", headers=h)
        assert again.status_code == 200
        assert again.json()["status"] == "learning"

        with factory() as db:
            foreign_row = LexiconItem(
                user_id=other_id,
                lemma="only-theirs",
                status="proposed",
                source="gap",
                source_session_id=99,
                skip_count=0,
                fsrs_reps=0,
                created_at="2026-01-01T00:00:00Z",
            )
            db.add(foreign_row)
            db.commit()
            db.refresh(foreign_row)
            other_item = int(foreign_row.id)

        foreign = client.post(f"/api/v1/lexicon/{other_item}/skip", headers=h)
        assert foreign.status_code == 404

        remaining = [i for i in learner.list_lexicon(user_id, status="proposed")]
        assert len(remaining) == 1
        skipped = client.post(f"/api/v1/lexicon/{remaining[0].id}/skip", headers=h)
        assert skipped.status_code == 200


def test_review_lexicon_candidates_at_most_five_gaps_first(lexicon_api_stack) -> None:
    app, factory, clock, settings = lexicon_api_stack
    app.state.clock = clock
    with TestClient(app, base_url=_API_BASE) as client:
        learner: LearnerService = client.app.state.learner
        user_id = int(client.app.state.user_id)
    session_factory = factory
    with session_factory() as db:
        sess = SessionRow(
            user_id=user_id,
            mode="conversation",
            status="analyzing",
            started_at="2026-07-01T12:00:00Z",
            ended_at="2026-07-01T12:05:00Z",
        )
        db.add(sess)
        db.commit()
        db.refresh(sess)
        sid = int(sess.id)

    gaps = [
        LexiconCandidate(lemma=f"gap phrase {i}", source="gap", source_session_id=sid)
        for i in range(4)
    ]
    above = [
        LexiconCandidate(lemma=f"word{i}", source="above_level", source_session_id=sid)
        for i in range(4)
    ]
    learner.propose_lexicon(user_id, above + gaps, session_id=sid)

    llm = GoalsLLM()
    mgr = _manager_with_gec_llm(llm, include_asr=False)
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
            job_started_at="2026-07-01T12:00:00Z",
            **stages,
        )
    )
    with session_factory() as db:
        review_row = db.scalars(select(Review).where(Review.session_id == sid)).first()
        assert review_row is not None
        content = json.loads(review_row.content_json)
    cands = content.get("lexicon_candidates")
    assert isinstance(cands, list)
    assert len(cands) == 5
    assert all(c["source"] == "gap" for c in cands[:4])
    assert cands[4]["source"] == "above_level"


def test_get_review_sync_drops_kept_lexicon_candidate(lexicon_api_stack) -> None:
    from backend.api.rest import _get_review_sync

    app, factory, _clock, _settings = lexicon_api_stack
    with TestClient(app, base_url=_API_BASE) as client:
        learner: LearnerService = client.app.state.learner
        token = client.app.state.api_token
        h = _auth_headers(token)
        user_id = int(client.app.state.user_id)
        proposed = learner.propose_lexicon(
            user_id,
            [
                LexiconCandidate(lemma="alpha", source="gap"),
                LexiconCandidate(lemma="beta", source="gap"),
            ],
        )
        kept_id, proposed_id = int(proposed[0]), int(proposed[1])
        learner.keep_lexicon(user_id, kept_id)

        create = client.post(
            "/api/v1/sessions",
            headers=h,
            json={"mode": "conversation", "replace_active": "abandon"},
        )
        sid = int(create.json()["id"])

        snapshot = {
            "lexicon_candidates": [
                {"id": kept_id, "lemma": "alpha", "source": "gap"},
                {"id": proposed_id, "lemma": "beta", "source": "gap"},
            ],
            "summary": "test",
        }
        with factory() as db:
            db.add(
                Review(
                    user_id=user_id,
                    session_id=sid,
                    content_json=json.dumps(snapshot, separators=(",", ":")),
                    generated_at="2026-07-01T12:00:00Z",
                )
            )
            db.commit()

        result = _get_review_sync(factory, user_id, sid)
        assert not isinstance(result, tuple)
        cands = result.content.get("lexicon_candidates")
        assert isinstance(cands, list)
        assert len(cands) == 1
        assert int(cands[0]["id"]) == proposed_id