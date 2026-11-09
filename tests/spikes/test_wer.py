from spikes.wer import normalize_for_wer, word_error_rate


def test_normalize_for_wer_strips_punctuation() -> None:
    assert normalize_for_wer("Hello, world!") == "hello world"


def test_wer_perfect_match() -> None:
    ref = "The quick brown fox"
    assert word_error_rate(ref, "The quick brown fox") == 0.0


def test_wer_one_substitution() -> None:
    wer = word_error_rate("one two three", "one four three")
    assert abs(wer - 1 / 3) < 0.01


def test_wer_case_insensitive() -> None:
    assert word_error_rate("Hello World", "hello world") == 0.0


def test_wer_empty_hypothesis() -> None:
    assert word_error_rate("a b", "") == 1.0
