#!/usr/bin/env python3
"""Validate concept card seed items against guards G1–G5 (T-070)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import yaml  # noqa: E402

from backend.practice.items import ItemValidationIssue, validate_card_seed_items  # noqa: E402

_LIVE_MESSAGE = (
    "Live corrector check (--live) is not wired in T-070; "
    "use guard_json recorded at authoring time."
)


def _load_card(path: Path) -> dict:
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict):
        msg = f"{path}: card root must be a mapping"
        raise SystemExit(msg)
    return data


def _print_issues(path: Path, issues: list[ItemValidationIssue]) -> None:
    for issue in issues:
        print(f"{path}: item {issue.item_id}: {issue.guard}: {issue.message}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate card seed_items (G1–G5).")
    parser.add_argument("card_yaml", type=Path, help="Path to card YAML")
    parser.add_argument(
        "--live",
        action="store_true",
        help="Run live corrector (not implemented in T-070)",
    )
    args = parser.parse_args(argv)

    if args.live:
        print(_LIVE_MESSAGE, file=sys.stderr)
        return 2

    card = _load_card(args.card_yaml)
    issues = validate_card_seed_items(card)
    if issues:
        _print_issues(args.card_yaml, issues)
        return 1
    print(f"{args.card_yaml}: all seed items pass guards G1–G5")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())