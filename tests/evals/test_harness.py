"""Tests for evals.harness (T-033)."""

from __future__ import annotations

import json
import socket
from pathlib import Path
from unittest.mock import patch

import pytest

from evals.harness import (
    DEFAULT_S2_REPORT,
    DEFAULT_S3_REPORT,
    GEC_PRECISION_GATE,
    LIVE_LIMIT_MAX,
    evaluate_offline,
    main,
    run_live_gec_smoke,
    write_offline_reports,
)

GOLD_SNIPPET = "Yesterday I go to the market with my cousin"


def _s3_fixture(precision: float, recall: float = 0.5) -> dict:
    return {
        "results": [
            {
                "model": "qwen3:4b-instruct",
                "metrics": {
                    "edit_strict_confirmed_tier": {
                        "precision": precision,
                        "recall": recall,
                    }
                },
            }
        ]
    }


def _s2_fixture(
    engines: list[tuple[str, float, float]],
) -> dict:
    return {
        "results": [
            {
                "engine": name,
                "aggregate": {
                    "filtered": {
                        "a_b_surfacing_rate": surfacing,
                        "false_candidate_rate": false_rate,
                    }
                },
            }
            for name, surfacing, false_rate in engines
        ]
    }


def _write_reports(tmp_path: Path, s3: dict, s2: dict) -> tuple[Path, Path]:
    s3_path = tmp_path / "s3.json"
    s2_path = tmp_path / "s2.json"
    s3_path.write_text(json.dumps(s3), encoding="utf-8")
    s2_path.write_text(json.dumps(s2), encoding="utf-8")
    return s3_path, s2_path


def test_gec_precision_088_passes(tmp_path: Path) -> None:
    s3_path, s2_path = _write_reports(
        tmp_path,
        _s3_fixture(0.88),
        _s2_fixture([("eng-a", 0.75, 0.66)]),
    )
    payload = evaluate_offline(s3_path, s2_path)
    assert payload["passed"] is True
    assert payload["gec"]["precision_pass"] is True


def test_gec_precision_080_fails(tmp_path: Path) -> None:
    s3_path, s2_path = _write_reports(
        tmp_path,
        _s3_fixture(0.80),
        _s2_fixture([("eng-a", 0.75, 0.66)]),
    )
    payload = evaluate_offline(s3_path, s2_path)
    assert payload["passed"] is False
    assert payload["exit_code"] == 1
    assert payload["gec"]["edit_strict_confirmed_tier"]["precision"] == 0.80
    assert payload["gec"]["precision_pass"] is False


def test_s2_surfacing_069_fails(tmp_path: Path) -> None:
    s3_path, s2_path = _write_reports(
        tmp_path,
        _s3_fixture(0.90),
        _s2_fixture([("ok-engine", 0.75, 0.66), ("bad-engine", 0.69, 0.40)]),
    )
    payload = evaluate_offline(s3_path, s2_path)
    assert payload["passed"] is False
    bad = next(e for e in payload["s2_engines"] if e["engine"] == "bad-engine")
    assert bad["surfacing_pass"] is False


def test_false_candidate_rate_does_not_fail(tmp_path: Path) -> None:
    s3_path, s2_path = _write_reports(
        tmp_path,
        _s3_fixture(0.90),
        _s2_fixture([("eng-a", 0.80, 0.66)]),
    )
    payload = evaluate_offline(s3_path, s2_path)
    assert payload["passed"] is True
    assert payload["s2_engines"][0]["false_candidate_rate"] == 0.66


def test_missing_file_exits_2(tmp_path: Path) -> None:
    missing = tmp_path / "missing.json"
    code = main(
        [
            "--s3-report",
            str(missing),
            "--s2-report",
            str(DEFAULT_S2_REPORT),
            "--reports-dir",
            str(tmp_path / "reports"),
        ]
    )
    assert code == 2


