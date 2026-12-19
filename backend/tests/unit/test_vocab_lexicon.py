from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.analysis.persist import run_persist_stage
from backend.analysis.vocab import run_vocab_stage, select_lexicon_candidates
from backend.core.clock import FixedClock
from backend.core.config import load_settings
from backend.learner.concepts import default_concepts_path, load_concepts, sync_concepts
from backend.learner.service import LearnerService
from backend.storage.db import create_engine_for_settings, run_migrations
from backend.storage.models import LexiconItem, Profile, Turn, User
from backend.storage.models import Session as SessionRow


def _fake_lemma(token: str) -> str:
    low = token.lower()
    if low == "running":
        return "run"
    if low == "mitigate":
        return "mitigate"
    if low == "stakeholders":
        return "stakeholder"
    if low == "endeavor":
        return "endeavor"
    if low.endswith("s") and len(low) > 3:
        return low[:-1]
    return low


def _fake_zipf(lemma: str) -> float:
    known = {"rareword": 3.9, "commonword": 4.0, "mitigate": 3.5, "endeavor": 3.2}
    return known.get(lemma, 5.0)


def _learner_turn(
    *,
    turn_id: int,
    idx: int,
    text_display: str,
    text_verbatim: str | None = None,
) -> dict:
    return {
        "turn_id": turn_id,
        "idx": idx,
        "speaker": "learner",
        "text_display": text_display,
        "text_verbatim": text_verbatim if text_verbatim is not None else text_display,
    }


def _coach_turn(*, turn_id: int, idx: int, text: str) -> dict:
    return {
        "turn_id": turn_id,
        "idx": idx,
        "speaker": "coach",
        "text_display": text,
        "text_verbatim": text,
    }


def test_at_most_eight_gaps_before_above_level() -> None:
    session_turns = [
        _learner_turn(turn_id=1, idx=0, text_display="How do you say hello"),
        _learner_turn(turn_id=2, idx=1, text_display="What is the word for cat"),
        _learner_turn(turn_id=3, idx=2, text_display="rareword rareword rareword"),
    ]
    candidates, missing = select_lexicon_candidates(
        session_turns=session_turns,
        confirmed_spans=[],
        function_words=frozenset(),
        lemma_band_map={"rareword": "B2"},
        self_level_norm="B1",
        lemmatize=_fake_lemma,
        zipf=_fake_zipf,
        max_candidates=8,
        resources_missing=False,
    )
    assert missing is False
    assert len(candidates) <= 8
    gap_idxs = [i for i, c in enumerate(candidates) if c["source"] == "gap"]
    above_idxs = [i for i, c in enumerate(candidates) if c["source"] == "above_level"]
    assert gap_idxs and above_idxs
    assert max(gap_idxs) < min(above_idxs)


def test_gap_without_verbatim_still_candidate() -> None:
    session_turns = [
        _learner_turn(
            turn_id=1,
            idx=0,
            text_display="How do you say this",
            text_verbatim="",
        ),
    ]
    candidates, _ = select_lexicon_candidates(
        session_turns=session_turns,
        confirmed_spans=[],
        function_words=frozenset(),
        lemma_band_map={},
        self_level_norm="B1",
        lemmatize=_fake_lemma,
        zipf=_fake_zipf,
        resources_missing=False,
    )
    assert len(candidates) == 1
    assert candidates[0]["source"] == "gap"
    assert candidates[0]["lemma"] == "how do you say"


def test_above_level_dropped_without_verbatim_lemma() -> None:
    session_turns = [
        _learner_turn(
            turn_id=1,
            idx=0,
            text_display="mitigate risk",
            text_verbatim="avoid risk",
        ),
    ]
    candidates, _ = select_lexicon_candidates(
        session_turns=session_turns,
        confirmed_spans=[],
        function_words=frozenset(),
        lemma_band_map={"mitigate": "C1"},
        self_level_norm="B1",
        lemmatize=_fake_lemma,
        zipf=_fake_zipf,
        resources_missing=False,
    )
    assert candidates == []


def test_above_level_dropped_for_function_word() -> None:
    session_turns = [
        _learner_turn(
            turn_id=1,
            idx=0,
            text_display="about the topic",
            text_verbatim="about the topic",
        ),
    ]
    candidates, _ = select_lexicon_candidates(
        session_turns=session_turns,
        confirmed_spans=[],
        function_words=frozenset({"about"}),
        lemma_band_map={"topic": "B2"},
        self_level_norm="B1",
        lemmatize=_fake_lemma,
        zipf=_fake_zipf,
        resources_missing=False,
    )
    assert len(candidates) == 1
    assert candidates[0]["lemma"] == "topic"


