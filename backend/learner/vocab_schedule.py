"""FSRS wrapper (ADR-027): the only module that imports the fsrs package."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from fsrs import Card, Rating, Scheduler, State

_scheduler = Scheduler()


class VocabRating(Enum):
    AGAIN = "again"
    HARD = "hard"
    GOOD = "good"


_RATING_TO_FSRS = {
    VocabRating.AGAIN: Rating.Again,
    VocabRating.HARD: Rating.Hard,
    VocabRating.GOOD: Rating.Good,
}


@dataclass(frozen=True)
class VocabCard:
    due: datetime | None
    stability: float | None
    difficulty: float | None
    state: int | None
    last_review: datetime | None


def new_card() -> VocabCard:
    return _from_fsrs(Card())


def review_card(card: VocabCard, rating: VocabRating) -> VocabCard:
    fsrs_card = _to_fsrs(card)
    updated, _log = _scheduler.review_card(fsrs_card, _RATING_TO_FSRS[rating])
    return _from_fsrs(updated)


def outcome_to_rating(*, correct: bool, hinted: bool) -> VocabRating:
    if not correct:
        return VocabRating.AGAIN
    if hinted:
        return VocabRating.HARD
    return VocabRating.GOOD


def _from_fsrs(card: Card) -> VocabCard:
    state_val = int(card.state.value) if card.state is not None else None
    return VocabCard(
        due=card.due,
        stability=card.stability,
        difficulty=card.difficulty,
        state=state_val,
        last_review=card.last_review,
    )


def _to_fsrs(card: VocabCard) -> Card:
    fsrs_card = Card()
    if card.due is not None:
        fsrs_card.due = card.due
    if card.stability is not None:
        fsrs_card.stability = card.stability
    if card.difficulty is not None:
        fsrs_card.difficulty = card.difficulty
    if card.state is not None:
        fsrs_card.state = State(card.state)
    if card.last_review is not None:
        fsrs_card.last_review = card.last_review
    return fsrs_card