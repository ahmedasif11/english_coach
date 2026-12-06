from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.orm import Session


def search_turn_ids(db: Session, query: str) -> list[int]:
    """Full-text search over turn display text (Postgres tsvector)."""
    rows = db.execute(
        text(
            "SELECT id FROM turn "
            "WHERE text_search @@ plainto_tsquery('english', :q) "
            "ORDER BY id"
        ),
        {"q": query},
    ).scalars()
    return list(rows)
