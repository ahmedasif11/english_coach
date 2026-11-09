from spikes.s4_common import (
    LABELS,
    MODELS,
    build_blind_key,
    dialogue_blind_map,
    reply_metrics,
    strip_think_blocks,
    turn_seed,
)


def test_blind_map_is_permutation() -> None:
    m1 = dialogue_blind_map("d01_work_intro")
    m2 = dialogue_blind_map("d02_presentation_nerves")
    assert set(m1) == set(LABELS)
    assert set(m1.values()) == set(MODELS)
    assert m1 != m2
    assert len(set(m1.values())) == 3


def test_build_blind_key_all_dialogues() -> None:
    ids = ["d01_work_intro", "d02_presentation_nerves"]
    key = build_blind_key(ids)
    assert set(key) == set(ids)


def test_strip_think_and_metrics() -> None:
    think_wrapped = "\x3cthink\x3esecret\x3c/think\x3e"
    raw = f"Hello there. {think_wrapped} What do you think?"
    cleaned, leaks = strip_think_blocks(raw)
    assert "secret" not in cleaned
    assert leaks >= 1
    metrics = reply_metrics(raw)
    assert metrics["ends_with_question"] is True
    assert metrics["think_leak_count"] >= 1


def test_explicit_correction_detected() -> None:
    metrics = reply_metrics("You should say went instead of go.")
    assert metrics["contains_explicit_correction"] is True


def test_turn_seed_stable() -> None:
    assert turn_seed("d01_work_intro", 0) == turn_seed("d01_work_intro", 0)
    assert turn_seed("d01_work_intro", 1) != turn_seed("d01_work_intro", 0)