def test_mid_sentence_capital_name_dropped() -> None:
    session_turns = [
        _learner_turn(
            turn_id=1,
            idx=0,
            text_display="I met Ahmed yesterday",
            text_verbatim="I met Ahmed yesterday",
        ),
    ]
    candidates, _ = select_lexicon_candidates(
        session_turns=session_turns,
        confirmed_spans=[],
        function_words=frozenset(),
        lemma_band_map={"ahmed": "B2"},
        self_level_norm="B1",
        lemmatize=_fake_lemma,
        zipf=_fake_zipf,
        resources_missing=False,
    )
    assert candidates == []


def test_sentence_initial_capital_not_name_rule() -> None:
    session_turns = [
        _learner_turn(
            turn_id=1,
            idx=0,
            text_display="Mitigate the risk",
            text_verbatim="Mitigate the risk",
        ),
    ]
    candidates, _ = select_lexicon_candidates(
        session_turns=session_turns,
        confirmed_spans=[],
        function_words=frozenset(),
        lemma_band_map={"mitigate": "C1"},
        self_level_norm="B1",
        lemmatize=_fake_lemma,
        zipf=_fake_zipf,
        resources_missing=False,
    )
    assert len(candidates) == 1
    assert candidates[0]["lemma"] == "mitigate"


def test_sentence_final_mitigate_strips_punctuation_for_band() -> None:
    session_turns = [
        _learner_turn(
            turn_id=1,
            idx=0,
            text_display="We should mitigate.",
            text_verbatim="We should mitigate.",
        ),
    ]
    candidates, _ = select_lexicon_candidates(
        session_turns=session_turns,
        confirmed_spans=[],
        function_words=frozenset({"we", "should"}),
        lemma_band_map={"mitigate": "C1"},
        self_level_norm="B1",
        lemmatize=_fake_lemma,
        zipf=_fake_zipf,
        resources_missing=False,
    )
    assert len(candidates) == 1
    assert candidates[0]["lemma"] == "mitigate"
    assert candidates[0]["cefr_band"] == "C1"
    assert candidates[0]["zipf"] is None


def test_ellipsis_token_skipped_despite_low_zipf() -> None:
    session_turns = [
        _learner_turn(turn_id=1, idx=0, text_display="...", text_verbatim="..."),
    ]
    candidates, _ = select_lexicon_candidates(
        session_turns=session_turns,
        confirmed_spans=[],
        function_words=frozenset(),
        lemma_band_map={},
        self_level_norm="B1",
        lemmatize=_fake_lemma,
        zipf=lambda _lemma: 3.0,
        resources_missing=False,
    )
    assert candidates == []


def test_confirmed_span_overlap_drops_token() -> None:
    session_turns = [
        _learner_turn(
            turn_id=1,
            idx=0,
            text_display="mitigate risk",
            text_verbatim="mitigate risk",
        ),
    ]
    # "mitigate" starts at 0 ends at 8 in token_spans
    confirmed = [(1, 0, 5)]
    candidates, _ = select_lexicon_candidates(
        session_turns=session_turns,
        confirmed_spans=confirmed,
        function_words=frozenset(),
        lemma_band_map={"mitigate": "C1", "risk": "B2"},
        self_level_norm="B1",
        lemmatize=_fake_lemma,
        zipf=_fake_zipf,
        resources_missing=False,
    )
    lemmas = {c["lemma"] for c in candidates}
    assert "mitigate" not in lemmas
    assert "risk" in lemmas


def test_previous_coach_turn_blocks_lemma() -> None:
    session_turns = [
        _coach_turn(turn_id=10, idx=0, text="Let's discuss mitigate plans"),
        _learner_turn(
            turn_id=1,
            idx=1,
            text_display="mitigate is important",
            text_verbatim="mitigate is important",
        ),
    ]
    candidates, _ = select_lexicon_candidates(
        session_turns=session_turns,
        confirmed_spans=[],
        function_words=frozenset(),
        lemma_band_map={"mitigate": "C1", "important": "B2"},
        self_level_norm="B1",
        lemmatize=_fake_lemma,
        zipf=_fake_zipf,
        resources_missing=False,
    )
    assert all(c["lemma"] != "mitigate" for c in candidates)
    assert any(c["lemma"] == "important" for c in candidates)


def test_missing_tsv_resources_missing_gaps_only() -> None:
    session_turns = [
        _learner_turn(
            turn_id=1,
            idx=0,
            text_display="how to say it",
            text_verbatim="how to say it",
        ),
        _learner_turn(turn_id=2, idx=1, text_display="mitigate", text_verbatim="mitigate"),
    ]
    candidates, missing = select_lexicon_candidates(
        session_turns=session_turns,
        confirmed_spans=[],
        function_words=frozenset(),
        lemma_band_map=None,
        self_level_norm="B1",
        lemmatize=_fake_lemma,
        zipf=_fake_zipf,
        resources_missing=True,
    )
    assert missing is True
    assert len(candidates) == 1
    assert candidates[0]["source"] == "gap"


