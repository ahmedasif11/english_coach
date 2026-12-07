"""P1 regression eval harness (T-033): locked S3 GEC and S2 surfacing gates."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_S3_REPORT = (
    REPO_ROOT / "spikes/reports/S3-gec-2026-11-11T12-01-54.411533+00-00.json"
)
DEFAULT_S2_REPORT = (
    REPO_ROOT / "spikes/reports/S2-fidelity-owner-2026-11-11T11-50-47.948667+00-00.json"
)
DEFAULT_REPORTS_DIR = REPO_ROOT / "evals/reports"
GEC_GATE_MODEL = "qwen3:4b-instruct"
GEC_PRECISION_GATE = 0.85
S2_SURFACING_GATE = 0.70
PARAKEET_SURFACING_ENGINE = "sherpa-parakeet-tdt-0.6b-v2-int8"
LOCKED_PROVIDER_EVALS: dict[tuple[str, str], str] = {
    ("analysis_llm", "ollama"): "gec",
    ("asr_a", "parakeet"): "s2_parakeet",
}
MEASUREMENT_LABEL = "[M] 2026-11-11 locked"
LIVE_LIMIT_DEFAULT = 2
LIVE_LIMIT_MAX = 5
OLLAMA_VERSION_URL = "http://127.0.0.1:11434/api/version"

LlmFn = Callable[[str, str, float, int | None], str]


class HarnessInputError(Exception):
    """Missing report file or JSON shape does not match the locked spike schema."""


def utc_report_stamp() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H-%M-%S.%f") + "+00-00"


def _display_path(path: Path) -> str:
    resolved = path.resolve()
    if resolved.is_relative_to(REPO_ROOT):
        return str(resolved.relative_to(REPO_ROOT))
    return str(resolved)


def _read_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise HarnessInputError(f"required report missing: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise HarnessInputError(f"invalid JSON in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise HarnessInputError(f"report root must be an object: {path}")
    return data


def _metric_number(value: Any, *, field: str, path: Path) -> float:
    if not isinstance(value, (int, float)):
        raise HarnessInputError(f"{path}: {field} must be a number")
    return float(value)


def extract_gec_gate(data: dict[str, Any], *, path: Path) -> dict[str, Any]:
    results = data.get("results")
    if not isinstance(results, list):
        raise HarnessInputError(f"{path}: missing results array")
    entry: dict[str, Any] | None = None
    for item in results:
        if isinstance(item, dict) and item.get("model") == GEC_GATE_MODEL:
            entry = item
            break
    if entry is None:
        raise HarnessInputError(f"{path}: no results entry for model {GEC_GATE_MODEL}")
    metrics = entry.get("metrics")
    if not isinstance(metrics, dict):
        raise HarnessInputError(f"{path}: results entry missing metrics")
    tier = metrics.get("edit_strict_confirmed_tier")
    if not isinstance(tier, dict):
        raise HarnessInputError(f"{path}: missing metrics.edit_strict_confirmed_tier")
    precision = _metric_number(tier.get("precision"), field="precision", path=path)
    recall = _metric_number(tier.get("recall"), field="recall", path=path)
    precision_pass = precision >= GEC_PRECISION_GATE
    return {
        "model": GEC_GATE_MODEL,
        "edit_strict_confirmed_tier": {
            "precision": precision,
            "recall": recall,
        },
        "precision_gate": GEC_PRECISION_GATE,
        "precision_pass": precision_pass,
        "measurement_label": f"{MEASUREMENT_LABEL} (T-007g)",
    }


def extract_s2_gates(data: dict[str, Any], *, path: Path) -> list[dict[str, Any]]:
    results = data.get("results")
    if not isinstance(results, list) or not results:
        raise HarnessInputError(f"{path}: missing results array")
    engines: list[dict[str, Any]] = []
    for idx, item in enumerate(results):
        if not isinstance(item, dict):
            raise HarnessInputError(f"{path}: results[{idx}] must be an object")
        engine = item.get("engine")
        if not isinstance(engine, str) or not engine:
            raise HarnessInputError(f"{path}: results[{idx}] missing engine name")
        aggregate = item.get("aggregate")
        if not isinstance(aggregate, dict):
            raise HarnessInputError(f"{path}: results[{idx}] missing aggregate")
        filtered = aggregate.get("filtered")
        if not isinstance(filtered, dict):
            raise HarnessInputError(f"{path}: results[{idx}] missing aggregate.filtered")
        surfacing = _metric_number(
            filtered.get("a_b_surfacing_rate"),
            field="a_b_surfacing_rate",
            path=path,
        )
        false_candidate = _metric_number(
            filtered.get("false_candidate_rate"),
            field="false_candidate_rate",
            path=path,
        )
        engines.append(
            {
                "engine": engine,
                "a_b_surfacing_rate": surfacing,
                "false_candidate_rate": false_candidate,
                "surfacing_gate": S2_SURFACING_GATE,
                "surfacing_pass": surfacing >= S2_SURFACING_GATE,
                "measurement_label": MEASUREMENT_LABEL,
            }
        )
    return engines


def extract_s2_parakeet_gate(data: dict[str, Any], *, path: Path) -> list[dict[str, Any]]:
    engines = extract_s2_gates(data, path=path)
    matched = [e for e in engines if e["engine"] == PARAKEET_SURFACING_ENGINE]
    if not matched:
        raise HarnessInputError(
            f"{path}: no results entry for engine {PARAKEET_SURFACING_ENGINE}"
        )
    return matched


def evaluate_locked_provider(
    role: str,
    provider: str,
    *,
    s3_path: Path,
    s2_path: Path,
) -> dict[str, Any]:
    key = (role, provider)
    gate = LOCKED_PROVIDER_EVALS.get(key)
    if gate is None:
        raise ValueError("no locked eval")

    gec: dict[str, Any] | None = None
    s2_engines: list[dict[str, Any]] = []
    passed = False

    if gate == "gec":
        gec = extract_gec_gate(_read_json(s3_path), path=s3_path)
        passed = bool(gec["precision_pass"])
    elif gate == "s2_parakeet":
        s2_engines = extract_s2_parakeet_gate(_read_json(s2_path), path=s2_path)
        passed = all(e["surfacing_pass"] for e in s2_engines)

    return {
        "harness": "p1-eval",
        "created_at": datetime.now(UTC).isoformat(),
        "measurement_label": MEASUREMENT_LABEL,
        "role": role,
        "provider": provider,
        "passed": passed,
        "exit_code": 0 if passed else 1,
        "gec": gec,
        "s2_engines": s2_engines,
        "notes": {
            "live_gec_run": False,
            "confidence_floor_run": False,
            "s3_report": str(s3_path.relative_to(REPO_ROOT))
            if s3_path.is_relative_to(REPO_ROOT)
            else str(s3_path),
            "s2_report": str(s2_path.relative_to(REPO_ROOT))
            if s2_path.is_relative_to(REPO_ROOT)
            else str(s2_path),
        },
    }


def evaluate_offline(
    s3_path: Path,
    s2_path: Path,
) -> dict[str, Any]:
    gec = extract_gec_gate(_read_json(s3_path), path=s3_path)
    s2_engines = extract_s2_gates(_read_json(s2_path), path=s2_path)
    passed = gec["precision_pass"] and all(e["surfacing_pass"] for e in s2_engines)
    return {
        "harness": "p1-eval",
        "created_at": datetime.now(UTC).isoformat(),
        "measurement_label": MEASUREMENT_LABEL,
        "passed": passed,
        "exit_code": 0 if passed else 1,
        "gec": gec,
        "s2_engines": s2_engines,
        "notes": {
            "live_gec_run": False,
            "confidence_floor_run": False,
            "s3_report": str(s3_path.relative_to(REPO_ROOT))
            if s3_path.is_relative_to(REPO_ROOT)
            else str(s3_path),
            "s2_report": str(s2_path.relative_to(REPO_ROOT))
            if s2_path.is_relative_to(REPO_ROOT)
            else str(s2_path),
        },
    }


def build_markdown_report(payload: dict[str, Any]) -> str:
    lines = [
        "# P1 eval regression (T-033)",
        "",
        f"Created: {payload['created_at']}",
    ]
    role = payload.get("role")
    provider = payload.get("provider")
    if isinstance(role, str) and isinstance(provider, str):
        lines.extend(["", f"- Role: {role}", f"- Provider: {provider}"])
    gec = payload.get("gec")
    if isinstance(gec, dict):
        lines.extend(
            [
                "",
                "## GEC gate (locked S3)",
                f"- Model: {gec['model']} {gec['measurement_label']}",
                (
                    "- edit_strict_confirmed_tier precision: "
                    f"{gec['edit_strict_confirmed_tier']['precision']:.4f} "
                    f"(gate >= {gec['precision_gate']}) "
                    f"{'PASS' if gec['precision_pass'] else 'FAIL'}"
                ),
                (
                    "- recall: "
                    f"{gec['edit_strict_confirmed_tier']['recall']:.4f} "
                    "(informational, not gated)"
                ),
            ]
        )
    s2_engines = list(payload.get("s2_engines") or [])
    if s2_engines:
        lines.extend(["", "## S2 planted-error surfacing (locked owner report)"])
        for eng in s2_engines:
            lines.append(
                f"- {eng['engine']}: surfacing {eng['a_b_surfacing_rate']:.4f} "
                f"(gate >= {eng['surfacing_gate']}) "
                f"{'PASS' if eng['surfacing_pass'] else 'FAIL'}; "
                f"false_candidate_rate {eng['false_candidate_rate']:.4f} "
                f"(informational) {eng['measurement_label']}"
            )
    lines.extend(
        [
            "",
            f"## Overall: {'PASS' if payload['passed'] else 'FAIL'} (exit {payload['exit_code']})",
            "",
            "Live GEC re-score and ASR confidence-floor remeasure were not run (offline default).",
        ]
    )
    md = "\n".join(lines) + "\n"
    if md.count("\n") > 40:
        raise RuntimeError("markdown report exceeds 40 lines")
    return md


def write_offline_reports(
    reports_dir: Path,
    payload: dict[str, Any],
    *,
    stamp: str | None = None,
) -> tuple[Path, Path]:
    reports_dir.mkdir(parents=True, exist_ok=True)
    stamp = stamp or utc_report_stamp()
    json_path = reports_dir / f"p1-eval-{stamp}.json"
    md_path = reports_dir / f"p1-eval-{stamp}.md"
    json_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    md_path.write_text(build_markdown_report(payload), encoding="utf-8")
    return md_path, json_path


def ollama_reachable() -> bool:
    import httpx

    try:
        resp = httpx.get(OLLAMA_VERSION_URL, timeout=2.0)
    except (httpx.HTTPError, OSError):
        return False
    return resp.status_code == 200


def run_live_gec_smoke(
    *,
    limit: int,
    llm_fn: LlmFn | None = None,
    reports_dir: Path | None = None,
) -> Path:
    """Score up to ``limit`` gold rows via corrector→diff→confirmed; smoke only, not a gate."""
    if limit < 1 or limit > LIVE_LIMIT_MAX:
        raise ValueError(f"--limit must be 1..{LIVE_LIMIT_MAX}")

    from spikes.gec_metrics import aggregate_metrics
    from spikes.gold_gec import DEFAULT_JSONL, DEFAULT_TAXONOMY, load_rows, load_taxonomy
    from spikes.ollama_client import OllamaClient
    from spikes.run_gec_eval import (
        DEFAULT_MODEL_PRIMARY,
        ValidationStats,
        make_ollama_llm_fn,
    )

    taxonomy = load_taxonomy(DEFAULT_TAXONOMY)
    categories = set(taxonomy.categories)
    rows = load_rows(DEFAULT_JSONL)[:limit]

    stats = ValidationStats()
    if llm_fn is None:
        with OllamaClient() as client:
            llm_fn = make_ollama_llm_fn(
                client, categories, pipeline="corrector", classifier_mode="type_only"
            )
            predictions = _collect_predictions(
                rows, DEFAULT_MODEL_PRIMARY, categories, llm_fn, stats
            )
    else:
        predictions = _collect_predictions(
            rows, DEFAULT_MODEL_PRIMARY, categories, llm_fn, stats
        )

    metrics = aggregate_metrics(rows, predictions, canonical_gold=True)
    tier = metrics.get("edit_strict_confirmed_tier", {})
    out_dir = reports_dir or DEFAULT_REPORTS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = utc_report_stamp()
    out_path = out_dir / f"p1-eval-live-{stamp}.json"
    payload = {
        "harness": "p1-eval-live",
        "smoke": True,
        "not_a_gate": True,
        "created_at": datetime.now(UTC).isoformat(),
        "model": DEFAULT_MODEL_PRIMARY,
        "rows_scored": len(rows),
        "row_ids": [r.id for r in rows],
        "edit_strict_confirmed_tier": {
            "precision": tier.get("precision"),
            "recall": tier.get("recall"),
            "f1": tier.get("f1"),
        },
        "llm_calls": stats.total_llm_calls,
    }
    out_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return out_path


def _collect_predictions(
    rows: list[Any],
    model: str,
    categories: set[str],
    llm_fn: LlmFn,
    stats: Any,
) -> dict[str, list[Any]]:
    from spikes.run_gec_eval import ValidationStats, eval_sentence

    assert isinstance(stats, ValidationStats)
    predictions: dict[str, list[Any]] = {}
    for row in rows:
        result = eval_sentence(
            row,
            model,
            categories,
            llm_fn,
            stats,
            pipeline="corrector",
            classifier_mode="type_only",
        )
        predictions[row.id] = list(result.merged)
    return predictions


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="P1 regression checks on locked spike reports (T-033).",
    )
    parser.add_argument(
        "--s3-report",
        type=Path,
        default=DEFAULT_S3_REPORT,
        help="Locked S3 GEC spike JSON (default: T-007g report)",
    )
    parser.add_argument(
        "--s2-report",
        type=Path,
        default=DEFAULT_S2_REPORT,
        help="Locked S2 owner fidelity spike JSON",
    )
    parser.add_argument(
        "--reports-dir",
        type=Path,
        default=DEFAULT_REPORTS_DIR,
        help="Directory for p1-eval report artefacts",
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="Optional live GEC smoke on loopback Ollama (not a gate)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=LIVE_LIMIT_DEFAULT,
        help=f"Max gold rows for --live (default {LIVE_LIMIT_DEFAULT}, hard cap {LIVE_LIMIT_MAX})",
    )
    parser.add_argument(
        "--role",
        type=str,
        default=None,
        help="Provider role for a locked per-provider replay (requires --provider)",
    )
    parser.add_argument(
        "--provider",
        type=str,
        default=None,
        help="Provider name for a locked per-provider replay (requires --role)",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    if args.limit > LIVE_LIMIT_MAX or args.limit < 1:
        print(f"error: --limit must be 1..{LIVE_LIMIT_MAX}", file=sys.stderr)
        return 2

    role = args.role
    provider = args.provider
    if (role is None) ^ (provider is None):
        print("error: --role and --provider must be used together", file=sys.stderr)
        return 2

    s3_path = args.s3_report.resolve()
    s2_path = args.s2_report.resolve()

    if role is not None and provider is not None:
        key = (role, provider)
        if key not in LOCKED_PROVIDER_EVALS:
            print(
                f"no locked eval for role={role} provider={provider}",
                file=sys.stderr,
            )
            return 1
        try:
            payload = evaluate_locked_provider(
                role,
                provider,
                s3_path=s3_path,
                s2_path=s2_path,
            )
        except HarnessInputError as exc:
            print(str(exc), file=sys.stderr)
            return 2
    else:
        try:
            payload = evaluate_offline(s3_path, s2_path)
        except HarnessInputError as exc:
            print(str(exc), file=sys.stderr)
            return 2

    md_path, json_path = write_offline_reports(args.reports_dir.resolve(), payload)
    print(f"wrote {_display_path(md_path)}")
    print(f"wrote {_display_path(json_path)}")

    if args.live and role is None:
        if not ollama_reachable():
            print("error: Ollama not reachable at 127.0.0.1:11434", file=sys.stderr)
            return 2
        live_path = run_live_gec_smoke(limit=args.limit, reports_dir=args.reports_dir.resolve())
        print(f"wrote {_display_path(live_path)} (smoke, not a gate)")

    return int(payload["exit_code"])


if __name__ == "__main__":
    raise SystemExit(main())