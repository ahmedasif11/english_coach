from spikes.s5_metrics import score_minimal_pair


def test_delete_substitute_flags_missing_phone() -> None:
    res = score_minimal_pair(
        take="planted",
        word_ipa="æskt",
        expected_phone="t",
        substitute="delete:t",
        heard_word_phones=["æ", "s", "k"],
    )
    assert res.flagged
