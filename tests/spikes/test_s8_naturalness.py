"""Tests for S8 spike helpers (no Ollama)."""

from __future__ import annotations

import json
from pathlib import Path

from spikes.s8_naturalness import load_items, parse_rewrite, run_spike
from spikes.timing import percentile_nearest_rank


def test_percentile_nearest_rank_uses_percent_not_fraction() -> None:
    durations = [1.33, 1.5, 1.95, 2.1, 8.0]
    p50 = percentile_nearest_rank(durations, 50)
    assert p50 != min(durations)
    assert p50 == 1.95


def test_parse_rewrite_none_and_sentence() -> None:
    assert parse_rewrite(json.dumps({"rewrite": "none"}), item_id="x") is None
    assert (
        parse_rewrite(json.dumps({"rewrite": "I will call you tonight."}), item_id="x")
        == "I will call you tonight."
    )
    assert parse_rewrite("not json", item_id="x") is None


def test_load_items_jsonl(tmp_path: Path) -> None:
    path = tmp_path / "items.jsonl"
    path.write_text(
        json.dumps({"id": "s8_001", "text": "Hello there.", "category": "control"}) + "\n",
        encoding="utf-8",
    )
    items = load_items(path)
    assert len(items) == 1
    assert items[0].id == "s8_001"


def test_dry_run_writes_ratings_template(tmp_path: Path, monkeypatch) -> None:
    items_path = tmp_path / "items.jsonl"
    items_path.write_text(
        json.dumps({"id": "s8_001", "text": "I will do a call.", "category": "unnatural"})
        + "\n",
        encoding="utf-8",
    )
    out = tmp_path / "s8"
    monkeypatch.setattr("spikes.s8_naturalness.OUT_DIR", out)
    monkeypatch.setattr("spikes.s8_naturalness.RATINGS_CSV", out / "ratings.csv")
    code = run_spike(
        items_path=items_path,
        model="qwen3:4b-instruct",
        limit=None,
        dry_run=True,
    )
    assert code == 0
    assert (out / "ratings.csv").is_file()