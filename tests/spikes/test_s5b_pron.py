"""Tests for S5b pronunciation re-score (no owner audio)."""

from __future__ import annotations

from pathlib import Path

import pytest

from spikes.s5b_models import PhoneDecodeResult, prepare_phones_for_s5
from spikes.s5b_pron import (
    AGGREGATE_METRIC_KEYS,
    MIN_OWNER_TAKES,
    assert_owner_takes_complete,
    build_model_result,
)
from spikes.s5b_report import FORBIDDEN_CLIP_KEYS, assert_report_safe, clip_row_for_report


class _FakeRecognizer:
    def __init__(self, name: str, phone_map: dict[tuple[str, str], list[str]]) -> None:
        self._name = name
        self._map = phone_map

    @property
    def name(self) -> str:
        return self._name

    def load(self) -> float:
        return 0.01

    def transcribe_phones(self, wav_path: Path) -> PhoneDecodeResult:
        stem = wav_path.stem
        if stem.endswith("_careful"):
            item_id = stem[: -len("_careful")]
            take = "careful"
        elif stem.endswith("_planted"):
            item_id = stem[: -len("_planted")]
            take = "planted"
        else:
            msg = f"unexpected wav name {wav_path.name}"
            raise ValueError(msg)
        phones = tuple(self._map.get((item_id, take), ["?"]))
        return PhoneDecodeResult(phones=phones, audio_duration_s=2.0, process_s=0.4)

    def close(self) -> None:
        return None


def _one_item_load():
    from spikes.read_items import load_s5_items

    return load_s5_items()[:1]


def test_missing_takes_exit_before_model_load(monkeypatch: pytest.MonkeyPatch) -> None:
    items = _one_item_load()
    item_ids = [i.id for i in items]
    monkeypatch.setattr(
        "spikes.s5b_pron.count_existing_s5",
        lambda _ids, base=None: MIN_OWNER_TAKES - 1,
    )
    with pytest.raises(SystemExit):
        assert_owner_takes_complete(item_ids)


def test_aggregate_keys_match_s5() -> None:
    items = _one_item_load()
    item = items[0]
    rec = _FakeRecognizer(
        "fake-a",
        {
            (item.id, "careful"): ["v", "ɛ", "s", "t"],
            (item.id, "planted"): ["w", "ɛ", "s", "t"],
        },
    )
    paths = {
        (item.id, "careful"): Path(f"/tmp/{item.id}_careful.wav"),
        (item.id, "planted"): Path(f"/tmp/{item.id}_planted.wav"),
    }
    result = build_model_result(
        recognizer=rec,
        items=items,
        paths=paths,
        peak_rss_mb=120.0,
        mean_rtf=0.4,
        load_time_s=0.5,
    )
    agg = result["aggregate"]
    for key in AGGREGATE_METRIC_KEYS:
        assert key in agg
    assert "acceptance_precision_ge_0_70" in agg
    assert "acceptance_careful_false_alarm_le_0_20" in agg
    assert "per_contrast" in agg
    assert "confusion" in agg


def test_report_writer_refuses_phone_string_fields() -> None:
    with pytest.raises(ValueError, match="forbidden"):
        clip_row_for_report(
            {
                "id": "s5_01",
                "take": "careful",
                "phones_raw": ["a", "b"],
            }
        )
    safe = {
        "id": "s5_01",
        "take": "careful",
        "contrast": "v/w",
        "flagged": False,
        "expected_phone": "v",
        "heard_at_target": "v",
        "substitute": "w",
    }
    for key in FORBIDDEN_CLIP_KEYS:
        with pytest.raises(ValueError, match="forbidden"):
            assert_report_safe({"clips": [{**safe, key: "secret"}]})


def test_powsm_phone_merge_for_carrier() -> None:
    raw = ("a", "i", "s", "e", "ʋ", "e", "s", "ʈ", "a", "ɟ", "e", "n")
    got = prepare_phones_for_s5(raw, model="powsm-ctc-int8")
    assert got[:3] == ["aɪ", "s", "ɛ"]


def test_both_models_scored() -> None:
    items = _one_item_load()
    item = items[0]
    paths = {
        (item.id, "careful"): Path(f"/tmp/{item.id}_careful.wav"),
        (item.id, "planted"): Path(f"/tmp/{item.id}_planted.wav"),
    }
    phone_map = {
        (item.id, "careful"): ["v", "ɛ", "s", "t"],
        (item.id, "planted"): ["w", "ɛ", "s", "t"],
    }
    results = [
        build_model_result(
            recognizer=_FakeRecognizer("zipa-cr-small-int8", phone_map),
            items=items,
            paths=paths,
            peak_rss_mb=100.0,
            mean_rtf=0.2,
            load_time_s=0.1,
        ),
        build_model_result(
            recognizer=_FakeRecognizer("powsm-ctc-int8", phone_map),
            items=items,
            paths=paths,
            peak_rss_mb=200.0,
            mean_rtf=0.3,
            load_time_s=0.2,
        ),
    ]
    assert {r["model"] for r in results} == {"zipa-cr-small-int8", "powsm-ctc-int8"}