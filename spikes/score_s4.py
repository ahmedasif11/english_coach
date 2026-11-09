"""Score owner blind ratings for S4 conversation spike."""

# ruff: noqa: E501

from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, field_validator

from spikes.report import SpikeReport, host_info, write_report
from spikes.s4_common import LABELS, MODELS, aggregate_automatic_metrics
from spikes.s4_rate_me_parser import (
    RateMeTableRow,
    load_rate_me_md,
    rate_me_rows_have_any_score,
)

DEFAULT_RATINGS_CSV = Path("spikes/out/s4/ratings.csv")
DEFAULT_RATE_ME = Path("spikes/out/s4/RATE_ME.md")
DEFAULT_KEY = Path("spikes/out/s4/key.json")
RatingSource = Literal["auto", "csv", "md"]

CRITERIA = ("natural", "keeps_talking", "length", "level", "no_lecture")
SCORE_MIN = 1
SCORE_MAX = 5


class RatingRow(BaseModel):
    dialogue: str
    label: str
    natural: int | None = None
    keeps_talking: int | None = None
    length: int | None = None
    level: int | None = None
    no_lecture: int | None = None
    rank: int | None = None
    comment: str = ""

    @field_validator("label")
    @classmethod
    def label_abc(cls, v: str) -> str:
        u = v.strip().upper()
        if u not in LABELS:
            msg = f"label must be one of {LABELS}"
            raise ValueError(msg)
        return u


def _cell_to_int(
    cell: str,
    *,
    dialogue: str,
    label: str,
    field: str,
    errors: list[str],
    score_fields: bool = True,
) -> int | None:
    cell = cell.strip()
    if not cell:
        return None
    try:
        val = int(cell)
    except ValueError:
        errors.append(f"{dialogue} {label}: invalid {field}={cell!r}")
        return None
    if score_fields and not SCORE_MIN <= val <= SCORE_MAX:
        errors.append(f"{dialogue} {label}: {field}={val} out of range")
        return None
    return val


def load_ratings_csv(path: Path, errors: list[str] | None = None) -> list[RatingRow]:
    errs = errors if errors is not None else []
    rows: list[RatingRow] = []
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for raw in reader:
            dialogue = raw.get("dialogue", "").strip()
            label = str(raw.get("label", "")).strip().upper()
            rows.append(
                RatingRow(
                    dialogue=dialogue,
                    label=label,
                    natural=_cell_to_int(
                        str(raw.get("natural", "") or ""),
                        dialogue=dialogue,
                        label=label,
                        field="natural",
                        errors=errs,
                    ),
                    keeps_talking=_cell_to_int(
                        str(raw.get("keeps_talking", "") or ""),
                        dialogue=dialogue,
                        label=label,
                        field="keeps_talking",
                        errors=errs,
                    ),
                    length=_cell_to_int(
                        str(raw.get("length", "") or ""),
                        dialogue=dialogue,
                        label=label,
                        field="length",
                        errors=errs,
                    ),
                    level=_cell_to_int(
                        str(raw.get("level", "") or ""),
                        dialogue=dialogue,
                        label=label,
                        field="level",
                        errors=errs,
                    ),
                    no_lecture=_cell_to_int(
                        str(raw.get("no_lecture", "") or ""),
                        dialogue=dialogue,
                        label=label,
                        field="no_lecture",
                        errors=errs,
                    ),
                    rank=_cell_to_int(
                        str(raw.get("rank", "") or ""),
                        dialogue=dialogue,
                        label=label,
                        field="rank",
                        errors=errs,
                        score_fields=False,
                    ),
                    comment=(raw.get("comment") or "").strip(),
                )
            )
    return rows


