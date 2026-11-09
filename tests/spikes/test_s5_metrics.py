from spikes.s5_metrics import (
    aggregate_s5,
    expected_word_phones,
    score_minimal_pair,
    strip_carrier_phones,
)


def test_score_replace_contrast_planted() -> None:
    res = score_minimal_pair(
        take="planted",
        word_ipa="vɛst",
        expected_phone="v",
        substitute="w",
        heard_word_phones=["w", "ɛ", "s", "t"],
    )
    assert res.flagged


def test_score_careful_no_false_when_correct() -> None:
    res = score_minimal_pair(
        take="careful",
        word_ipa="vɛst",
        expected_phone="v",
        substitute="w",
        heard_word_phones=["v", "ɛ", "s", "t"],
    )
    assert not res.flagged


def test_insert_substitute_flags_extra_phone() -> None:
    res = score_minimal_pair(
        take="planted",
        word_ipa="skuːl",
        expected_phone="s",
        substitute="insert:ɪ",
        heard_word_phones=["ɪ", "s", "k", "u", "l"],
    )
    assert res.flagged


def test_aggregate_s5_rates() -> None:
    agg = aggregate_s5(
        planted_flagged=7,
        planted_total=10,
        careful_flagged=2,
        careful_total=10,
        all_flags=9,
    )
    assert agg["planted_recall"] == 0.7
    assert agg["precision"] == 7 / 9


def test_strip_carrier_extracts_word_phones() -> None:
    word = expected_word_phones("vɛst")
    full = ["aɪ", "s", "eɪ", "v", "ɛ", "s", "t", "ə", "ɡ", "ɛ", "n"]
    got = strip_carrier_phones(full, word_phones=word)
    assert got == word
