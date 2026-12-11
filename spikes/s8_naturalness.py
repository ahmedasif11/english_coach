"""S8 spike: better-way naturalness rewrites via qwen3:4b-instruct + deterministic guard."""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from pydantic import BaseModel, Field, ValidationError  # noqa: E402

from spikes.ollama_client import OllamaClient  # noqa: E402
from spikes.report import SpikeReport, host_info, write_report  # noqa: E402
from spikes.s8_guard import MAX_TOKEN_EDIT_DISTANCE_E, validate_rewrite_guard  # noqa: E402
from spikes.timing import percentile_nearest_rank  # noqa: E402

DEFAULT_MODEL = "qwen3:4b-instruct"
DEFAULT_ITEMS = Path("evals/s8_items.jsonl")
OUT_DIR = Path("spikes/out/s8")
RATINGS_CSV = OUT_DIR / "ratings.csv"
CHECKPOINT_PATH = OUT_DIR / "s8_checkpoint.json"
SPIKE_ID = "S8-naturalness"

NATURALNESS_SYSTEM = """You suggest a more natural way to say a B1 learner's English sentence.
The sentence is already grammatical; improve word choice or collocation only.
Keep the same meaning. Do not add facts, names, or numbers. Do not fix grammar.
If the sentence is already natural, or you cannot improve it safely, return rewrite "none".
Return JSON only."""

NATURALNESS_USER_TEMPLATE = (
    "Sentence:\n{sentence}\n\n"
    'Return JSON: {{"rewrite": "<one sentence or none>"}}'
)


class S8Item(BaseModel):
    id: str
    text: str
    category: str = Field(description="unnatural | control")
    source: str = "agent_synthetic_v0"


class RewriteResponse(BaseModel):
    rewrite: str


def naturalness_json_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {"rewrite": {"type": "string"}},
        "required": ["rewrite"],
    }