def test_zipf_qualifies_below_four() -> None:
    session_turns = [
        _learner_turn(turn_id=1, idx=0, text_display="rareword", text_verbatim="rareword"),
    ]
    candidates, _ = select_lexicon_candidates(
        session_turns=session_turns,
        confirmed_spans=[],
        function_words=frozenset(),
        lemma_band_map={},
        self_level_norm="B1",
        lemmatize=_fake_lemma,
        zipf=_fake_zipf,
        resources_missing=False,
    )
    assert len(candidates) == 1
    assert candidates[0]["zipf"] == 3.9
    assert candidates[0]["cefr_band"] is None


def test_zipf_four_does_not_qualify() -> None:
    session_turns = [
        _learner_turn(turn_id=1, idx=0, text_display="commonword", text_verbatim="commonword"),
    ]
    candidates, _ = select_lexicon_candidates(
        session_turns=session_turns,
        confirmed_spans=[],
        function_words=frozenset(),
        lemma_band_map={},
        self_level_norm="B1",
        lemmatize=_fake_lemma,
        zipf=_fake_zipf,
        resources_missing=False,
    )
    assert candidates == []


def test_map_row_at_or_below_self_no_zipf_fallback() -> None:
    session_turns = [
        _learner_turn(turn_id=1, idx=0, text_display="rareword", text_verbatim="rareword"),
    ]
    candidates, _ = select_lexicon_candidates(
        session_turns=session_turns,
        confirmed_spans=[],
        function_words=frozenset(),
        lemma_band_map={"rareword": "A1"},
        self_level_norm="B1",
        lemmatize=_fake_lemma,
        zipf=lambda _lemma: 3.0,
        resources_missing=False,
    )
    assert candidates == []


def test_b2_row_intermediate_self_qualifies() -> None:
    session_turns = [
        _learner_turn(turn_id=1, idx=0, text_display="endeavor", text_verbatim="endeavor"),
    ]
    candidates, _ = select_lexicon_candidates(
        session_turns=session_turns,
        confirmed_spans=[],
        function_words=frozenset(),
        lemma_band_map={"endeavor": "B2"},
        self_level_norm="B1",
        lemmatize=_fake_lemma,
        zipf=_fake_zipf,
        resources_missing=False,
    )
    assert len(candidates) == 1
    assert candidates[0]["cefr_band"] == "B2"
    assert candidates[0]["zipf"] is None


def test_null_self_level_no_above_level() -> None:
    session_turns = [
        _learner_turn(
            turn_id=1,
            idx=0,
            text_display="how to say cat",
            text_verbatim="how to say cat",
        ),
        _learner_turn(turn_id=2, idx=1, text_display="endeavor", text_verbatim="endeavor"),
    ]
    candidates, _ = select_lexicon_candidates(
        session_turns=session_turns,
        confirmed_spans=[],
        function_words=frozenset(),
        lemma_band_map={"endeavor": "B2"},
        self_level_norm=None,
        lemmatize=_fake_lemma,
        zipf=_fake_zipf,
        resources_missing=False,
    )
    assert len(candidates) == 1
    assert candidates[0]["source"] == "gap"


def _write_minimal_cefr_band(data_dir: Path) -> None:
    path = data_dir / "resources" / "cefrj" / "lemma_band.tsv"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("lemma\tband\nendeavor\tB2\n", encoding="utf-8")


@pytest.fixture
def session_factory() -> sessionmaker[Session]:
    settings = load_settings()
    run_migrations(settings)
    engine = create_engine_for_settings(settings)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with factory() as db:
        sync_concepts(db, load_concepts(default_concepts_path()))
    yield factory
    engine.dispose()


