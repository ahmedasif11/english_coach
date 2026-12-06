from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from backend.app.core.config import load_settings
from backend.app.storage.db import create_engine_for_settings, run_migrations
from backend.app.storage.models import Session as SessionRow
from backend.app.storage.models import Turn
from backend.app.storage.search import search_turn_ids


def test_search_turn_ids_plain_query() -> None:
    settings = load_settings()
    run_migrations(settings)
    engine = create_engine_for_settings(settings)
    factory = sessionmaker(bind=engine, autoflush=False)
    try:
        with factory() as db:
            sess = SessionRow(mode="conversation", status="active")
            db.add(sess)
            db.flush()
            db.add(
                Turn(session_id=sess.id, idx=0, speaker="learner", text_display="quick brown fox")
            )
            db.add(
                Turn(session_id=sess.id, idx=1, speaker="learner", text_display="lazy dog sleeps")
            )
            db.commit()
            fox_id = db.scalars(
                select(Turn.id).where(Turn.text_display == "quick brown fox")
            ).one()
        with factory() as db:
            assert search_turn_ids(db, "brown fox") == [fox_id]
    finally:
        engine.dispose()
