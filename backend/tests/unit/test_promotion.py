from __future__ import annotations

import json

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.app.core.clock import FixedClock
from backend.app.core.config import load_settings
from backend.app.learner.concepts import default_concepts_path, load_concepts, sync_concepts
from backend.app.learner.service import LearnerService
from backend.app.storage.db import create_engine_for_path, database_path, run_migrations
from backend.app.storage.models import Observation, Turn
from backend.app.storage.models import Session as SessionRow


@pytest.fixture
def session_factory() -> sessionmaker[Session]:
    settings = load_settings()
    run_migrations(settings)
    engine = create_engine_for_path(database_path(settings))
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with factory() as db:
        sync_concepts(db, load_concepts(default_concepts_path()))
    yield factory
    engine.dispose()


def _suspected_obs(
    *,
    session_id: int,
    turn_id: int,
    demoted_by: list[str],
    category_id: str = "R:VERB:TENSE",
) -> Observation:
    detail = {
        "demoted_by": demoted_by,
        "category_id": category_id,
        "history": [],
    }
    return Observation(
        concept_id="gram.verb.tense",
        kind="error",
        context="conversation",
        scaffold="S0",
        status="suspected",
        session_id=session_id,
        turn_id=turn_id,
        detail_json=json.dumps(detail),
        detector="gec.corrector_vote",
    )


def test_promotion_votes_only_two_turns(session_factory: sessionmaker[Session]) -> None:
    from datetime import UTC, datetime

    clock = FixedClock(datetime(2026, 6, 1, tzinfo=UTC))
    learner = LearnerService(session_factory, clock)
    with session_factory() as db:
        older = SessionRow(status="analyzed", started_at="2026-01-01T00:00:00Z")
        cur = SessionRow(status="analyzing", started_at="2026-02-01T00:00:00Z")
        db.add_all([older, cur])
        db.flush()
        db.add_all(
            [
                Turn(session_id=older.id, idx=0, speaker="learner", text_display="x"),
                Turn(session_id=cur.id, idx=0, speaker="learner", text_display="a"),
                Turn(session_id=cur.id, idx=1, speaker="learner", text_display="b"),
            ]
        )
        db.flush()
        turns = {
            t.idx: t.id
            for t in db.scalars(select(Turn).where(Turn.session_id == cur.id)).all()
        }
        db.add(
            _suspected_obs(
                session_id=older.id,
                turn_id=turns[0],
                demoted_by=["votes"],
            )
        )
        db.add(
            _suspected_obs(
                session_id=cur.id,
                turn_id=turns[0],
                demoted_by=["votes"],
            )
        )
        db.add(
            _suspected_obs(
                session_id=cur.id,
                turn_id=turns[1],
                demoted_by=["votes"],
            )
        )
        db.commit()
        sid = cur.id
    result = learner.promote_or_demote(sid)
    assert result.promoted_ids
    with session_factory() as db:
        promoted = db.get(Observation, result.promoted_ids[0])
        assert promoted is not None
        assert promoted.status == "confirmed"
        detail = json.loads(promoted.detail_json or "{}")
        assert detail.get("confirmed_by") == ["recurrence"]


def test_promotion_skips_asr_demotion(session_factory: sessionmaker[Session]) -> None:
    from datetime import UTC, datetime

    clock = FixedClock(datetime(2026, 6, 1, tzinfo=UTC))
    learner = LearnerService(session_factory, clock)
    with session_factory() as db:
        s = SessionRow(status="analyzing", started_at="2026-02-01T00:00:00Z")
        db.add(s)
        db.flush()
        db.add(Turn(session_id=s.id, idx=0, speaker="learner", text_display="x"))
        db.flush()
        tid = db.scalars(select(Turn).where(Turn.session_id == s.id)).one().id
        db.add(
            _suspected_obs(session_id=s.id, turn_id=tid, demoted_by=["low_asr_conf"])
        )
        db.commit()
        sid = s.id
    assert learner.promote_or_demote(sid).promoted_ids == []


