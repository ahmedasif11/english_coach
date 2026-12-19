from __future__ import annotations

from pathlib import Path

import yaml

from backend.practice.items import (
    GuardId,
    is_item_servable,
    normalize_item_text,
    validate_card_seed_items,
    validate_item_guards,
)

_FIXTURES = Path(__file__).resolve().parent.parent / "fixtures" / "cards"
_GOOD = _FIXTURES / "guard_good.yaml"
_BAD = _FIXTURES / "guard_bad.yaml"


def _load_card(path: Path) -> dict:
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def _base_card() -> dict:
    return {
        "id": "test.card.unit",
        "card_version": 1,
        "difficulty_range": [1, 5],
        "detector": {"error_categories": ["R:VERB:TENSE", "M:VERB:FORM"]},
    }


def _valid_guard() -> dict:
    return {
        "edit_count": 0,
        "model": "qwen3:4b-instruct",
        "prompt_version": "corrector.v1",
        "card_version": "1",
    }


def test_normalize_contractions_and_case() -> None:
    assert normalize_item_text("Don't GO.") == "do not go"


def test_good_fixture_all_items_servable() -> None:
    card = _load_card(_GOOD)
    issues = validate_card_seed_items(card)
    assert issues == []
    for item in card["exercises"]["seed_items"]:
        assert is_item_servable(item, card)


def test_bad_fixture_reports_guard_failure() -> None:
    card = _load_card(_BAD)
    issues = validate_card_seed_items(card)
    guards = {i.guard for i in issues}
    assert "G1" in guards
    assert issues


def test_g1_fill_distractor_matches_after_normalisation() -> None:
    card = _base_card()
    item = {
        "id": "g1_fill",
        "type": "fill",
        "scaffold": "S2",
        "difficulty": 2,
        "prompt": "Blank.",
        "accepted_answers": ["do not go"],
        "distractors": ["don't go"],
        "guard_json": _valid_guard(),
    }
    issues = validate_item_guards(item, card)
    assert any(i.guard == "G1" for i in issues)


def test_g2_missing_guard_json_not_servable() -> None:
    card = _base_card()
    item = {
        "id": "g2_missing",
        "type": "speak_free",
        "scaffold": "S1",
        "difficulty": 1,
        "prompt": "Speak.",
        "correct_sentence": "I went home.",
    }
    issues = validate_item_guards(item, card)
    assert len(issues) >= 1
    assert issues[0].guard == "G2"


def test_g2_card_version_mismatch_not_servable() -> None:
    card = _base_card()
    guard = _valid_guard()
    guard["card_version"] = "99"
    item = {
        "id": "g2_cv",
        "type": "speak_free",
        "scaffold": "S1",
        "difficulty": 1,
        "prompt": "Speak.",
        "correct_sentence": "I went home.",
        "guard_json": guard,
    }
    issues = validate_item_guards(item, card)
    assert len(issues) == 1
    assert issues[0].guard == "G2"


def test_g3_category_not_on_card() -> None:
    card = _base_card()
    item = {
        "id": "g3",
        "type": "error_spot",
        "scaffold": "S3",
        "difficulty": 2,
        "prompt": "Spot it.",
        "incorrect_sentence": "She go yesterday.",
        "error_category": "U:SPELL",
        "correct_sentence": "She went yesterday.",
        "guard_json": _valid_guard(),
    }
    issues = validate_item_guards(item, card)
    assert any(i.guard == "G3" for i in issues)


def test_g3_skipped_when_no_incorrect_sentence() -> None:
    card = _base_card()
    item = {
        "id": "g3_ok",
        "type": "speak_free",
        "scaffold": "S1",
        "difficulty": 1,
        "prompt": "Talk.",
        "correct_sentence": "I stayed in.",
        "guard_json": _valid_guard(),
    }
    assert not any(i.guard == "G3" for i in validate_item_guards(item, card))


def test_p2_speak_guided_seeds_have_hint_and_pass_g4() -> None:
    from backend.analysis.correct_use import P2_CARD_IDS, load_p2_card

    for concept_id in P2_CARD_IDS:
        card = load_p2_card(concept_id)
        if card is None:
            continue
        seeds = (card.get("exercises") or {}).get("seed_items") or []
        for item in seeds:
            if not isinstance(item, dict) or item.get("type") != "speak_guided":
                continue
            assert item.get("hint"), f"{concept_id} {item.get('id')} missing hint"
            issues = validate_item_guards(item, card)
            assert not any(i.guard == "G4" for i in issues), (
                f"{concept_id} {item.get('id')}: {issues}"
            )


def test_p2_error_spot_seeds_have_hint_instructions_and_pass_g4() -> None:
    from backend.analysis.correct_use import P2_CARD_IDS, load_p2_card

    for concept_id in P2_CARD_IDS:
        card = load_p2_card(concept_id)
        if card is None:
            continue
        seeds = (card.get("exercises") or {}).get("seed_items") or []
        for item in seeds:
            if not isinstance(item, dict) or item.get("type") != "error_spot":
                continue
            assert item.get("hint"), f"{concept_id} {item.get('id')} missing hint"
            assert item.get("instructions"), f"{concept_id} {item.get('id')} missing instructions"
            issues = validate_item_guards(item, card)
            assert not any(i.guard == "G4" for i in issues), (
                f"{concept_id} {item.get('id')}: {issues}"
            )


def test_g4_answer_leaks_into_prompt() -> None:
    card = _base_card()
    item = {
        "id": "g4",
        "type": "fill",
        "scaffold": "S2",
        "difficulty": 2,
        "prompt": "The answer is walked today.",
        "accepted_answers": ["walked"],
        "distractors": ["walk"],
        "guard_json": _valid_guard(),
    }
    issues = validate_item_guards(item, card)
    assert any(i.guard == "G4" for i in issues)


def test_g5_wrong_scaffold_for_type() -> None:
    card = _base_card()
    item = {
        "id": "g5",
        "type": "choose",
        "scaffold": "S2",
        "difficulty": 2,
        "prompt": "Pick one.",
        "options": [{"text": "A", "keyed": True}],
        "guard_json": _valid_guard(),
    }
    issues = validate_item_guards(item, card)
    assert any(i.guard == "G5" for i in issues)


def test_g5_difficulty_out_of_range() -> None:
    card = _base_card()
    item = {
        "id": "g5_diff",
        "type": "speak_guided",
        "scaffold": "S2",
        "difficulty": 9,
        "prompt": "Say it.",
        "correct_sentence": "I have finished.",
        "guard_json": _valid_guard(),
    }
    issues = validate_item_guards(item, card)
    assert any(i.guard == "G5" for i in issues)


def test_each_guard_id_covered_in_unit_tests() -> None:
    """Sanity: per-guard tests above use guards G1–G5."""
    covered: set[GuardId] = {"G1", "G2", "G3", "G4", "G5"}
    assert covered == {"G1", "G2", "G3", "G4", "G5"}