def test_reports_contain_no_gold_sentences(tmp_path: Path) -> None:
    s3_path, s2_path = _write_reports(
        tmp_path,
        _s3_fixture(0.88),
        _s2_fixture([("eng-a", 0.75, 0.66)]),
    )
    payload = evaluate_offline(s3_path, s2_path)
    md_path, json_path = write_offline_reports(tmp_path / "out", payload, stamp="test-stamp")
    md_text = md_path.read_text(encoding="utf-8")
    json_text = json_path.read_text(encoding="utf-8")
    assert GOLD_SNIPPET not in md_text
    assert GOLD_SNIPPET not in json_text
    assert md_text.count("\n") <= 40


def test_default_offline_does_not_open_socket(tmp_path: Path) -> None:
    def guard_connect(self, address):  # type: ignore[no-untyped-def]
        raise AssertionError(f"unexpected socket connect to {address}")

    s3 = DEFAULT_S3_REPORT.resolve()
    s2 = DEFAULT_S2_REPORT.resolve()
    if not s3.is_file() or not s2.is_file():
        pytest.skip("locked spike reports not present")

    reports_dir = tmp_path / "reports"

    with patch.object(socket.socket, "connect", guard_connect):
        code = main(
            [
                "--s3-report",
                str(s3),
                "--s2-report",
                str(s2),
                "--reports-dir",
                str(reports_dir),
            ]
        )
    assert code == 0


def test_limit_above_five_rejected() -> None:
    code = main(["--limit", str(LIVE_LIMIT_MAX + 1)])
    assert code == 2


def test_live_smoke_with_fake_llm(tmp_path: Path) -> None:
    from spikes.gold_gec import GecRow

    row = GecRow(
        id="t_live",
        text="Yesterday I go there.",
        source="test",
        label="incorrect",
        edits=[],
        corrected="Yesterday I went there.",
    )

    def fake_llm(_model: str, prompt: str, _temp: float, _seed: int | None) -> str:
        if "Original sentence:" in prompt:
            return json.dumps({"type": "VERB:TENSE", "confidence": 0.9})
        return json.dumps({"corrected": row.corrected})

    from spikes import gold_gec

    with patch.object(gold_gec, "load_rows", return_value=[row]):
        live_path = run_live_gec_smoke(
            limit=1,
            llm_fn=fake_llm,
            reports_dir=tmp_path,
        )
    data = json.loads(live_path.read_text(encoding="utf-8"))
    assert data["smoke"] is True
    assert data["not_a_gate"] is True
    assert data["rows_scored"] == 1
    assert GOLD_SNIPPET not in live_path.read_text(encoding="utf-8")


def test_locked_reports_shape() -> None:
    if not DEFAULT_S3_REPORT.is_file():
        pytest.skip("locked S3 report missing")
    payload = evaluate_offline(DEFAULT_S3_REPORT, DEFAULT_S2_REPORT)
    prec = payload["gec"]["edit_strict_confirmed_tier"]["precision"]
    assert prec >= GEC_PRECISION_GATE


def test_role_without_provider_exits_2() -> None:
    assert main(["--role", "analysis_llm"]) == 2


def test_openai_pair_no_locked_eval_exits_1(tmp_path: Path) -> None:
    def guard_connect(self, address):  # type: ignore[no-untyped-def]
        raise AssertionError(f"unexpected socket connect to {address}")

    with patch.object(socket.socket, "connect", guard_connect):
        code = main(
            [
                "--role",
                "analysis_llm",
                "--provider",
                "openai",
                "--reports-dir",
                str(tmp_path / "reports"),
            ]
        )
    assert code == 1


def test_ollama_provider_replay_passes(tmp_path: Path) -> None:
    s3 = DEFAULT_S3_REPORT.resolve()
    if not s3.is_file():
        pytest.skip("locked S3 report missing")
    code = main(
        [
            "--role",
            "analysis_llm",
            "--provider",
            "ollama",
            "--reports-dir",
            str(tmp_path / "reports"),
        ]
    )
    assert code == 0
    reports = list((tmp_path / "reports").glob("p1-eval-*.json"))
    assert reports
    data = json.loads(reports[-1].read_text(encoding="utf-8"))
    assert data.get("role") == "analysis_llm"
    assert data.get("provider") == "ollama"
    assert data.get("gec") is not None
    assert data.get("s2_engines") == []