"""T-091: planner due lexicon items and lexicon practice runs."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from backend.core.clock import Clock
from backend.core.config import PlannerSettings, load_settings
from backend.learner.concepts import load_concepts, sync_concepts
from backend.learner.schemas import LexiconCandidate
from backend.learner.service import LearnerService
from backend.learner.vocab_schedule import VocabRating
from backend.main import create_app
from backend.planner.planner import (
    PlannerService,
    lexicon_due_score,
)
from backend.practice.engine import PracticeEngine
from backend.practice.evaluator import sentence_contains_lemma
from backend.storage.db import create_engine_for_settings, run_migrations
from backend.storage.models import LexiconEvent, LexiconItem, PracticeRun, Profile, User
from backend.storage.models import Session as SessionRow
from backend.tests.unit.test_api_rest import _API_BASE, _auth_headers

_WEAK = "gram.verb.past_simple"


class _AdvancingClock(Clock):
    def __init__(self, start: datetime) -> None:
        self._now = start

    def now(self) -> datetime:
        return self._now


def test_sentence_contains_lemma_whole_token_casefold() -> None:
    assert sentence_contains_lemma("Mitigate", "We must mitigate the risk.")
    assert sentence_contains_lemma("stake out", "They stake out the building nightly.")
    assert not sentence_contains_lemma("mitigate", "mitigation is hard")
    assert not sentence_contains_lemma("run", "running fast")


def test_lexicon_due_score_uses_need_and_overdue_multiplier() -> None:
    cfg = PlannerSettings()
    base = lexicon_due_score(practised_recently=False, overdue=False, cfg=cfg)
    assert base == pytest.approx(0.6)
    overdue = lexicon_due_score(practised_recently=False, overdue=True, cfg=cfg)
    assert overdue == pytest.approx(0.6 * cfg.due_multiplier)
    recent = lexicon_due_score(practised_recently=True, overdue=True, cfg=cfg)
    assert recent == pytest.approx(0.6 * cfg.due_multiplier * cfg.variety_recent_multiplier)


@pytest.fixture
def lexicon_stack(tmp_path, monkeypatch):
    cfg_path = tmp_path / "app.yaml"
    repo = tmp_path
    from pathlib import Path

    repo = Path(__file__).resolve().parents[3]
    app_yaml = (repo / "config" / "app.yaml").read_text(encoding="utf-8")
    cfg_path.write_text(app_yaml, encoding="utf-8")
    monkeypatch.setenv("ENGLISH_COACH_CONFIG", str(cfg_path))
    monkeypatch.setenv("ENGLISH_COACH_DATA_DIR", str(tmp_path / "data"))
    data = tmp_path / "data"
    data.mkdir()
    settings = load_settings(cfg_path)
    run_migrations(settings)
    engine = create_engine_for_settings(settings)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    clock = _AdvancingClock(datetime(2026, 3, 10, 12, 0, tzinfo=UTC))
    with factory() as db:
        user = User(created_at=clock.now().isoformat().replace("+00:00", "Z"))
        db.add(user)
        db.flush()
        user_id = int(user.id)
        db.add(
            Profile(
                user_id=user_id,
                created_at=clock.now().isoformat().replace("+00:00", "Z"),
                available_min_per_day=40,
            ),
        )
        sync_concepts(db, load_concepts())
        db.commit()
    learner = LearnerService(factory, clock, user_id=user_id)
    planner = PlannerService(factory, clock, learner, settings=settings)
    practice = PracticeEngine(factory, clock, learner)
    return planner, learner, practice, factory, settings, clock, user_id


def _keep_due_lemma(
    learner: LearnerService,
    user_id: int,
    lemma: str,
    *,
    fsrs_due: str | None = None,
) -> int:
    item_id = learner.propose_lexicon(user_id, [LexiconCandidate(lemma=lemma, source="gap")])[0]
    kept = learner.keep_lexicon(user_id, item_id)
    if fsrs_due is not None:
        return int(kept.id)
    _ = fsrs_due
    return item_id


def test_planner_includes_due_lexicon_item(lexicon_stack) -> None:
    planner, learner, _practice, factory, _settings, clock, user_id = lexicon_stack
    item_id = _keep_due_lemma(learner, user_id, "mitigate")
    with factory() as db:
        row = db.get(LexiconItem, item_id)
        assert row is not None
        row.fsrs_due = (clock.now() - timedelta(days=2)).isoformat().replace("+00:00", "Z")
        db.commit()
    for _ in range(3):
        with factory() as db:
            db.add(
                SessionRow(
                    user_id=user_id,
                    mode="conversation",
                    status="analyzed",
                    started_at=clock.now().isoformat().replace("+00:00", "Z"),
                    ended_at=clock.now().isoformat().replace("+00:00", "Z"),
                ),
            )
            db.commit()
    planner.mark_stale(user_id)
    plan = planner.get_today_plan(user_id)
    lex_items = [i for i in plan["items"] if i["activity"] == "lexicon"]
    assert len(lex_items) == 1
    assert lex_items[0]["lexicon_item_id"] == item_id
    assert lex_items[0]["concept_id"] is None
    assert lex_items[0]["title"] == "mitigate"
    assert "mitigate" in lex_items[0]["reason"]["text"]
    assert lex_items[0]["est_min"] == 5


def test_lexicon_run_records_fsrs_not_qualifying_use(lexicon_stack) -> None:
    _planner, learner, practice, factory, _settings, clock, user_id = lexicon_stack
    item_id = _keep_due_lemma(learner, user_id, "collocate")
    now = clock.now().isoformat().replace("+00:00", "Z")
    with factory() as db:
        sess = SessionRow(user_id=user_id, mode="practice", status="active", started_at=now)
        db.add(sess)
        db.commit()
        session_id = int(sess.id)
    run_id = practice.create_lexicon_run(user_id, session_id=session_id, lexicon_item_id=item_id)
    step = practice.get_step(user_id, run_id)
    assert step.kind == "item"
    assert "collocate" in step.prompt.lower()

    result = practice.submit_attempt(user_id, run_id, step.item_id, "We collocate the teams well.")
    assert result.outcome == "correct"
    assert result.next_step is not None
    assert result.next_step.kind == "verdict"

    with factory() as db:
        kinds = list(
            db.scalars(
                select(LexiconEvent.kind).where(LexiconEvent.lexicon_item_id == item_id),
            ).all(),
        )
        assert "review" in kinds
        assert "qualifying_use" not in kinds
        run = db.get(PracticeRun, run_id)
        assert run is not None
        assert run.concept_id is None
        assert int(run.lexicon_item_id or 0) == item_id


def test_lexicon_hint_then_hard_rating(lexicon_stack) -> None:
    _planner, learner, practice, factory, _settings, clock, user_id = lexicon_stack
    item_id = _keep_due_lemma(learner, user_id, "endeavor")
    now = clock.now().isoformat().replace("+00:00", "Z")
    with factory() as db:
        sess = SessionRow(user_id=user_id, mode="practice", status="active", started_at=now)
        db.add(sess)
        db.commit()
        session_id = int(sess.id)
    run_id = practice.create_lexicon_run(user_id, session_id=session_id, lexicon_item_id=item_id)
    step = practice.get_step(user_id, run_id)
    miss = practice.submit_attempt(user_id, run_id, step.item_id, "We tried hard.")
    assert miss.outcome == "retry"
    assert miss.feedback is not None
    assert "endeavor" in miss.feedback.text.lower()
    ok = practice.submit_attempt(
        user_id,
        run_id,
        step.item_id,
        "We endeavor to improve every day.",
    )
    assert ok.outcome == "correct"
    with factory() as db:
        review = db.scalars(
            select(LexiconEvent).where(
                LexiconEvent.lexicon_item_id == item_id,
                LexiconEvent.kind == "review",
            ),
        ).all()
        assert len(review) == 1
        detail = json.loads(review[0].detail_json or "{}")
        assert detail.get("rating") == VocabRating.HARD.value


def test_api_lexicon_run_validation(tmp_path, monkeypatch) -> None:
    repo = tmp_path
    from pathlib import Path

    repo = Path(__file__).resolve().parents[3]
    cfg_path = tmp_path / "app.yaml"
    app_yaml = (repo / "config" / "app.yaml").read_text(encoding="utf-8")
    cfg_path.write_text(app_yaml, encoding="utf-8")
    monkeypatch.setenv("ENGLISH_COACH_CONFIG", str(cfg_path))
    monkeypatch.setenv("ENGLISH_COACH_DATA_DIR", str(tmp_path / "data"))
    (tmp_path / "data").mkdir()
    settings = load_settings(cfg_path)
    app = create_app(settings)
    with TestClient(app, base_url=_API_BASE) as client:
        token = client.app.state.api_token
        h = _auth_headers(token)
        both = client.post(
            "/api/v1/practice/runs",
            headers=h,
            json={"concept_id": _WEAK, "lexicon_item_id": 1},
        )
        assert both.status_code == 422
        neither = client.post("/api/v1/practice/runs", headers=h, json={})
        assert neither.status_code == 422
        missing = client.post(
            "/api/v1/practice/runs",
            headers=h,
            json={"lexicon_item_id": 9_999_999},
        )
        assert missing.status_code == 404