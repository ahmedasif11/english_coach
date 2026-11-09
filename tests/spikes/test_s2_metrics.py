from spikes.s2_metrics import (
    normalize_s2_text,
    preserved_by_asr_a,
    s2_word_error_rate,
    surfaced_error,
)


def test_normalize_expands_contractions_and_digits() -> None:
    toks = normalize_s2_text("He doesn't like two pets.").split()
    assert "does" in toks and "not" in toks


def test_preserved_by_asr_a_detects_planted_token() -> None:
    read = "He don't like meetings."
    a = "he don't like meetings"
    assert preserved_by_asr_a(
        read, a, error_original="don't", error_start=3, error_end=8
    )


def test_surfaced_when_a_preserves_planted() -> None:
    read = "She go to work."
    a = "she go to work"
    b = "she goes to work"
    assert surfaced_error(read, a, b, error_original="go", error_start=4, error_end=6)


def test_wer_uses_normalization() -> None:
    assert s2_word_error_rate("Hello, world!", "hello world") == 0.0
