from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.analysis.correct_use import P2_CARD_IDS, load_p2_card
from backend.core.clock import Clock, FixedClock
from backend.core.config import PlannerSettings, load_settings
from backend.learner.concepts import load_concepts, sync_concepts
from backend.learner.schemas import LexiconCandidate, NewObservation, ObservationDetail
from backend.learner.service import LearnerService
from backend.main import create_app
from backend.planner.planner import (
    PlannerService,
    PlanReason,
    ScoredCandidate,
    conversation_score,
    evidence_confidence,
    lexicon_due_score,
    need_factor,
    practice_score,
    select_within_budget,
    utc_plan_date,
)
from backend.storage.db import create_engine_for_settings, run_migrations
from backend.storage.models import Concept, LexiconItem, Profile, Recommendation, User
from backend.storage.models import Session as SessionRow
from backend.tests.unit.test_api_rest import _API_BASE, _auth_headers
from backend.tests.unit.test_auth import _bearer, _hosted_client, _password_body

_WEAK = "gram.verb.past_simple"
_OTHER = "gram.verb.present_perfect"


class _AdvancingClock(Clock):
    def __init__(self, start: datetime) -> None:
        self._now = start

    def now(self) -> datetime:
        return self._now

    def advance_days(self, days: int) -> None:
        self._now = self._now + timedelta(days=days)


@pytest.fixture
def planner_stack(tmp_path, monkeypatch):
    cfg_path = tmp_path / "app.yaml"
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
    clock = _AdvancingClock(datetime(2026, 1, 1, 12, 0, tzinfo=UTC))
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
    return planner, learner, factory, settings, clock, user_id


def test_score_terms_and_cold_start_evidence() -> None:
    cfg = PlannerSettings()
    assert evidence_confidence(0, cfg) == 0.0
    assert evidence_confidence(1, cfg) == pytest.approx(1 / 3)
    assert evidence_confidence(9, cfg) == 1.0
    assert need_factor(state="needs_practice", regressed=False, cfg=cfg) == 1.0
    assert need_factor(state="improving", regressed=True, cfg=cfg) == cfg.need.regressed
    assert practice_score(need=1.0, evidence_conf=0.0, practised_recently=False, cfg=cfg) == 0.0
    assert conversation_score(due_probe=True, conversation_first=True, cfg=cfg) > 10.0


def test_budget_caps_items_and_minutes(planner_stack) -> None:
    cfg = PlannerSettings(default_available_min_per_day=15)
    ranked = [
        ScoredCandidate("practice", _WEAK, "Past", 2.0, 12, PlanReason("a")),
        ScoredCandidate("practice", _OTHER, "Perfect", 1.5, 12, PlanReason("b")),
        ScoredCandidate("conversation", None, "Talk", 3.0, 10, PlanReason("c")),
    ]
    chosen = select_within_budget(ranked, budget_min=15, cfg=cfg)
    assert len(chosen) <= 3
    assert sum(c.est_min for c in chosen) <= 15 or len(chosen) == 1
    assert chosen


def test_plan_at_most_three_with_one_reason(planner_stack) -> None:
    planner, learner, factory, _settings, _clock, user_id = planner_stack
    _seed_confirmed_error(learner, user_id, _WEAK, session_id=1)
    learner.recompute(user_id, [_WEAK])
    body = planner.get_today_plan(user_id)
    assert len(body["items"]) <= 3
    for item in body["items"]:
        reason = item["reason"]
        assert isinstance(reason["text"], str) and reason["text"]
        assert "observation_id" in reason or item["activity"] == "conversation"


def test_cold_start_conversation_ranked_first(planner_stack) -> None:
    planner, _learner, _factory, _settings, _clock, user_id = planner_stack
    body = planner.get_today_plan(user_id)
    assert body["items"]
    assert body["items"][0]["activity"] == "conversation"


def test_analyzed_guided_talk_counts_as_conversation(planner_stack) -> None:
    planner, _learner, factory, _settings, clock, user_id = planner_stack
    ended = clock.now().isoformat().replace("+00:00", "Z")
    with factory() as db:
        db.add(
            SessionRow(user_id=user_id, mode="guided_talk", status="analyzed", ended_at=ended),
        )
        db.commit()
        assert planner._analyzed_conversation_count(db, user_id) == 1


