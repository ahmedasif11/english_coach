"""Timed-talk structure markers (cue match only, no LLM)."""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field

from backend.core.errors import ConfigError

_REPO_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_MARKERS_PATH = _REPO_ROOT / "content" / "timed_talk" / "markers.yaml"
_DEFAULT_PROMPTS_PATH = _REPO_ROOT / "content" / "timed_talk" / "prompts.yaml"
_REQUIRED_PROMPT_IDS = frozenset({"tt.opinion", "tt.process", "tt.event"})
_MARKER_IDS: tuple[str, ...] = ("point", "reason", "example")
_POINT_WINDOW_WORDS = 40
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
_TRAILING_PUNCT = ".!?;:"
_DIGIT_TOKEN_RE = re.compile(r"^\d+$")


class MarkerCues(BaseModel):
    point: list[str]
    reason: list[str]
    example: list[str]


class TimedTalkPromptEntry(BaseModel):
    id: str
    kind: Literal["opinion", "process", "event"]
    text: str = Field(min_length=1)
    reviewed_by_owner: bool


def default_markers_path() -> Path:
    return _DEFAULT_MARKERS_PATH


def default_prompts_path() -> Path:
    return _DEFAULT_PROMPTS_PATH


def load_markers_cues(path: Path | None = None) -> MarkerCues:
    resolved = path or default_markers_path()
    if not resolved.is_file():
        raise ConfigError(f"timed talk markers not found: {resolved}")
    with resolved.open(encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    if not isinstance(raw, dict):
        raise ConfigError("markers.yaml must be a mapping")
    try:
        return MarkerCues.model_validate(raw)
    except Exception as exc:
        raise ConfigError(f"invalid markers.yaml: {exc}") from exc


def load_timed_talk_prompts(path: Path | None = None) -> dict[str, TimedTalkPromptEntry]:
    resolved = path or default_prompts_path()
    if not resolved.is_file():
        raise ConfigError(f"timed talk prompts not found: {resolved}")
    with resolved.open(encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    if not isinstance(raw, list):
        raise ConfigError("prompts.yaml must be a list")
    seen: set[str] = set()
    out: dict[str, TimedTalkPromptEntry] = {}
    for item in raw:
        if not isinstance(item, dict):
            raise ConfigError("prompts.yaml entries must be mappings")
        try:
            entry = TimedTalkPromptEntry.model_validate(item)
        except Exception as exc:
            raise ConfigError(f"invalid prompt entry: {exc}") from exc
        if not isinstance(item.get("reviewed_by_owner"), bool):
            raise ConfigError(f"prompt {entry.id!r}: reviewed_by_owner must be a boolean")
        if not entry.text.strip():
            raise ConfigError(f"prompt {entry.id!r}: text must not be empty")
        if entry.id in seen:
            raise ConfigError(f"duplicate prompt id: {entry.id!r}")
        seen.add(entry.id)
        out[entry.id] = entry
    missing = _REQUIRED_PROMPT_IDS - seen
    extra = seen - _REQUIRED_PROMPT_IDS
    if missing or extra:
        raise ConfigError(
            f"prompts.yaml ids must be exactly {_REQUIRED_PROMPT_IDS!r}; "
            f"missing={missing!r} extra={extra!r}"
        )
    return out


@lru_cache(maxsize=1)
def _prompts_by_id() -> dict[str, TimedTalkPromptEntry]:
    return load_timed_talk_prompts()


def lookup_timed_talk_prompt(prompt_id: str) -> TimedTalkPromptEntry | None:
    return _prompts_by_id().get(prompt_id)


def clear_timed_talk_catalog_cache() -> None:
    _prompts_by_id.cache_clear()


@lru_cache(maxsize=1)
def _default_cues() -> MarkerCues:
    return load_markers_cues()


def clear_markers_cache() -> None:
    _default_cues.cache_clear()


def join_learner_text_display(turns: list[dict[str, Any]]) -> str:
    """Join learner text_display in Turn.idx order with a single space."""
    learner = [t for t in turns if t.get("speaker") == "learner"]
    learner.sort(key=lambda t: int(t.get("idx", 0)))
    parts = [str(t.get("text_display") or "").strip() for t in learner]
    parts = [p for p in parts if p]
    return " ".join(parts)


def _word_list(text: str) -> list[str]:
    return [w for w in text.split() if w]


def _cue_pattern(cue: str) -> re.Pattern[str]:
    words = cue.strip().lower().split()
    if not words:
        return re.compile(r"(?!)")
    inner = r"\s+".join(re.escape(w) for w in words)
    return re.compile(rf"(?<!\w){inner}(?!\w)", re.IGNORECASE)


def _find_cue_match(text: str, cue: str) -> re.Match[str] | None:
    return _cue_pattern(cue).search(text)


def _word_index_for_position(text: str, char_pos: int) -> int:
    if char_pos <= 0:
        return 0
    return len(_word_list(text[:char_pos]))


def _digit_is_example_token(token: str) -> bool:
    stripped = token.rstrip(_TRAILING_PUNCT)
    return bool(_DIGIT_TOKEN_RE.match(stripped))


def _digit_match(text: str) -> re.Match[str] | None:
    for m in re.finditer(r"\S+", text):
        if _digit_is_example_token(m.group(0)):
            return m
    return None


def _split_sentences(text: str) -> list[str]:
    if not text.strip():
        return []
    parts = _SENTENCE_SPLIT_RE.split(text.strip())
    return [p.strip() for p in parts if p.strip()]


def _quote_for_match(text: str, match: re.Match[str]) -> str:
    pos = match.start()
    for sentence in _split_sentences(text):
        start = text.find(sentence)
        if start == -1:
            continue
        end = start + len(sentence)
        if start <= pos < end:
            return sentence.strip()
    return text[match.start() : match.end()].strip()


def _match_point(text: str, cues: list[str]) -> tuple[bool, str | None]:
    for cue in cues:
        m = _find_cue_match(text, cue)
        if m is None:
            continue
        idx = _word_index_for_position(text, m.start())
        if idx >= _POINT_WINDOW_WORDS:
            continue
        return True, _quote_for_match(text, m)
    return False, None


def _match_cue_list(text: str, cues: list[str]) -> tuple[bool, str | None]:
    for cue in cues:
        m = _find_cue_match(text, cue)
        if m is not None:
            return True, _quote_for_match(text, m)
    return False, None


def _match_example(text: str, cues: list[str]) -> tuple[bool, str | None]:
    present, quote = _match_cue_list(text, cues)
    if present:
        return present, quote
    m = _digit_match(text)
    if m is not None:
        return True, _quote_for_match(text, m)
    return False, None


def match_structure_markers(
    text: str,
    cues: MarkerCues | None = None,
) -> list[dict[str, Any]]:
    """Return markers in order point, reason, example."""
    resolved = cues or _default_cues()
    joined = (text or "").strip()
    if not joined:
        return [
            {"id": "point", "present": False, "quote": None},
            {"id": "reason", "present": False, "quote": None},
            {"id": "example", "present": False, "quote": None},
        ]
    point_ok, point_q = _match_point(joined, resolved.point)
    reason_ok, reason_q = _match_cue_list(joined, resolved.reason)
    example_ok, example_q = _match_example(joined, resolved.example)
    return [
        {"id": "point", "present": point_ok, "quote": point_q},
        {"id": "reason", "present": reason_ok, "quote": reason_q},
        {"id": "example", "present": example_ok, "quote": example_q},
    ]