def test_promotion_one_turn_unchanged(session_factory: sessionmaker[Session]) -> None:
    from datetime import UTC, datetime

    clock = FixedClock(datetime(2026, 6, 1, tzinfo=UTC))
    learner = LearnerService(session_factory, clock)
    with session_factory() as db:
        s = SessionRow(status="analyzing", started_at="2026-03-01T00:00:00Z")
        db.add(s)
        db.flush()
        db.add(Turn(session_id=s.id, idx=0, speaker="learner", text_display="x"))
        db.flush()
        tid = db.scalars(select(Turn).where(Turn.session_id == s.id)).one().id
        db.add(_suspected_obs(session_id=s.id, turn_id=tid, demoted_by=["votes"]))
        db.commit()
        sid = s.id
    assert learner.promote_or_demote(sid).promoted_ids == []


def test_promotion_allowlist_never_promotes(session_factory: sessionmaker[Session]) -> None:
    from datetime import UTC, datetime

    clock = FixedClock(datetime(2026, 6, 1, tzinfo=UTC))
    learner = LearnerService(session_factory, clock)
    with session_factory() as db:
        cur = SessionRow(status="analyzing", started_at="2026-03-15T00:00:00Z")
        old = SessionRow(status="analyzed", started_at="2026-03-01T00:00:00Z")
        db.add_all([cur, old])
        db.flush()
        for sess_id in (cur.id, old.id):
            db.add(Turn(session_id=sess_id, idx=0, speaker="learner", text_display="a"))
            db.add(Turn(session_id=sess_id, idx=1, speaker="learner", text_display="b"))
        db.flush()
        cur_turns = {
            t.idx: t.id for t in db.scalars(select(Turn).where(Turn.session_id == cur.id)).all()
        }
        old_turns = {
            t.idx: t.id for t in db.scalars(select(Turn).where(Turn.session_id == old.id)).all()
        }
        for tid in (cur_turns[0], cur_turns[1]):
            db.add(_suspected_obs(session_id=cur.id, turn_id=tid, demoted_by=["allowlist"]))
        db.add(_suspected_obs(session_id=old.id, turn_id=old_turns[0], demoted_by=["allowlist"]))
        db.commit()
        sid = cur.id
    assert learner.promote_or_demote(sid).promoted_ids == []


def test_promotion_mixed_demotions_never_promotes(session_factory: sessionmaker[Session]) -> None:
    from datetime import UTC, datetime

    clock = FixedClock(datetime(2026, 6, 1, tzinfo=UTC))
    learner = LearnerService(session_factory, clock)
    with session_factory() as db:
        cur = SessionRow(status="analyzing", started_at="2026-03-15T00:00:00Z")
        db.add(cur)
        db.flush()
        db.add(Turn(session_id=cur.id, idx=0, speaker="learner", text_display="a"))
        db.add(Turn(session_id=cur.id, idx=1, speaker="learner", text_display="b"))
        db.flush()
        cur_turns = list(db.scalars(select(Turn).where(Turn.session_id == cur.id)).all())
        for turn in cur_turns:
            db.add(
                _suspected_obs(
                    session_id=cur.id,
                    turn_id=turn.id,
                    demoted_by=["votes", "low_asr_conf"],
                )
            )
        db.commit()
        sid = cur.id
    assert learner.promote_or_demote(sid).promoted_ids == []


