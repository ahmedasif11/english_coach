"""Load and validate S2 read-aloud and S5 minimal-pair eval items."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, model_validator

EVALS_DIR = Path("evals")
S2_PATH = EVALS_DIR / "s2_read_aloud.jsonl"
S5_PATH = EVALS_DIR / "s5_minimal_pairs.jsonl"

S2_PLANTED_EXPECTED = 32
S2_CONTROL_EXPECTED = 8
S5_EXPECTED = 30


class S2Error(BaseModel):
    original: str
    replacement: str
    category: str
    start: int = Field(ge=0)
    end: int = Field(gt=0)

    @model_validator(mode="after")
    def _end_after_start(self) -> S2Error:
        if self.end <= self.start:
            msg = "end must be greater than start"
            raise ValueError(msg)
        return self


class S2ReadAloudItem(BaseModel):
    id: str
    text: str
    label: Literal["planted", "control"]
    error: S2Error | None = None

    @model_validator(mode="after")
    def _validate_error(self) -> S2ReadAloudItem:
        if self.label == "control":
            if self.error is not None:
                msg = f"{self.id}: control items must have error=null"
                raise ValueError(msg)
            return self
        if self.error is None:
            msg = f"{self.id}: planted items require error"
            raise ValueError(msg)
        span = self.text[self.error.start : self.error.end]
        if span != self.error.original:
            msg = (
                f"{self.id}: offsets {self.error.start}:{self.error.end} "
                f"do not match original {self.error.original!r} (got {span!r})"
            )
            raise ValueError(msg)
        return self


class S5MinimalPairItem(BaseModel):
    id: str
    word: str
    carrier: str
    contrast: str
    expected_phone: str
    substitute: str
    planted_reading: str
    word_ipa: str

    @model_validator(mode="after")
    def _carrier_matches_word(self) -> S5MinimalPairItem:
        expected = f"I say {self.word} again."
        if self.carrier != expected:
            msg = f"{self.id}: carrier must be {expected!r}, got {self.carrier!r}"
            raise ValueError(msg)
        return self


def _load_jsonl(path: Path) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    with path.open(encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                msg = f"{path}:{line_no}: invalid JSON: {exc}"
                raise ValueError(msg) from exc
    return rows


def load_s2_items(path: Path | None = None) -> list[S2ReadAloudItem]:
    p = path or S2_PATH
    items = [S2ReadAloudItem.model_validate(row) for row in _load_jsonl(p)]
    validate_s2_items(items)
    return items


def load_s5_items(path: Path | None = None) -> list[S5MinimalPairItem]:
    p = path or S5_PATH
    items = [S5MinimalPairItem.model_validate(row) for row in _load_jsonl(p)]
    validate_s5_items(items)
    return items


def validate_s2_items(items: list[S2ReadAloudItem]) -> None:
    ids = [i.id for i in items]
    if len(ids) != len(set(ids)):
        msg = "duplicate S2 ids"
        raise ValueError(msg)
    planted = [i for i in items if i.label == "planted"]
    controls = [i for i in items if i.label == "control"]
    if len(planted) != S2_PLANTED_EXPECTED:
        msg = f"expected {S2_PLANTED_EXPECTED} planted S2 items, got {len(planted)}"
        raise ValueError(msg)
    if len(controls) != S2_CONTROL_EXPECTED:
        msg = f"expected {S2_CONTROL_EXPECTED} control S2 items, got {len(controls)}"
        raise ValueError(msg)


def validate_s5_items(items: list[S5MinimalPairItem]) -> None:
    ids = [i.id for i in items]
    if len(ids) != len(set(ids)):
        msg = "duplicate S5 ids"
        raise ValueError(msg)
    if len(items) != S5_EXPECTED:
        msg = f"expected {S5_EXPECTED} S5 items, got {len(items)}"
        raise ValueError(msg)


def s5_carrier_for_take(item: S5MinimalPairItem, take: Literal["careful", "planted"]) -> str:
    """Spoken carrier text for recording or synthesis."""
    if take == "careful":
        return item.carrier
    return f"I say {item.planted_reading} again."
