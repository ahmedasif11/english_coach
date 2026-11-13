from __future__ import annotations

import json

from backend.app.analysis.fluency import _mtld_direction, mtld, run_fluency_stage
from backend.app.core.config import load_settings


def test_fluency_rates_pauses_and_runs() -> None:
    words_json = json.dumps(
        [
            {"w": "i", "start_ms": 0, "end_ms": 200, "conf": 0.9},
            {"w": "um", "start_ms": 200, "end_ms": 400, "conf": 0.9},
            {"w": "like", "start_ms": 450, "end_ms": 700, "conf": 0.9},
            {"w": "cats", "start_ms": 2000, "end_ms": 2400, "conf": 0.9},
        ]
    )
    stage1 = {
        "turns": [
            {
                "turn_id": 1,
                "idx": 0,
                "tokens": ["i", "like", "cats"],
                "filler_count": 1,
                "words_json": words_json,
            }
        ]
    }
    settings = load_settings().fluency
    out = run_fluency_stage(stage1, settings=settings)
    m = out["metrics"]
    assert out["version"] == "flu.v1"
    assert m["words"] == 3
    assert m["timed_words"] == 3
    assert m["speech_rate_wpm"] is not None
    assert m["articulation_rate_wpm"] is not None
    assert m["pauses_per_min"] is not None
    assert m["longest_run"] >= 1


def test_fluency_repetition_and_mtld_null() -> None:
    stage1 = {
        "turns": [
            {
                "turn_id": 1,
                "idx": 0,
                "tokens": ["i", "i", "go"],
                "filler_count": 0,
                "words_json": None,
            }
        ]
    }
    out = run_fluency_stage(stage1, settings=load_settings().fluency)
    m = out["metrics"]
    assert m["repetitions_per_100w"] == 33.3
    assert m["mtld"] is None
    assert m["untimed_turns"] == 1


def test_mtld_mccarthy_jarvis_short_list() -> None:
    # [a,b,a]: forward score 3/1; reverse identical; MTLD = 3.0
    tokens = ["a", "b", "a"]
    assert _mtld_direction(tokens) == 3.0
    assert mtld(tokens) == 3.0


def test_filler_does_not_break_run() -> None:
    words_json = json.dumps(
        [
            {"w": "I", "start_ms": 0, "end_ms": 100, "conf": 0.9},
            {"w": "um", "start_ms": 100, "end_ms": 200, "conf": 0.9},
            {"w": "went", "start_ms": 200, "end_ms": 400, "conf": 0.9},
        ]
    )
    stage1 = {
        "turns": [
            {
                "turn_id": 1,
                "idx": 0,
                "tokens": ["i", "went"],
                "filler_count": 1,
                "words_json": words_json,
            }
        ]
    }
    m = run_fluency_stage(stage1, settings=load_settings().fluency)["metrics"]
    assert m["longest_run"] == 2
    assert m["pauses_per_min"] in (None, 0.0)


def test_articulation_rate_exceeds_speech_with_pause() -> None:
    words_json = json.dumps(
        [
            {"w": "one", "start_ms": 0, "end_ms": 100, "conf": 0.9},
            {"w": "two", "start_ms": 600, "end_ms": 700, "conf": 0.9},
        ]
    )
    stage1 = {
        "turns": [
            {
                "turn_id": 1,
                "idx": 0,
                "tokens": ["one", "two"],
                "filler_count": 0,
                "words_json": words_json,
            }
        ]
    }
    m = run_fluency_stage(stage1, settings=load_settings().fluency)["metrics"]
    assert m["speech_rate_wpm"] is not None
    assert m["articulation_rate_wpm"] is not None
    assert m["articulation_rate_wpm"] > m["speech_rate_wpm"]


def test_typed_turn_untimed_but_tokens_counted() -> None:
    stage1 = {
        "turns": [
            {
                "turn_id": 1,
                "idx": 0,
                "tokens": ["hello", "there"],
                "filler_count": 0,
                "words_json": None,
            }
        ]
    }
    settings = load_settings().fluency.model_copy(update={"mtld_min_tokens": 2})
    m = run_fluency_stage(stage1, settings=settings)["metrics"]
    assert m["untimed_turns"] == 1
    assert m["words"] == 2
    assert m["timed_words"] == 0


def test_repetition_resets_at_turn_boundary() -> None:
    stage1 = {
        "turns": [
            {"turn_id": 1, "idx": 0, "tokens": ["yes"], "filler_count": 0, "words_json": None},
            {"turn_id": 2, "idx": 1, "tokens": ["yes"], "filler_count": 0, "words_json": None},
        ]
    }
    m = run_fluency_stage(stage1, settings=load_settings().fluency)["metrics"]
    assert m["repetitions_per_100w"] == 0.0


def test_nan_timings_treated_as_untimed() -> None:
    words_json = '[{"w":"hi","start_ms":null,"end_ms":100,"conf":0.9}]'
    stage1 = {
        "turns": [
            {"turn_id": 1, "idx": 0, "tokens": ["hi"], "filler_count": 0, "words_json": words_json}
        ]
    }
    m = run_fluency_stage(stage1, settings=load_settings().fluency)["metrics"]
    assert m["untimed_turns"] == 1