def rate_me_table_to_rating_rows(
    table_rows: list[RateMeTableRow],
    errors: list[str] | None = None,
) -> list[RatingRow]:
    errs = errors if errors is not None else []
    out: list[RatingRow] = []
    for row in table_rows:
        out.append(
            RatingRow(
                dialogue=row.dialogue,
                label=row.label,
                natural=_cell_to_int(
                    row.natural,
                    dialogue=row.dialogue,
                    label=row.label,
                    field="natural",
                    errors=errs,
                ),
                keeps_talking=_cell_to_int(
                    row.keeps_talking,
                    dialogue=row.dialogue,
                    label=row.label,
                    field="keeps_talking",
                    errors=errs,
                ),
                length=_cell_to_int(
                    row.length,
                    dialogue=row.dialogue,
                    label=row.label,
                    field="length",
                    errors=errs,
                ),
                level=_cell_to_int(
                    row.level,
                    dialogue=row.dialogue,
                    label=row.label,
                    field="level",
                    errors=errs,
                ),
                no_lecture=_cell_to_int(
                    row.no_lecture,
                    dialogue=row.dialogue,
                    label=row.label,
                    field="no_lecture",
                    errors=errs,
                ),
                rank=_cell_to_int(
                    row.rank,
                    dialogue=row.dialogue,
                    label=row.label,
                    field="rank",
                    errors=errs,
                    score_fields=False,
                ),
                comment=row.comment,
            )
        )
    return out


def rating_rows_have_any_score(rows: list[RatingRow]) -> bool:
    for row in rows:
        if row.rank is not None:
            return True
        if any(getattr(row, c) is not None for c in CRITERIA):
            return True
    return False


def resolve_rating_rows(
    *,
    csv_path: Path,
    rate_me_path: Path,
    source: RatingSource,
) -> tuple[list[RatingRow], str, list[str]]:
    load_errors: list[str] = []
    csv_rows = load_ratings_csv(csv_path, load_errors) if csv_path.is_file() else []
    md_table = load_rate_me_md(rate_me_path) if rate_me_path.is_file() else []
    md_rows = rate_me_table_to_rating_rows(md_table, load_errors)

    csv_has = rating_rows_have_any_score(csv_rows)
    md_has = rate_me_rows_have_any_score(md_table)

    if source == "csv":
        return csv_rows, "csv", load_errors
    if source == "md":
        return md_rows, "md", load_errors

    if csv_has and md_has:
        load_errors.append(
            "both ratings.csv and RATE_ME.md contain scores; pass --source csv or --source md"
        )
        return [], "conflict", load_errors
    if csv_has:
        return csv_rows, "csv", load_errors
    if md_has:
        return md_rows, "md", load_errors
    template = csv_rows if csv_rows else md_rows
    return template, "none", load_errors


