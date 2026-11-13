from __future__ import annotations

from backend.app.conversation.history import ConversationHistory, TurnRowView, rebuild_from_rows


def test_block_truncation_drops_six_pairs_and_reports_reset() -> None:
    hist = ConversationHistory(system_text="SYS", pairs=[])
    long = "word " * 50
    for i in range(8):
        hist.append_pair(f"user{i}-{long}", f"coach{i}-{long}")
    reset = hist.truncate_if_needed(history_token_budget=900, truncate_block_turns=6)
    assert reset is True
    assert len(hist.pairs) == 2


def test_rebuild_from_rows_greeting_and_skip_null() -> None:
    rows = [
        TurnRowView(0, "coach", "Hello there!"),
        TurnRowView(1, "learner", "Hi"),
        TurnRowView(2, "coach", None),
        TurnRowView(3, "coach", "Nice to meet you."),
    ]
    hist = rebuild_from_rows(rows)
    assert hist.leading_assistant == "Hello there!"
    assert ("Hi", "Nice to meet you.") in hist.pairs