def test_promotion_excludes_third_oldest_session(session_factory: sessionmaker[Session]) -> None:
    from datetime import UTC, datetime

    clock = FixedClock(datetime(2026, 6, 1, tzinfo=UTC))
    learner = LearnerService(session_factory, clock)
    with session_factory() as db:
        s_old3 = SessionRow(status="analyzed", started_at="2026-01-01T00:00:00Z")
        s_old2 = SessionRow(status="analyzed", started_at="2026-02-01T00:00:00Z")
        s_old1 = SessionRow(status="analyzed", started_at="2026-03-01T00:00:00Z")
        cur = SessionRow(status="analyzing", started_at="2026-04-01T00:00:00Z")
        db.add_all([s_old3, s_old2, s_old1, cur])
        db.flush()
        for sid in (s_old3.id, cur.id):
            db.add(Turn(session_id=sid, idx=0, speaker="learner", text_display="t0"))
            db.add(Turn(session_id=sid, idx=1, speaker="learner", text_display="t1"))
        db.flush()
        cur_turns = list(db.scalars(select(Turn).where(Turn.session_id == cur.id)).all())
        old3_turns = list(db.scalars(select(Turn).where(Turn.session_id == s_old3.id)).all())
        db.add(
            _suspected_obs(
                session_id=s_old3.id,
                turn_id=old3_turns[0].id,
                demoted_by=["votes"],
            )
        )
        db.add(
            _suspected_obs(
                session_id=s_old3.id,
                turn_id=old3_turns[1].id,
                demoted_by=["votes"],
            )
        )
        db.add(
            _suspected_obs(
                session_id=cur.id,
                turn_id=cur_turns[0].id,
                demoted_by=["votes"],
            )
        )
        db.commit()
        sid = cur.id
    assert learner.promote_or_demote(sid).promoted_ids == []


def test_promotion_rerun_no_duplicate_history(session_factory: sessionmaker[Session]) -> None:
    from datetime import UTC, datetime

    clock = FixedClock(datetime(2026, 6, 1, tzinfo=UTC))
    learner = LearnerService(session_factory, clock)
    with session_factory() as db:
        older = SessionRow(status="analyzed", started_at="2026-02-01T00:00:00Z")
        cur = SessionRow(status="analyzing", started_at="2026-03-01T00:00:00Z")
        db.add_all([older, cur])
        db.flush()
        db.add(Turn(session_id=older.id, idx=0, speaker="learner", text_display="a"))
        db.add(Turn(session_id=cur.id, idx=0, speaker="learner", text_display="b"))
        db.add(Turn(session_id=cur.id, idx=1, speaker="learner", text_display="c"))
        db.flush()
        cur_turns = list(db.scalars(select(Turn).where(Turn.session_id == cur.id)).all())
        old_tid = db.scalars(select(Turn).where(Turn.session_id == older.id)).one().id
        o1 = _suspected_obs(session_id=older.id, turn_id=old_tid, demoted_by=["votes"])
        o2 = _suspected_obs(session_id=cur.id, turn_id=cur_turns[0].id, demoted_by=["votes"])
        o3 = _suspected_obs(session_id=cur.id, turn_id=cur_turns[1].id, demoted_by=["votes"])
        db.add_all([o1, o2, o3])
        db.commit()
        sid = cur.id
    first = learner.promote_or_demote(sid)
    second = learner.promote_or_demote(sid)
    assert second.promoted_ids == []
    with session_factory() as db:
        for oid in first.promoted_ids:
            detail = json.loads(db.get(Observation, oid).detail_json or "{}")
            assert len(detail.get("history") or []) == 1


def test_promotion_requires_current_session_obs(
    session_factory: sessionmaker[Session],
) -> None:
    from datetime import UTC, datetime

    clock = FixedClock(datetime(2026, 6, 1, tzinfo=UTC))
    learner = LearnerService(session_factory, clock)
    with session_factory() as db:
        older = SessionRow(status="analyzed", started_at="2026-02-01T00:00:00Z")
        cur = SessionRow(status="analyzing", started_at="2026-03-01T00:00:00Z")
        db.add_all([older, cur])
        db.flush()
        db.add(Turn(session_id=older.id, idx=0, speaker="learner", text_display="a"))
        db.add(Turn(session_id=older.id, idx=1, speaker="learner", text_display="b"))
        db.flush()
        old_turns = list(db.scalars(select(Turn).where(Turn.session_id == older.id)).all())
        db.add(
            _suspected_obs(session_id=older.id, turn_id=old_turns[0].id, demoted_by=["votes"])
        )
        db.add(
            _suspected_obs(session_id=older.id, turn_id=old_turns[1].id, demoted_by=["votes"])
        )
        db.commit()
        sid = cur.id
    assert learner.promote_or_demote(sid).promoted_ids == []