def load_blind_key(path: Path) -> dict[str, dict[str, str]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        msg = "key.json must be a dialogue -> label map object"
        raise ValueError(msg)
    return data


def validate_ratings(
    rows: list[RatingRow],
    *,
    dialogue_ids: list[str] | None = None,
) -> list[str]:
    errors: list[str] = []
    expected_dialogues = set(dialogue_ids or [])
    by_dialogue: dict[str, list[RatingRow]] = {}
    for row in rows:
        by_dialogue.setdefault(row.dialogue, []).append(row)

    if expected_dialogues:
        for did in expected_dialogues:
            if did not in by_dialogue:
                errors.append(f"missing dialogue {did}")

    for dialogue, group in by_dialogue.items():
        if len(group) != len(LABELS):
            errors.append(f"{dialogue}: expected {len(LABELS)} rows, got {len(group)}")
        labels_seen = {r.label for r in group}
        if labels_seen != set(LABELS):
            errors.append(f"{dialogue}: labels {labels_seen!r} != {set(LABELS)!r}")

        ranks = [r.rank for r in group if r.rank is not None]
        if len(ranks) != len(LABELS):
            errors.append(f"{dialogue}: incomplete rank column")
        elif sorted(ranks) != [1, 2, 3]:
            errors.append(f"{dialogue}: rank must be permutation of 1,2,3 not {ranks}")

        for row in group:
            for field in CRITERIA:
                val = getattr(row, field)
                if val is None:
                    errors.append(f"{dialogue} {row.label}: missing {field}")
                elif not SCORE_MIN <= val <= SCORE_MAX:
                    errors.append(f"{dialogue} {row.label}: {field}={val} out of range")

    return errors


def unblind_ratings(
    rows: list[RatingRow],
    key: dict[str, dict[str, str]],
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for row in rows:
        mapping = key.get(row.dialogue)
        if mapping is None:
            msg = f"no blind key for dialogue {row.dialogue!r}"
            raise KeyError(msg)
        model = mapping.get(row.label)
        if model is None:
            msg = f"no model for {row.dialogue} label {row.label}"
            raise KeyError(msg)
        scores = {c: getattr(row, c) for c in CRITERIA}
        overall = sum(scores.values()) / len(CRITERIA) if all(v is not None for v in scores.values()) else None
        out.append(
            {
                "dialogue": row.dialogue,
                "label": row.label,
                "model": model,
                "rank": row.rank,
                "scores": scores,
                "mean_criterion_score": overall,
                "comment": row.comment,
            }
        )
    return out


def summarize_by_model(unblinded: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    bucket: dict[str, list[dict[str, Any]]] = {m: [] for m in MODELS}
    for row in unblinded:
        model = row["model"]
        if model in bucket:
            bucket[model].append(row)

    summary: dict[str, dict[str, Any]] = {}
    for model, items in bucket.items():
        if not items:
            summary[model] = {"rated_rows": 0}
            continue
        crit_means: dict[str, float] = {}
        for c in CRITERIA:
            vals = [row["scores"][c] for row in items if row["scores"].get(c) is not None]
            crit_means[c] = sum(vals) / len(vals) if vals else 0.0
        ranks = [row["rank"] for row in items if row["rank"] is not None]
        mean_rank = sum(ranks) / len(ranks) if ranks else None
        first_places = sum(1 for r in ranks if r == 1)
        overall_vals = [row["mean_criterion_score"] for row in items if row["mean_criterion_score"] is not None]
        summary[model] = {
            "rated_rows": len(items),
            "mean_per_criterion": crit_means,
            "mean_overall_score": sum(overall_vals) / len(overall_vals) if overall_vals else None,
            "mean_rank": mean_rank,
            "first_place_count": first_places,
        }
    return summary


def verdict_from_summaries(
    human: dict[str, dict[str, Any]],
    automatic: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    acceptable: list[str] = []
    for model, h in human.items():
        auto = automatic.get(model) or {}
        overall = h.get("mean_overall_score")
        rate = float(auto.get("explicit_correction_rate_pct") or 100.0)
        if overall is not None and overall >= 3.5 and rate <= 10.0:
            acceptable.append(model)

    ranked = [
        (
            m,
            h.get("mean_rank") if h.get("mean_rank") is not None else 999.0,
            h.get("first_place_count") or 0,
        )
        for m, h in human.items()
    ]
    ranked.sort(key=lambda x: (x[1], -x[2]))
    clear_winner: str | None = None
    if ranked:
        best_model, best_rank, firsts = ranked[0]
        if firsts >= 5 and all(r[1] >= best_rank for r in ranked[1:]):
            clear_winner = best_model

    return {
        "acceptable_models": acceptable,
        "one_model_clearly_acceptable": len(acceptable) >= 1,
        "clear_winner_model": clear_winner,
        "verdict_note": "acceptable requires mean overall >= 3.5 and explicit_correction_rate <= 10%",
    }


def score_ratings(
    ratings_path: Path,
    key_path: Path,
    *,
    rate_me_path: Path | None = None,
    source: RatingSource = "auto",
    gen_report_path: Path | None = None,
) -> dict[str, Any]:
    rate_me = rate_me_path or ratings_path.parent / "RATE_ME.md"
    rows, chosen, load_errors = resolve_rating_rows(
        csv_path=ratings_path,
        rate_me_path=rate_me,
        source=source,
    )

    empty_payload: dict[str, Any] = {
        "human_summary_by_model": {m: {"rated_rows": 0} for m in MODELS},
        "automatic_metrics_by_model": {},
        "verdict": verdict_from_summaries(
            {m: {"rated_rows": 0} for m in MODELS},
            {},
        ),
        "unblinded_rows": [],
        "ratings_source": None,
    }

    if chosen == "conflict":
        return {
            **empty_payload,
            "validation_errors": load_errors,
            "rating_status": "source_conflict",
        }

    if chosen == "none":
        return {
            **empty_payload,
            "validation_errors": load_errors,
            "rating_status": "no_scores_yet",
        }

    key = load_blind_key(key_path)
    errors = load_errors + validate_ratings(rows, dialogue_ids=list(key.keys()))
    unblinded = unblind_ratings(rows, key) if not errors else []
    human = summarize_by_model(unblinded) if unblinded else {m: {"rated_rows": 0} for m in MODELS}

    automatic: dict[str, dict[str, Any]] = {}
    if gen_report_path and gen_report_path.is_file():
        gen = json.loads(gen_report_path.read_text(encoding="utf-8"))
        reply_rows = []
        for block in gen.get("results") or []:
            for r in block.get("replies") or []:
                reply_rows.append(r)
        automatic = aggregate_automatic_metrics(reply_rows)

    verdict = verdict_from_summaries(human, automatic)
    return {
        "validation_errors": errors,
        "human_summary_by_model": human,
        "automatic_metrics_by_model": automatic,
        "verdict": verdict,
        "unblinded_rows": unblinded,
        "ratings_source": chosen,
        "rating_status": "scored",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Score S4 blind conversation ratings")
    parser.add_argument("--ratings", type=Path, default=DEFAULT_RATINGS_CSV)
    parser.add_argument("--rate-me", type=Path, default=DEFAULT_RATE_ME)
    parser.add_argument("--key", type=Path, default=DEFAULT_KEY)
    parser.add_argument("--gen-report", type=Path, default=None)
    parser.add_argument(
        "--source",
        choices=("auto", "csv", "md"),
        default="auto",
        help="Ratings input: auto prefers CSV if it has scores else RATE_ME.md",
    )
    parser.add_argument(
        "--report-dir",
        type=Path,
        default=None,
        help="Spike JSON report directory (default: spikes/reports)",
    )
    args = parser.parse_args(argv)

    if not args.ratings.is_file() and not args.rate_me.is_file():
        print(f"error: missing {args.ratings} and {args.rate_me}", file=sys.stderr)
        return 1
    if not args.key.is_file():
        print(f"error: missing {args.key}", file=sys.stderr)
        return 1

    payload = score_ratings(
        args.ratings,
        args.key,
        rate_me_path=args.rate_me,
        source=args.source,  # type: ignore[arg-type]
        gen_report_path=args.gen_report,
    )

    status = payload.get("rating_status")
    if status == "no_scores_yet":
        print("no scores yet")
        if payload.get("validation_errors"):
            print("validation errors:", file=sys.stderr)
            for e in payload["validation_errors"]:
                print(f"  - {e}", file=sys.stderr)
        return 0
    if status == "source_conflict":
        print("error: ratings source conflict", file=sys.stderr)
        for e in payload.get("validation_errors") or []:
            print(f"  - {e}", file=sys.stderr)
        return 2

    if payload["validation_errors"]:
        print("validation errors:", file=sys.stderr)
        for e in payload["validation_errors"]:
            print(f"  - {e}", file=sys.stderr)

    report = SpikeReport(
        spike_id="S4-blind-scored",
        created_at=datetime.now(UTC).isoformat(),
        host=host_info(),
        results=[payload],
        notes="Owner blind ratings merged with optional generation report metrics",
    )
    path = write_report(report, dir=args.report_dir)
    print(path)
    return 0 if not payload["validation_errors"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
