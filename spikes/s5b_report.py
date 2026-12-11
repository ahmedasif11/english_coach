"""S5b spike report helpers (aggregate only; no phone strings in committed JSON)."""

from __future__ import annotations

from typing import Any

FORBIDDEN_CLIP_KEYS: frozenset[str] = frozenset(
    {
        "phones_raw",
        "phones_word",
        "phones",
        "phone_string",
        "transcript",
        "text",
        "raw_text",
    }
)

ALLOWED_CLIP_KEYS: frozenset[str] = frozenset(
    {
        "id",
        "take",
        "contrast",
        "flagged",
        "expected_phone",
        "heard_at_target",
        "substitute",
    }
)


class ForbiddenReportFieldError(ValueError):
    """Raised when a clip row or result would leak per-take phone strings."""


def clip_row_for_report(row: dict[str, Any]) -> dict[str, Any]:
    """Return a copy safe for spikes/reports (mirrors S5 owner clip fields)."""
    for key in FORBIDDEN_CLIP_KEYS:
        if key in row:
            msg = f"forbidden report field: {key}"
            raise ForbiddenReportFieldError(msg)
    extra = set(row) - ALLOWED_CLIP_KEYS
    if extra:
        msg = f"unexpected clip fields for committed report: {sorted(extra)}"
        raise ForbiddenReportFieldError(msg)
    return dict(row)


def assert_report_safe(result_block: dict[str, Any]) -> None:
    """Validate a single model result block before write_report."""
    clips = result_block.get("clips")
    if not isinstance(clips, list):
        msg = "clips must be a list"
        raise ForbiddenReportFieldError(msg)
    for row in clips:
        if not isinstance(row, dict):
            msg = "clip row must be dict"
            raise ForbiddenReportFieldError(msg)
        for key in FORBIDDEN_CLIP_KEYS:
            if key in row:
                msg = f"forbidden report field: {key}"
                raise ForbiddenReportFieldError(msg)
        clip_row_for_report(row)