def test_skip_excludes_concept_for_day(planner_stack) -> None:
    planner, learner, factory, _settings, _clock, user_id = planner_stack
    for cid in (_WEAK, _OTHER):
        _seed_confirmed_error(learner, user_id, cid, session_id=10 if cid == _WEAK else 11)
        learner.recompute(user_id, [cid])
    plan1 = planner.get_today_plan(user_id)
    practice_item = next(i for i in plan1["items"] if i["activity"] == "practice")
    skip_id = practice_item["id"]
    skipped_concept = practice_item["concept_id"]
    planner.skip_item(user_id, skip_id)
    plan2 = planner.get_today_plan(user_id)
    practice_concepts = [
        i["concept_id"]
        for i in plan2["items"]
        if i["activity"] == "practice" and i["status"] in ("open", "accepted")
    ]
    assert skipped_concept not in practice_concepts


def test_mastery_lists_all_card_concepts_unassessed(planner_stack) -> None:
    planner, _learner, _factory, _settings, _clock, user_id = planner_stack
    rows = planner.list_mastery(user_id)
    card_ids = {cid for cid in P2_CARD_IDS if load_p2_card(cid) is not None}
    by_id = {r["concept_id"]: r for r in rows}
    assert card_ids.issubset(by_id)
    never_observed = card_ids - {_WEAK, _OTHER}
    if never_observed:
        sample = next(iter(never_observed))
        assert by_id[sample]["state"] == "unassessed"
        assert by_id[sample]["n_eff"] is None


def test_concept_detail_quote_reports_suspected_status(planner_stack) -> None:
    planner, learner, _factory, _settings, _clock, user_id = planner_stack
    learner.add_observations(
        [
            NewObservation(
                concept_id=_WEAK,
                kind="error",
                context="conversation",
                scaffold="S0",
                status="suspected",
                session_id=40,
                original_text="maybe wrong",
                detector="test.sim",
            ),
        ],
    )
    detail = planner.get_concept_detail(user_id, _WEAK)
    statuses = {q["status"] for q in detail["quotes"]}
    assert "suspected" in statuses


def test_rebuild_respects_budget_after_kept_done_item(planner_stack) -> None:
    planner, learner, factory, _settings, clock, user_id = planner_stack
    with factory() as db:
        profile = db.scalars(select(Profile).where(Profile.user_id == user_id)).first()
        assert profile is not None
        profile.available_min_per_day = 12
        db.commit()
    _seed_confirmed_error(learner, user_id, _WEAK, session_id=50)
    _seed_confirmed_error(learner, user_id, _OTHER, session_id=51)
    learner.recompute(user_id, [_WEAK, _OTHER])
    plan_date = utc_plan_date(clock.now())
    with factory() as db:
        db.add(
            Recommendation(
                user_id=user_id,
                plan_date=plan_date,
                activity="practice",
                concept_id=_WEAK,
                status="done",
                rank=1,
                reason_json=json.dumps({"text": "finished"}),
            ),
        )
        db.commit()
    planner.mark_stale(user_id)
    rebuilt = planner.get_today_plan(user_id)
    open_practice = [
        i
        for i in rebuilt["items"]
        if i["activity"] == "practice" and i["status"] in ("open", "accepted")
    ]
    assert len(open_practice) == 0
    total_min = sum(i["est_min"] for i in rebuilt["items"] if i["status"] != "expired")
    assert total_min <= 12


def test_stale_rebuild_keeps_done_and_skipped(planner_stack) -> None:
    planner, learner, _factory, _settings, _clock, user_id = planner_stack
    _seed_confirmed_error(learner, user_id, _WEAK, session_id=20)
    learner.recompute(user_id, [_WEAK])
    plan = planner.get_today_plan(user_id)
    open_id = plan["items"][0]["id"]
    planner.skip_item(user_id, open_id)
    with _factory() as db:
        db.add(
            Recommendation(
                user_id=user_id,
                plan_date=utc_plan_date(_clock.now()),
                activity="practice",
                concept_id=_OTHER,
                status="done",
                rank=1,
                reason_json=json.dumps({"text": "done"}),
            ),
        )
        db.commit()
    planner.mark_stale(user_id)
    rebuilt = planner.get_today_plan(user_id)
    statuses = {i["status"] for i in rebuilt["items"]}
    assert "skipped" in statuses
    assert "done" in statuses