def load_items(path: Path) -> list[S8Item]:
    rows: list[S8Item] = []
    with path.open(encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(S8Item.model_validate(json.loads(line)))
            except (json.JSONDecodeError, ValidationError) as exc:
                msg = f"{path}:{line_no}: invalid item: {exc}"
                raise ValueError(msg) from exc
    return rows


@dataclass
class ItemOutcome:
    item_id: str
    category: str
    llm_rewrite: str | None
    shown_rewrite: str | None
    guard_reasons: tuple[str, ...]
    seconds: float


def outcome_from_record(item: S8Item, rec: dict[str, Any]) -> ItemOutcome:
    return ItemOutcome(
        item_id=item.id,
        category=item.category,
        llm_rewrite=rec.get("llm_rewrite"),
        shown_rewrite=rec.get("shown_rewrite"),
        guard_reasons=tuple(rec.get("guard_reasons") or ()),
        seconds=float(rec.get("seconds") or 0.0),
    )


def print_item_result(item: S8Item, outcome: ItemOutcome) -> None:
    print(
        f"{item.id} [{item.category}] {outcome.seconds:.2f}s "
        f"show={'yes' if outcome.shown_rewrite else 'no'}"
        + (f" guard={','.join(outcome.guard_reasons)}" if outcome.guard_reasons else "")
    )


def tally_guard_reject_reasons(outcomes: dict[str, ItemOutcome]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for outcome in outcomes.values():
        for reason in outcome.guard_reasons:
            counts[reason] = counts.get(reason, 0) + 1
    return counts


def parse_rewrite(raw: str, *, item_id: str = "") -> str | None:
    text = raw.strip()
    if not text:
        return None
    try:
        data = json.loads(text)
        resp = RewriteResponse.model_validate(data)
    except (json.JSONDecodeError, ValidationError):
        return None
    rewrite = resp.rewrite.strip()
    if not rewrite or rewrite.lower() == "none":
        return None
    return rewrite


def propose_rewrite(
    client: OllamaClient,
    model: str,
    sentence: str,
) -> tuple[str | None, float, str]:
    prompt = f"{NATURALNESS_SYSTEM}\n\n{NATURALNESS_USER_TEMPLATE.format(sentence=sentence)}"
    start = time.perf_counter()
    parts: list[str] = []
    for delta, _chunk in client.iter_generate_chunks(
        model,
        prompt,
        temperature=0.0,
        think=False,
        num_predict=120,
        json_schema=naturalness_json_schema(),
    ):
        parts.append(delta)
    elapsed = time.perf_counter() - start
    return parse_rewrite("".join(parts), item_id=""), elapsed, "".join(parts)


def load_checkpoint(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"items": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def save_checkpoint(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(path)


def write_ratings_sheet(
    path: Path,
    *,
    items: list[S8Item],
    outcomes: dict[str, ItemOutcome],
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "item_id",
        "original",
        "shown_rewrite",
        "meaning_kept_y_n",
        "better_same_worse",
        "notes",
    ]
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for item in items:
            outcome = outcomes.get(item.id)
            shown = ""
            if outcome and outcome.shown_rewrite:
                shown = outcome.shown_rewrite
            writer.writerow(
                {
                    "item_id": item.id,
                    "original": item.text,
                    "shown_rewrite": shown,
                    "meaning_kept_y_n": "",
                    "better_same_worse": "",
                    "notes": "",
                }
            )


def run_spike(
    *,
    items_path: Path,
    model: str,
    limit: int | None,
    dry_run: bool,
) -> int:
    items = load_items(items_path)
    if limit is not None:
        items = items[:limit]

    ckpt = load_checkpoint(CHECKPOINT_PATH)
    stored: dict[str, Any] = ckpt.setdefault("items", {})

    outcomes: dict[str, ItemOutcome] = {}
    per_sentence_seconds: list[float] = []
    pending: list[S8Item] = []

    if dry_run:
        for item in items:
            outcomes[item.id] = ItemOutcome(
                item_id=item.id,
                category=item.category,
                llm_rewrite=None,
                shown_rewrite=None,
                guard_reasons=(),
                seconds=0.0,
            )
        write_ratings_sheet(RATINGS_CSV, items=items, outcomes=outcomes)
        print(f"dry-run: {len(items)} items, ratings template at {RATINGS_CSV}")
        return 0

    for item in items:
        rec = stored.get(item.id)
        if rec and rec.get("done"):
            outcome = outcome_from_record(item, rec)
            outcomes[item.id] = outcome
            per_sentence_seconds.append(outcome.seconds)
            print_item_result(item, outcome)
        else:
            pending.append(item)

    if pending:
        try:
            client = OllamaClient(timeout_s=120.0)
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1

        with client:
            try:
                client.version()
            except Exception as exc:
                print(f"error: Ollama not reachable ({exc})", file=sys.stderr)
                return 1

            installed = client.list_models()
            if model not in installed:
                available = ", ".join(installed) or "(none)"
                print(
                    f"error: model {model!r} not installed. Available: {available}",
                    file=sys.stderr,
                )
                return 1

            client.unload_all_except(model)

            for item in pending:
                llm_rewrite, elapsed, raw = propose_rewrite(client, model, item.text)
                per_sentence_seconds.append(elapsed)
                guard_reasons: tuple[str, ...] = ()
                shown: str | None = None
                if llm_rewrite:
                    verdict = validate_rewrite_guard(
                        item.text,
                        llm_rewrite,
                        max_token_edit_distance=MAX_TOKEN_EDIT_DISTANCE_E,
                    )
                    if verdict.ok:
                        shown = llm_rewrite
                    else:
                        guard_reasons = verdict.reasons

                outcome = ItemOutcome(
                    item_id=item.id,
                    category=item.category,
                    llm_rewrite=llm_rewrite,
                    shown_rewrite=shown,
                    guard_reasons=guard_reasons,
                    seconds=elapsed,
                )
                outcomes[item.id] = outcome
                stored[item.id] = {
                    "done": True,
                    "llm_rewrite": llm_rewrite,
                    "shown_rewrite": shown,
                    "guard_reasons": list(guard_reasons),
                    "seconds": elapsed,
                    "raw_response": raw,
                    "category": item.category,
                }
                save_checkpoint(CHECKPOINT_PATH, ckpt)
                print_item_result(item, outcome)

    write_ratings_sheet(RATINGS_CSV, items=items, outcomes=outcomes)
    guard_reason_counts = tally_guard_reject_reasons(outcomes)

    unnatural = [o for o in outcomes.values() if o.category == "unnatural"]
    controls = [o for o in outcomes.values() if o.category == "control"]
    shown_total = sum(1 for o in outcomes.values() if o.shown_rewrite)
    control_shown = sum(1 for o in controls if o.shown_rewrite)
    control_rate = control_shown / len(controls) if controls else 0.0

    seconds_stats: dict[str, Any] = {}
    if per_sentence_seconds:
        seconds_stats = {
            "mean_s": sum(per_sentence_seconds) / len(per_sentence_seconds),
            "p50_s": percentile_nearest_rank(per_sentence_seconds, 50),
            "p95_s": percentile_nearest_rank(per_sentence_seconds, 95),
            "n": len(per_sentence_seconds),
            "measurement_label": "measured",
        }

    pass_bars = {
        "meaning_kept_and_better_rate_min": {
            "value": 0.85,
            "measurement_label": "estimate",
            "note": "owner rates shown rewrites only",
        },
        "control_rewrite_shown_rate_max": {
            "value": 0.10,
            "measurement_label": "estimate",
        },
        "max_token_edit_distance_cap": {
            "value": MAX_TOKEN_EDIT_DISTANCE_E,
            "measurement_label": "estimate",
        },
    }

    aggregate = {
        "model": model,
        "items_total": len(items),
        "unnatural_count": len(unnatural),
        "control_count": len(controls),
        "shown_rewrite_count": shown_total,
        "shown_on_unnatural": sum(1 for o in unnatural if o.shown_rewrite),
        "shown_on_control": control_shown,
        "control_rewrite_shown_rate": {
            "value": control_rate,
            "measurement_label": "measured" if per_sentence_seconds else "estimate",
        },
        "guard_reject_reason_counts": guard_reason_counts,
        "seconds_per_sentence": seconds_stats,
        "pass_bars": pass_bars,
        "owner_rating_status": "pending",
        "ratings_csv": str(RATINGS_CSV),
        "fr_027_decision": "undecided_pending_owner_ratings",
    }

    report = SpikeReport(
        spike_id=SPIKE_ID,
        created_at=datetime.now(UTC).isoformat(),
        host=host_info(),
        results=[aggregate],
        notes=(
            "Aggregate-only S8 naturalness spike; per-sentence text lives in "
            "evals/s8_items.jsonl and owner ratings CSV. Lemma check uses stdlib "
            "crude_lemma (no spaCy/simplemma)."
        ),
    )
    report_path = write_report(report)
    print(f"Wrote {report_path}")
    print(f"Owner rating sheet: {RATINGS_CSV.resolve()}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="S8 better-way naturalness spike")
    parser.add_argument("--items", type=Path, default=DEFAULT_ITEMS)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--dry-run", action="store_true", help="Write ratings template only")
    args = parser.parse_args(argv)
    if not args.items.is_file():
        print(f"error: missing items file {args.items}", file=sys.stderr)
        return 1
    return run_spike(
        items_path=args.items,
        model=args.model,
        limit=args.limit,
        dry_run=args.dry_run,
    )


if __name__ == "__main__":
    raise SystemExit(main())