def test_persist_proposes_lexicon_once(
    session_factory: sessionmaker[Session],
) -> None:
    settings = load_settings()
    clock = FixedClock(datetime(2026, 6, 1, 12, tzinfo=UTC))
    learner = LearnerService(session_factory, clock)
    with session_factory() as db:
        user = User(created_at="2026-06-01T12:00:00Z")
        db.add(user)
        db.flush()
        db.add(Profile(user_id=user.id, self_level="intermediate"))
        s = SessionRow(mode="conversation", status="analyzing", user_id=user.id)
        db.add(s)
        db.flush()
        db.add(
            Turn(
                session_id=s.id,
                idx=0,
                speaker="learner",
                text_display="stakeholders matter",
                text_verbatim="stakeholders matter",
            )
        )
        db.commit()
        sid = s.id
        user_id = user.id
        turn = db.scalars(select(Turn).where(Turn.session_id == sid)).first()
        assert turn is not None
        tid = turn.id

    stage8 = {
        "distinct_words": 2,
        "new_words": [],
        "first_session": True,
        "overused": [],
        "gaps": [],
        "version": "voc.v1",
        "resources_missing": False,
        "candidates": [
            {
                "lemma": "stakeholder",
                "source": "above_level",
                "turn_id": tid,
                "cefr_band": "B2",
                "zipf": None,
            }
        ],
    }
    stage4 = {"sentences": [], "turns": []}
    stage5 = {"edits": []}
    stage6 = {"findings": []}

    first = run_persist_stage(
        session_factory=session_factory,
        learner=learner,
        session_id=sid,
        stage4=stage4,
        stage5=stage5,
        stage6=stage6,
        stage8=stage8,
        grammar=settings.grammar,
        gmap_version="gmap.v1",
    )
    assert first.get("lexicon_proposed") == 1

    second = run_persist_stage(
        session_factory=session_factory,
        learner=learner,
        session_id=sid,
        stage4=stage4,
        stage5=stage5,
        stage6=stage6,
        stage8=stage8,
        grammar=settings.grammar,
        gmap_version="gmap.v1",
    )
    assert second.get("lexicon_proposed") == 0

    with session_factory() as db:
        rows = db.scalars(
            select(LexiconItem).where(
                LexiconItem.user_id == user_id,
                LexiconItem.lemma == "stakeholder",
            ),
        ).all()
        assert len(rows) == 1


def test_run_vocab_stage_uses_level_estimate_for_above_level(
    session_factory: sessionmaker[Session],
) -> None:
    with session_factory() as db:
        user = User(created_at="2026-06-01T12:00:00Z")
        db.add(user)
        db.flush()
        db.add(
            Profile(
                user_id=user.id,
                self_level=None,
                level_estimate="intermediate",
            ),
        )
        s = SessionRow(mode="conversation", status="analyzing", user_id=user.id)
        db.add(s)
        db.flush()
        db.add(
            Turn(
                session_id=s.id,
                idx=0,
                speaker="learner",
                text_display="We should endeavor together.",
                text_verbatim="We should endeavor together.",
            ),
        )
        db.commit()
        sid = s.id
        turn = db.scalars(select(Turn).where(Turn.session_id == sid)).first()
        assert turn is not None
        tid = int(turn.id)
    stage1 = {
        "turns": [
            {
                "turn_id": tid,
                "idx": 0,
                "tokens": ["endeavor", "together"],
                "filler_count": 0,
            },
        ],
    }
    settings = load_settings()
    _write_minimal_cefr_band(settings.data_dir)
    out = run_vocab_stage(
        stage1,
        session_factory=session_factory,
        session_id=sid,
        new_words_max=5,
        data_dir=settings.data_dir,
    )
    above = [c for c in out.get("candidates") or [] if c.get("source") == "above_level"]
    assert above, (
        "level_estimate (B1) should allow above-level candidates; "
        f"resources_missing={out.get('resources_missing')} candidates={out.get('candidates')}"
    )


def test_run_vocab_stage_b1_fallback_when_levels_unset(
    session_factory: sessionmaker[Session],
) -> None:
    with session_factory() as db:
        user = User(created_at="2026-06-01T12:00:00Z")
        db.add(user)
        db.flush()
        db.add(Profile(user_id=user.id, self_level=None, level_estimate=None))
        s = SessionRow(mode="conversation", status="analyzing", user_id=user.id)
        db.add(s)
        db.flush()
        db.add(
            Turn(
                session_id=s.id,
                idx=0,
                speaker="learner",
                text_display="We should endeavor together.",
                text_verbatim="We should endeavor together.",
            ),
        )
        db.commit()
        sid = s.id
        turn = db.scalars(select(Turn).where(Turn.session_id == sid)).first()
        assert turn is not None
        tid = int(turn.id)
    stage1 = {
        "turns": [
            {
                "turn_id": tid,
                "idx": 0,
                "tokens": ["endeavor", "together"],
                "filler_count": 0,
            },
        ],
    }
    settings = load_settings()
    _write_minimal_cefr_band(settings.data_dir)
    out = run_vocab_stage(
        stage1,
        session_factory=session_factory,
        session_id=sid,
        new_words_max=5,
        data_dir=settings.data_dir,
    )
    above = [c for c in out.get("candidates") or [] if c.get("source") == "above_level"]
    assert above, "B1 selection fallback should still propose above-level words"