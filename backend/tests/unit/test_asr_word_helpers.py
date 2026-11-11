from __future__ import annotations

import math

import numpy as np
import pytest

from backend.app.providers.ctc_words import (
    collapse_ctc_predictions,
    group_emissions_into_words,
    ms_per_frame,
    words_from_ctc_logits,
)
from backend.app.providers.sherpa_words import mean_word_conf, merge_sherpa_tokens_to_words


def test_merge_sherpa_tokens_sentencepiece() -> None:
    tokens = [" He", "ll", "o", " world", "."]
    ts = [0.0, 0.16, 0.32, 0.48, 0.72]
    lps = [-0.5, -0.01, -0.01, -0.2, -0.6]
    words = merge_sherpa_tokens_to_words(tokens, ts, lps, audio_end_s=0.9)
    assert [w.text for w in words] == ["Hello", "world", "."]
    assert words[0].start_ms == 0
    assert words[0].end_ms == pytest.approx(480, abs=5)
    assert words[0].conf == pytest.approx(math.exp(sum(lps[:3]) / 3), rel=1e-3)


def test_sherpa_mean_conf_ignores_nan() -> None:
    from backend.app.providers.base import Word

    words = [
        Word(text="a", start_ms=0, end_ms=10, conf=float("nan")),
        Word(text="b", start_ms=10, end_ms=20, conf=0.5),
    ]
    assert mean_word_conf(words) == 0.5


def test_collapse_ctc_runs() -> None:
    blank = 0
    pred = [0, 1, 1, 0, 2, 2, 2, 0, 1]
    emissions = collapse_ctc_predictions(pred, blank_id=blank)
    assert [(e.token_id, e.start_frame, e.end_frame) for e in emissions] == [
        (1, 1, 2),
        (2, 4, 6),
        (1, 8, 8),
    ]


def test_ms_per_frame_from_ratio() -> None:
    assert ms_per_frame(16_000, 50, 16_000) == pytest.approx(20.0)


def test_ctc_words_from_synthetic_logits() -> None:
    blank = 0
    vocab = {0: "", 1: "h", 2: "i", 3: "|"}
    t = 8
    v = 4
    logits = np.full((t, v), -10.0, dtype=np.float64)
    # frames: blank h h | blank i blank blank -> hi
    seq = [0, 1, 1, 3, 0, 2, 0, 0]
    for f, tid in enumerate(seq):
        logits[f, tid] = 2.0

    text, words = words_from_ctc_logits(
        logits,
        blank_id=blank,
        num_audio_samples=8000,
        sample_rate=16_000,
        decode_id=lambda i: vocab.get(i, ""),
    )
    assert "hi" in text.replace(" ", "").lower() or text == "hi"
    assert len(words) >= 1
    assert not math.isnan(words[0].conf)
    assert words[0].conf > 0.5


def test_group_emissions_skips_pipe_boundary() -> None:
    from backend.app.providers.ctc_words import CtcEmission

    emissions = [
        CtcEmission(1, 0, 1),
        CtcEmission(2, 2, 2),
        CtcEmission(3, 4, 4),
        CtcEmission(4, 6, 6),
        CtcEmission(5, 8, 8),
    ]
    chars = ["a", "b", "|", "c", "d"]
    words = group_emissions_into_words(
        emissions, chars=chars, frame_ms=20.0, max_probs=[0.9, 0.9, 0.1, 0.8, 0.85]
    )
    assert [w.text for w in words] == ["ab", "cd"]
