from __future__ import annotations

import math
from dataclasses import dataclass

from backend.app.providers.base import Word


@dataclass(frozen=True)
class _WordBuild:
    text: str
    start_s: float
    end_s: float
    log_probs: tuple[float, ...]


def _is_word_start_token(token: str, *, index: int) -> bool:
    if index == 0:
        return True
    if token.startswith(" ") or token.startswith("▁"):
        return True
    stripped = token.strip()
    return bool(len(stripped) == 1 and not stripped.isalnum())


def _piece_text(token: str) -> str:
    return token.lstrip(" ▁")


def merge_sherpa_tokens_to_words(
    tokens: list[str],
    timestamps: list[float],
    log_probs: list[float] | None,
    *,
    audio_end_s: float,
) -> list[Word]:
    """Merge SentencePiece-style tokens into words with timestamps and confidence."""
    if not tokens:
        return []

    builds: list[_WordBuild] = []
    cur_parts: list[str] = []
    cur_lps: list[float] = []
    cur_start: float | None = None

    def _end_s_for(index: int) -> float:
        if index + 1 < len(timestamps):
            return timestamps[index + 1]
        return audio_end_s

    def _flush(end_s: float) -> None:
        nonlocal cur_parts, cur_lps, cur_start
        if not cur_parts or cur_start is None:
            cur_parts = []
            cur_lps = []
            cur_start = None
            return
        text = "".join(cur_parts)
        if text:
            builds.append(
                _WordBuild(
                    text=text,
                    start_s=cur_start,
                    end_s=max(end_s, cur_start),
                    log_probs=tuple(cur_lps),
                )
            )
        cur_parts = []
        cur_lps = []
        cur_start = None

    for i, tok in enumerate(tokens):
        if _is_word_start_token(tok, index=i) and cur_parts:
            _flush(_end_s_for(i - 1))
        if not cur_parts:
            cur_start = timestamps[i] if i < len(timestamps) else 0.0
        part = _piece_text(tok)
        if part:
            cur_parts.append(part)
        if log_probs is not None and i < len(log_probs):
            cur_lps.append(float(log_probs[i]))
        if i == len(tokens) - 1:
            _flush(_end_s_for(i))

    out: list[Word] = []
    for b in builds:
        conf = _log_probs_to_conf(b.log_probs)
        out.append(
            Word(
                text=b.text,
                start_ms=int(b.start_s * 1000),
                end_ms=int(max(b.end_s, b.start_s) * 1000),
                conf=conf,
            )
        )
    return out


def _log_probs_to_conf(log_probs: tuple[float, ...]) -> float:
    if not log_probs:
        return float("nan")
    mean_lp = sum(log_probs) / len(log_probs)
    return float(math.exp(mean_lp))


def sherpa_result_to_words(
    result: object,
    *,
    duration_ms: int,
    log_probs: list[float] | None = None,
) -> list[Word]:
    tokens = list(getattr(result, "tokens", None) or [])
    timestamps = list(getattr(result, "timestamps", None) or [])
    if not tokens:
        text = str(getattr(result, "text", "") or "").strip()
        if not text:
            return []
        return [
            Word(
                text=text,
                start_ms=0,
                end_ms=max(1, duration_ms),
                conf=float("nan"),
            )
        ]

    ys = log_probs
    if ys is None:
        raw = getattr(result, "ys_log_probs", None)
        ys = [float(x) for x in raw] if raw is not None else None

    audio_end_s = max(duration_ms / 1000.0, timestamps[-1] if timestamps else 0.0)
    if not timestamps and tokens:
        timestamps = [0.0] * len(tokens)
    words = merge_sherpa_tokens_to_words(tokens, timestamps, ys, audio_end_s=audio_end_s)
    if words:
        return words

    text = str(getattr(result, "text", "") or "").strip()
    if text:
        return [
            Word(
                text=text,
                start_ms=0,
                end_ms=max(1, duration_ms),
                conf=float("nan"),
            )
        ]
    return []


def mean_word_conf(words: list[Word]) -> float:
    confs = [w.conf for w in words if not math.isnan(w.conf)]
    if not confs:
        return float("nan")
    return sum(confs) / len(confs)
