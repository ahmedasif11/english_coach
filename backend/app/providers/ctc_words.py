from __future__ import annotations

import math
from dataclasses import dataclass

from backend.app.providers.base import Word


@dataclass(frozen=True)
class CtcEmission:
    token_id: int
    start_frame: int
    end_frame: int


def ms_per_frame(num_audio_samples: int, num_frames: int, sample_rate: int) -> float:
    """Frame duration from input length and encoder output depth (no hard-coded stride)."""
    if num_frames <= 0 or sample_rate <= 0:
        return 20.0
    audio_ms = 1000.0 * num_audio_samples / sample_rate
    return audio_ms / num_frames


def collapse_ctc_predictions(pred_ids: list[int], *, blank_id: int) -> list[CtcEmission]:
    """Greedy CTC collapse: one emission per maximal run of identical non-blank labels."""
    emissions: list[CtcEmission] = []
    i = 0
    n = len(pred_ids)
    while i < n:
        label = pred_ids[i]
        if label == blank_id:
            i += 1
            continue
        start = i
        i += 1
        while i < n and pred_ids[i] == label:
            i += 1
        emissions.append(CtcEmission(label, start, i - 1))
    return emissions


def _decode_emission_chars(emissions: list[CtcEmission], decode_id: object) -> list[str]:
    chars: list[str] = []
    for em in emissions:
        piece = decode_id(em.token_id)
        if piece:
            chars.append(piece)
    return chars


def group_emissions_into_words(
    emissions: list[CtcEmission],
    *,
    chars: list[str],
    frame_ms: float,
    max_probs: list[float],
) -> list[Word]:
    """Split decoded CTC characters into words on whitespace; attach conf from frame max-probs."""
    if not emissions or len(chars) != len(emissions):
        return []

    words: list[Word] = []
    cur_text: list[str] = []
    cur_frames: list[int] = []
    cur_start_ms: int | None = None

    def _flush() -> None:
        nonlocal cur_text, cur_frames, cur_start_ms
        if not cur_text or cur_start_ms is None or not cur_frames:
            cur_text = []
            cur_frames = []
            cur_start_ms = None
            return
        text = "".join(cur_text).strip()
        if not text:
            cur_text = []
            cur_frames = []
            cur_start_ms = None
            return
        start_f = min(cur_frames)
        end_f = max(cur_frames)
        conf = _mean_frames_conf(cur_frames, max_probs)
        words.append(
            Word(
                text=text,
                start_ms=int(start_f * frame_ms),
                end_ms=int((end_f + 1) * frame_ms),
                conf=conf,
            )
        )
        cur_text = []
        cur_frames = []
        cur_start_ms = None

    for em, ch in zip(emissions, chars, strict=True):
        if ch in {"|", " "} or ch.isspace():
            _flush()
            continue
        if not cur_text:
            cur_start_ms = int(em.start_frame * frame_ms)
        cur_text.append(ch)
        for f in range(em.start_frame, em.end_frame + 1):
            if f not in cur_frames:
                cur_frames.append(f)

    _flush()
    return words


def _mean_frames_conf(frame_idxs: list[int], max_probs: list[float]) -> float:
    if not frame_idxs or not max_probs:
        return float("nan")
    vals = [max_probs[f] for f in frame_idxs if 0 <= f < len(max_probs)]
    if not vals:
        return float("nan")
    return float(sum(vals) / len(vals))


def words_from_ctc_logits(
    logits_row: object,
    *,
    blank_id: int,
    num_audio_samples: int,
    sample_rate: int,
    decode_id: object,
) -> tuple[str, list[Word]]:
    """
    Build transcript text and word list from a single-sequence CTC logit matrix (T x V).

    decode_id: callable mapping token id -> character string.
    """
    import numpy as np

    arr = np.asarray(logits_row, dtype=np.float64)
    if arr.ndim != 2:
        return "", []

    # log-softmax for stability, then exp for probabilities
    shifted = arr - np.max(arr, axis=-1, keepdims=True)
    exp = np.exp(shifted)
    probs = exp / np.sum(exp, axis=-1, keepdims=True)
    max_probs = probs.max(axis=-1).tolist()
    pred_ids = probs.argmax(axis=-1).tolist()

    emissions = collapse_ctc_predictions(pred_ids, blank_id=blank_id)
    chars = _decode_emission_chars(emissions, decode_id)
    text = "".join(chars).replace("|", " ").strip()
    text = " ".join(text.split())

    frame_ms = ms_per_frame(num_audio_samples, len(pred_ids), sample_rate)
    words = group_emissions_into_words(
        emissions, chars=chars, frame_ms=frame_ms, max_probs=max_probs
    )
    return text, words


def mean_word_conf(words: list[Word]) -> float:
    confs = [w.conf for w in words if not math.isnan(w.conf)]
    if not confs:
        return float("nan")
    return sum(confs) / len(confs)
