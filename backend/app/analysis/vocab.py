"""Stage 8: basic vocabulary metrics (deterministic, voc.v1)."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.app.analysis.divergence import normalize
from backend.app.storage.models import Session as SessionRow
from backend.app.storage.models import Turn

_GAP_PHRASES: tuple[str, ...] = (
    "how do you say",
    "how to say",
    "what do you call",
    "what's the word",
    "what is the word",
    "i don't know the word",
    "i forgot the word",
)

_ALPHA_RE = re.compile(r"^[a-z]+$")

_STOPWORDS: tuple[str, ...] = (
    "a", "about", "above", "after", "again", "against", "all", "am", "an", "and", "any", "are",
    "as", "at", "be", "because", "been", "before", "being", "below", "between", "both", "but",
    "by", "can", "could", "did", "do", "does", "doing", "done", "down", "during", "each", "few",
    "for", "from", "further", "had", "has", "have", "having", "he", "her", "here", "hers",
    "herself", "him", "himself", "his", "how", "i", "if", "in", "into", "is", "it", "its",
    "itself", "just", "me", "more", "most", "my", "myself", "no", "nor", "not", "now", "of",
    "off", "on", "once", "only", "or", "other", "our", "ours", "ourselves", "out", "over",
    "own", "same", "she", "should", "so", "some", "such", "than", "that", "the", "their",
    "them", "themselves", "then", "there", "these", "they", "this", "those", "through", "to",
    "too", "under", "until", "up", "very", "was", "we", "were", "what", "when", "where",
    "which", "while", "who", "whom", "why", "with", "would", "you", "your", "yours",
    "yourself", "yourselves", "will", "shall", "might", "must", "may", "also", "still",
    "already", "even", "well", "really", "don't", "didn't", "won't", "wouldn't", "can't",
    "couldn't", "isn't", "aren't", "wasn't", "weren't", "haven't", "hasn't", "hadn't",
    "doesn't",
)
STOPWORDS: frozenset[str] = frozenset(_STOPWORDS)


def _session_tokens_from_db(
    session_factory: sessionmaker[Session],
    session_id: int,
) -> set[str]:
    tokens: set[str] = set()
    with session_factory() as db:
        turns = db.scalars(
            select(Turn)
            .where(Turn.session_id == session_id, Turn.speaker == "learner")
            .order_by(Turn.idx)
        ).all()
        for t in turns:
            norm = normalize(t.text_display or "")
            for tok in norm.split():
                if tok:
                    tokens.add(tok)
    return tokens


def _earlier_analyzed_sessions(
    session_factory: sessionmaker[Session],
    session_id: int,
) -> list[int]:
    with session_factory() as db:
        current = db.get(SessionRow, session_id)
        if current is None or not current.started_at:
            return []
        rows = db.scalars(
            select(SessionRow)
            .where(
                SessionRow.status == "analyzed",
                SessionRow.id != session_id,
                SessionRow.started_at < current.started_at,
            )
            .order_by(SessionRow.started_at.desc())
        ).all()
        return [int(r.id) for r in rows]


def _gap_matches(text: str) -> str | None:
    low = (text or "").lower()
    for phrase in _GAP_PHRASES:
        if phrase in low:
            return phrase
    return None


def run_vocab_stage(
    stage1: dict[str, Any],
    *,
    session_factory: sessionmaker[Session],
    session_id: int,
    new_words_max: int,
) -> dict[str, Any]:
    turns = list(stage1.get("turns") or [])
    all_tokens: list[str] = []
    turn_texts: dict[int, str] = {}
    with session_factory() as db:
        db_turns = db.scalars(
            select(Turn).where(Turn.session_id == session_id, Turn.speaker == "learner")
        ).all()
        turn_texts = {int(t.id): t.text_display or "" for t in db_turns}
    for row in turns:
        tokens = list(row.get("tokens") or [])
        all_tokens.extend(tokens)

    distinct = len(set(all_tokens))
    earlier_ids = _earlier_analyzed_sessions(session_factory, session_id)
    first_session = not earlier_ids

    seen_prior: set[str] = set()
    for sid in earlier_ids:
        seen_prior.update(_session_tokens_from_db(session_factory, sid))

    new_words: list[dict[str, Any]] = []
    seen_new: set[str] = set()
    for row in turns:
        turn_id = int(row["turn_id"])
        for tok in row.get("tokens") or []:
            if len(new_words) >= new_words_max:
                break
            if not _ALPHA_RE.match(tok) or len(tok) < 4:
                continue
            if tok in STOPWORDS:
                continue
            if tok in seen_prior or tok in seen_new:
                continue
            seen_new.add(tok)
            new_words.append({"word": tok, "turn_id": turn_id})
        if len(new_words) >= new_words_max:
            break

    word_count = len(all_tokens)
    counts = Counter(
        t for t in all_tokens if t not in STOPWORDS and len(t) >= 3
    )
    threshold = max(5, int(0.03 * word_count)) if word_count else 5
    overused = [
        {"word": w, "count": c}
        for w, c in counts.most_common()
        if c >= threshold
    ][:5]

    gaps: list[dict[str, Any]] = []
    for row in turns:
        turn_id = int(row["turn_id"])
        text = turn_texts.get(turn_id, "")
        phrase = _gap_matches(text)
        if phrase:
            gaps.append({"turn_id": turn_id, "phrase": phrase})

    return {
        "distinct_words": distinct,
        "new_words": new_words,
        "first_session": first_session,
        "overused": overused,
        "gaps": gaps,
        "version": "voc.v1",
    }


def vocab_new_word_count(vocab_checkpoint: dict[str, Any]) -> int:
    nw = vocab_checkpoint.get("new_words")
    if isinstance(nw, list):
        return len(nw)
    return 0
