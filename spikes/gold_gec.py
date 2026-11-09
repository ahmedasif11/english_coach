"""Load and validate the gold GEC evaluation set (evals/gold_gec.jsonl)."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_JSONL = REPO_ROOT / "evals" / "gold_gec.jsonl"
DEFAULT_TAXONOMY = REPO_ROOT / "evals" / "gec_taxonomy.json"

GecLabel = Literal["incorrect", "correct", "acceptable"]


class GecEdit(BaseModel):
    start: int
    end: int
    original: str
    replacement: str
    category: str


class GecRow(BaseModel):
    id: str
    text: str
    source: str
    label: GecLabel
    edits: list[GecEdit] = Field(default_factory=list)
    corrected: str
    notes: str | None = None


class GecTaxonomy(BaseModel):
    version: str
    categories: dict[str, dict[str, str]]


def apply_edits(text: str, edits: list[GecEdit]) -> str:
    """Apply span replacements from highest start offset downward."""
    ordered = sorted(edits, key=lambda e: e.start, reverse=True)
    result = text
    for edit in ordered:
        result = result[: edit.start] + edit.replacement + result[edit.end :]
    return result


def load_taxonomy(path: Path = DEFAULT_TAXONOMY) -> GecTaxonomy:
    data = json.loads(path.read_text(encoding="utf-8"))
    return GecTaxonomy.model_validate(data)


def load_rows(path: Path = DEFAULT_JSONL) -> list[GecRow]:
    rows: list[GecRow] = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        stripped = line.strip()
        if not stripped:
            continue
        try:
            raw = json.loads(stripped)
            rows.append(GecRow.model_validate(raw))
        except (json.JSONDecodeError, ValidationError) as exc:
            msg = f"{path}:{line_no}: invalid row: {exc}"
            raise ValueError(msg) from exc
    return rows


def validate_row(row: GecRow, categories: set[str]) -> list[str]:
    errors: list[str] = []
    text_len = len(row.text)

    if row.label in ("correct", "acceptable") and row.edits:
        errors.append(f"{row.id}: {row.label} row must have no edits")

    if row.label == "incorrect" and not row.edits:
        errors.append(f"{row.id}: incorrect row must have at least one edit")

    for idx, edit in enumerate(row.edits):
        if edit.category not in categories:
            errors.append(f"{row.id}: edit[{idx}] unknown category {edit.category!r}")
        if edit.start < 0 or edit.end > text_len or edit.start >= edit.end:
            errors.append(
                f"{row.id}: edit[{idx}] invalid span [{edit.start},{edit.end}) for len={text_len}"
            )
        elif row.text[edit.start : edit.end] != edit.original:
            got = row.text[edit.start : edit.end]
            errors.append(
                f"{row.id}: edit[{idx}] original mismatch: expected {edit.original!r}, got {got!r}"
            )

    applied = apply_edits(row.text, row.edits)
    if applied != row.corrected:
        errors.append(
            f"{row.id}: corrected mismatch: apply_edits={applied!r} vs corrected={row.corrected!r}"
        )

    return errors


def validate_dataset(
    rows: list[GecRow],
    taxonomy: GecTaxonomy,
) -> list[str]:
    errors: list[str] = []
    categories = set(taxonomy.categories)
    seen_ids: set[str] = set()

    for row in rows:
        if row.id in seen_ids:
            errors.append(f"duplicate id: {row.id}")
        seen_ids.add(row.id)
        errors.extend(validate_row(row, categories))

    return errors


def dataset_stats(rows: list[GecRow]) -> dict[str, Any]:
    by_label = Counter(r.label for r in rows)
    by_category = Counter()
    edit_count = 0
    for row in rows:
        for edit in row.edits:
            by_category[edit.category] += 1
            edit_count += 1
    return {
        "rows": len(rows),
        "edits": edit_count,
        "by_label": dict(sorted(by_label.items())),
        "by_category": dict(sorted(by_category.items())),
    }


def print_stats(rows: list[GecRow]) -> None:
    stats = dataset_stats(rows)
    print(f"rows: {stats['rows']}")
    print(f"edits: {stats['edits']}")
    print("by_label:")
    for label, count in stats["by_label"].items():
        print(f"  {label}: {count}")
    print("by_category:")
    for cat, count in stats["by_category"].items():
        print(f"  {cat}: {count}")


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Gold GEC set loader and validator")
    parser.add_argument(
        "--jsonl",
        type=Path,
        default=DEFAULT_JSONL,
        help="Path to gold_gec.jsonl",
    )
    parser.add_argument(
        "--taxonomy",
        type=Path,
        default=DEFAULT_TAXONOMY,
        help="Path to gec_taxonomy.json",
    )
    parser.add_argument(
        "--stats",
        action="store_true",
        help="Print label and category counts (validates first)",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    taxonomy = load_taxonomy(args.taxonomy)
    rows = load_rows(args.jsonl)
    errors = validate_dataset(rows, taxonomy)
    if errors:
        for err in errors:
            print(err, file=sys.stderr)
        return 1
    if args.stats:
        print_stats(rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
