from __future__ import annotations

from pathlib import Path

import pytest

from backend.conversation.history import TurnRowView, rebuild_from_rows
from backend.voice.text_live import clean_text_live

_REPO_ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize(
    ("raw", "want"),
    [
        ("um I went uh there", "I went there"),
        ("I I went", "I went"),
        ("to the to the store", "to the store"),
        ("w we went", "we went"),
        ("to total is fine", "to total is fine"),
        ("walked walking", "walked walking"),
        ("wanted want", "wanted want"),
    ],
)
def test_clean_text_live_table(raw: str, want: str) -> None:
    assert clean_text_live(raw) == want


def test_clean_text_live_empty_result_returns_raw() -> None:
    assert clean_text_live("um uh er") == "um uh er"


def test_clean_text_live_typed_passthrough() -> None:
    text = "Hello there."
    assert clean_text_live(text) == text


def test_history_falls_back_to_text_display_when_text_live_null() -> None:
    rows = [
        TurnRowView(0, "coach", "Hi"),
        TurnRowView(1, "learner", "raw only", text_live=None),
        TurnRowView(2, "coach", "Great"),
    ]
    hist = rebuild_from_rows(rows)
    assert hist.pairs == [("raw only", "Great")]


def test_history_prefers_text_live_for_learner() -> None:
    rows = [
        TurnRowView(0, "coach", "Hi"),
        TurnRowView(1, "learner", "um I I went", text_live="I went"),
        TurnRowView(2, "coach", "Nice"),
    ]
    hist = rebuild_from_rows(rows)
    assert hist.pairs == [("I went", "Nice")]


def test_analysis_learner_review_never_read_text_live() -> None:
    roots = (
        _REPO_ROOT / "backend" / "analysis",
        _REPO_ROOT / "backend" / "learner",
    )
    for root in roots:
        for path in root.rglob("*.py"):
            text = path.read_text(encoding="utf-8")
            assert "text_live" not in text, path