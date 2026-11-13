from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.app.analysis.vocab import STOPWORDS, run_vocab_stage
from backend.app.core.config import load_settings
from backend.app.storage.db import create_engine_for_path, database_path, run_migrations
from backend.app.storage.models import Session as SessionRow
from backend.app.storage.models import Turn


@pytest.fixture
def session_factory() -> sessionmaker[Session]:
    settings = load_settings()
    run_migrations(settings)
    engine = create_engine_for_path(database_path(settings))
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    yield factory
    engine.dispose()


def test_vocab_first_session_and_stopwords(session_factory: sessionmaker[Session]) -> None:
    with session_factory() as db:
        s = SessionRow(mode="conversation", status="analyzing")
        db.add(s)
        db.flush()
        db.add(Turn(session_id=s.id, idx=0, speaker="learner", text_display="about the garden"))
        db.commit()
        sid = s.id
    stage1 = {
        "turns": [
            {"turn_id": 1, "idx": 0, "tokens": ["about", "the", "garden"], "filler_count": 0}
        ]
    }
    out = run_vocab_stage(
        stage1,
        session_factory=session_factory,
        session_id=sid,
        new_words_max=20,
    )
    assert out["first_session"] is True
    assert "the" in STOPWORDS
    assert any(w["word"] == "garden" for w in out["new_words"])


def test_vocab_new_words_from_prior_session(session_factory: sessionmaker[Session]) -> None:
    with session_factory() as db:
        old = SessionRow(mode="conversation", status="analyzed", started_at="2026-01-01T00:00:00Z")
        db.add(old)
        db.flush()
        db.add(
            Turn(
                session_id=old.id,
                idx=0,
                speaker="learner",
                text_display="hello world",
            )
        )
        cur = SessionRow(
            mode="conversation",
            status="analyzing",
            started_at="2026-01-02T00:00:00Z",
        )
        db.add(cur)
        db.flush()
        db.add(
            Turn(
                session_id=cur.id,
                idx=0,
                speaker="learner",
                text_display="magnificent butterflies arrived",
            )
        )
        db.commit()
        cur_id = cur.id
    with session_factory() as db:
        t = db.scalars(
            select(Turn).where(Turn.session_id == cur_id, Turn.speaker == "learner")
        ).first()
        assert t is not None
        tid = t.id
    stage1 = {
        "turns": [
            {
                "turn_id": tid,
                "idx": 0,
                "tokens": ["magnificent", "butterflies", "arrived"],
                "filler_count": 0,
            }
        ]
    }
    out = run_vocab_stage(
        stage1,
        session_factory=session_factory,
        session_id=cur_id,
        new_words_max=20,
    )
    assert out["first_session"] is False
    assert any(w["word"] == "magnificent" for w in out["new_words"])


def test_vocab_gap_and_overused(session_factory: sessionmaker[Session]) -> None:
    with session_factory() as db:
        s = SessionRow(mode="conversation", status="analyzing")
        db.add(s)
        db.flush()
        db.add(
            Turn(
                session_id=s.id,
                idx=0,
                speaker="learner",
                text_display="How do you say this in English",
            )
        )
        db.commit()
        sid = s.id
        turn_row = db.scalars(select(Turn).where(Turn.session_id == sid)).first()
        assert turn_row is not None
        tid = turn_row.id
    tokens = ["planet"] * 10
    stage1 = {
        "turns": [
            {
                "turn_id": tid,
                "idx": 0,
                "tokens": tokens,
                "filler_count": 0,
            }
        ]
    }
    out = run_vocab_stage(
        stage1,
        session_factory=session_factory,
        session_id=sid,
        new_words_max=20,
    )
    assert out["gaps"] and out["gaps"][0]["phrase"] == "how do you say"
    assert out["overused"] and out["overused"][0]["word"] == "planet"
