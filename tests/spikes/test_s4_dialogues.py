from spikes.s4_dialogues import (
    DIALOGUE_COUNT,
    TURNS_PER_DIALOGUE,
    load_dialogues,
    validate_dialogues,
    word_count,
)


def test_s4_dialogue_shape() -> None:
    dialogues = load_dialogues()
    assert len(dialogues) == DIALOGUE_COUNT
    for d in dialogues:
        assert len(d.turns) == TURNS_PER_DIALOGUE
        for turn in d.turns:
            assert 6 <= word_count(turn) <= 35


def test_s4_dialogue_validator_clean() -> None:
    assert validate_dialogues() == []
