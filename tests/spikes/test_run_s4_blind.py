from spikes.run_s4_blind import (
    assemble_rate_replies,
    checkpoint_key,
    spot_check_replies,
)
from spikes.s4_common import FakeS4LlmRunner, reply_metrics


def test_checkpoint_key_format() -> None:
    assert checkpoint_key("d01", "gemma3:4b", 2) == "d01|gemma3:4b|2"


def test_assemble_rate_replies_sorts_turns() -> None:
    rows = [
        {"dialogue_id": "d01", "blind_label": "A", "turn_index": 1, "text": "b"},
        {"dialogue_id": "d01", "blind_label": "A", "turn_index": 0, "text": "a"},
    ]
    grouped = assemble_rate_replies(rows)
    assert grouped["d01"]["A"][0]["text"] == "a"


def test_spot_check_flags_correction() -> None:
    rows = [
        {
            "dialogue_id": "d01",
            "turn_index": 0,
            "blind_label": "B",
            "think_leak_count": 0,
            "contains_explicit_correction": True,
            "contains_markdown_or_emoji": False,
            "word_count": 12,
        }
    ]
    notes = spot_check_replies(rows, n=1)
    assert "explicit_correction" in notes[0]["issues"]


def test_fake_runner_metrics() -> None:
    runner = FakeS4LlmRunner()
    text, stats = runner.generate("gemma3:4b", "User: hi\nAssistant:", seed=1)
    m = reply_metrics(text)
    assert m["word_count"] > 0
    assert stats["eval_count"] >= 0