def test_shared_learner_serves_non_auto_user_plan(tmp_path, monkeypatch) -> None:
    cfg_path = tmp_path / "app.yaml"
    repo = Path(__file__).resolve().parents[3]
    cfg_path.write_text(
        (repo / "config" / "app.yaml").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    monkeypatch.setenv("ENGLISH_COACH_CONFIG", str(cfg_path))
    monkeypatch.setenv("ENGLISH_COACH_DATA_DIR", str(tmp_path / "data"))
    settings = load_settings(cfg_path)
    run_migrations(settings)
    clock = _AdvancingClock(datetime(2026, 1, 1, 12, 0, tzinfo=UTC))
    app = create_app(settings)
    app.state.clock = clock
    with TestClient(app, base_url=_API_BASE) as _client:
        assert app.state.learner._user_id is None
        factory = app.state.db
        other_user = _second_user(factory)
        planner: PlannerService = app.state.planner
        body = planner.get_today_plan(other_user)
        assert "plan_date" in body
        assert isinstance(body["items"], list)


def test_api_plan_today_for_registered_second_user() -> None:
    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    client, app = _hosted_client(clock)
    origin = "http://127.0.0.1:8765"
    with client:
        assert app.state.learner._user_id is None
        reg = client.post(
            "/api/v1/auth/register",
            json=_password_body(email="plan-second@example.com"),
            headers={"Origin": origin},
        )
        assert reg.status_code == 201
        today = client.get(
            "/api/v1/plan/today",
            headers=_bearer(reg.json()["access_token"]),
        )
        assert today.status_code == 200
        body = today.json()
        assert "plan_date" in body
        assert isinstance(body["items"], list)


def test_api_plan_routes_and_user_isolation(tmp_path, monkeypatch) -> None:
    repo = Path(__file__).resolve().parents[3]
    cfg_path = tmp_path / "app.yaml"
    repo = Path(__file__).resolve().parents[3]
    cfg_path.write_text(
        (repo / "config" / "app.yaml").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    monkeypatch.setenv("ENGLISH_COACH_CONFIG", str(cfg_path))
    monkeypatch.setenv("ENGLISH_COACH_DATA_DIR", str(tmp_path / "data"))
    settings = load_settings(cfg_path)
    run_migrations(settings)
    clock = _AdvancingClock(datetime(2026, 1, 1, 12, 0, tzinfo=UTC))
    app = create_app(settings)
    app.state.clock = clock
    with TestClient(app, base_url=_API_BASE) as client:
        user_id = int(app.state.user_id)
        learner = app.state.learner
        factory = app.state.db
        _seed_confirmed_error(learner, user_id, _WEAK, session_id=30)
        learner.recompute(user_id, [_WEAK])
        token = app.state.api_token
        today = client.get("/api/v1/plan/today", headers=_auth_headers(token))
        assert today.status_code == 200
        mastery = client.get("/api/v1/learner/mastery", headers=_auth_headers(token))
        assert mastery.status_code == 200
        metrics = client.get(
            "/api/v1/learner/metrics",
            headers=_auth_headers(token),
            params={"range": "30d"},
        )
        assert metrics.status_code == 200
        detail = client.get(
            f"/api/v1/learner/concepts/{_WEAK}",
            headers=_auth_headers(token),
        )
        assert detail.status_code == 200
        other_user = _second_user(factory)
        with factory() as db:
            foreign = Recommendation(
                user_id=other_user,
                plan_date=utc_plan_date(clock.now()),
                activity="practice",
                concept_id=_WEAK,
                status="open",
                rank=1,
                reason_json=json.dumps({"text": "foreign"}),
            )
            db.add(foreign)
            db.commit()
            foreign_id = int(foreign.id)
        blocked = client.post(
            f"/api/v1/plan/items/{foreign_id}/skip",
            headers=_auth_headers(token),
        )
        assert blocked.status_code == 404


def test_simulated_learner_targets_weakness(planner_stack) -> None:
    planner, learner, factory, _settings, clock, user_id = planner_stack
    weak = _WEAK
    distractor = _OTHER

    with factory() as db:
        concept = db.get(Concept, weak)
        assert concept is not None
        concept.reviewed_by_owner = 1
        concept.card_version = "1"
        db.commit()

    def _practice_ids() -> tuple[str, ...]:
        plan = planner.get_today_plan(user_id)
        return tuple(
            sorted(
                i["concept_id"]
                for i in plan["items"]
                if i["activity"] == "practice" and i.get("concept_id")
            ),
        )

    for sid in range(300, 303):
        _seed_confirmed_error(learner, user_id, distractor, session_id=sid)
    learner.recompute(user_id, [distractor, weak])
    for _ in range(310, 313):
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
    plan_before_weak_errors = _practice_ids()
    assert weak not in plan_before_weak_errors

    weak_seen_by_day5 = False
    mastered_too_early = False

    for day in range(30):
        with factory() as db:
            sess = SessionRow(
                user_id=user_id,
                mode="conversation",
                status="analyzed",
                started_at=clock.now().isoformat().replace("+00:00", "Z"),
                ended_at=clock.now().isoformat().replace("+00:00", "Z"),
            )
            db.add(sess)
            db.commit()
            sid = int(sess.id)

        if day <= 4:
            planner.simulate_day_observations(
                user_id,
                weak_concept=weak,
                day_index=day,
                session_id=sid,
            )
            learner.recompute(user_id, [weak])
            if weak in _practice_ids():
                weak_seen_by_day5 = True

        if day < 7:
            learner.add_observations(
                [
                    NewObservation(
                        concept_id=weak,
                        kind="correct_use",
                        context="exercise",
                        scaffold="S1",
                        status="confirmed",
                        session_id=sid,
                        ts=clock.now().isoformat().replace("+00:00", "Z"),
                        original_text="I went yesterday.",
                        detector="practice.item",
                        detail=ObservationDetail(
                            confirmed_by=["test"],
                            card_version=1,
                            ladder_rung=1,
                        ),
                    ),
                ],
            )
            learner.recompute(user_id, [weak])
            row = next(r for r in planner.list_mastery(user_id) if r["concept_id"] == weak)
            if row["state"] == "mastered":
                mastered_too_early = True

        clock.advance_days(1)

    planner.mark_stale(user_id)
    plan_after_three_weak = _practice_ids()
    assert weak in plan_after_three_weak
    assert plan_before_weak_errors != plan_after_three_weak
    assert weak_seen_by_day5
    assert not mastered_too_early


def _seed_confirmed_error(
    learner: LearnerService,
    user_id: int,
    concept_id: str,
    *,
    session_id: int,
) -> None:
    learner.add_observations(
        [
            NewObservation(
                concept_id=concept_id,
                kind="error",
                context="conversation",
                scaffold="S0",
                status="confirmed",
                session_id=session_id,
                original_text=f"I go yesterday ({concept_id})",
                detector="test.sim",
                detail=ObservationDetail(confirmed_by=["test"]),
            ),
        ],
    )


def test_needs_practice_outranks_lexicon_due(planner_stack) -> None:
    planner, learner, factory, _settings, clock, user_id = planner_stack
    cand = LexiconCandidate(lemma="mitigate", source="gap")
    item_id = learner.propose_lexicon(user_id, [cand])[0]
    learner.keep_lexicon(user_id, item_id)
    with factory() as db:
        row = db.get(LexiconItem, item_id)
        assert row is not None
        row.fsrs_due = (clock.now() - timedelta(days=3)).isoformat().replace("+00:00", "Z")
        db.commit()
    for sid in range(600, 603):
        _seed_confirmed_error(learner, user_id, _WEAK, session_id=sid)
    learner.recompute(user_id, [_WEAK])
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
    open_items = [i for i in plan["items"] if i["status"] in ("open", "accepted")]
    scores: list[tuple[str, float]] = []
    with factory() as db:
        from backend.storage.models import Recommendation

        for item in open_items:
            rec = db.get(Recommendation, item["id"])
            if rec is not None and rec.score is not None:
                scores.append((item["activity"], float(rec.score)))
    practice_scores = [s for a, s in scores if a == "practice"]
    lex_scores = [s for a, s in scores if a == "lexicon"]
    assert practice_scores and lex_scores
    assert max(practice_scores) > max(lex_scores)
    cfg = PlannerSettings()
    assert max(lex_scores) <= lexicon_due_score(
        practised_recently=False,
        overdue=True,
        cfg=cfg,
    )


def _second_user(factory: sessionmaker[Session]) -> int:
    with factory() as db:
        row = User(created_at="2026-01-01T00:00:00Z", display_email="other@example.com")
        db.add(row)
        db.commit()
        return int(row.id)