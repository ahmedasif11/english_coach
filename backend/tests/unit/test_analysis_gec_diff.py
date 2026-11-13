from __future__ import annotations

import json
from pathlib import Path

import pytest

import spikes.gec_diff as spike_diff
from backend.app.analysis.gec_diff import (
    DiffEdit,
    derive_edits,
    edit_overlaps_allowlist,
    is_spelling_variant,
    should_drop_style_edit,
    vote_edits_by_pair,
)
from backend.app.analysis.grammar import (
    build_classifier_v2_prompt,
    build_corrector_prompt,
    load_gec_prompts,
)
from spikes.run_gec_eval import build_classifier_v2_prompt as spike_classifier
from spikes.run_gec_eval import build_corrector_prompt as spike_corrector

_REPO = Path(__file__).resolve().parents[3]
_GOLD = _REPO / "evals" / "gold_gec.jsonl"


def _edits_equal(a: list[DiffEdit], b: list[spike_diff.DiffEdit]) -> bool:
    if len(a) != len(b):
        return False
    for x, y in zip(a, b, strict=True):
        if (x.start, x.end, x.original, x.replacement, x.op, x.style) != (
            y.start,
            y.end,
            y.original,
            y.replacement,
            y.op,
            y.style,
        ):
            return False
    return True


def test_derive_edits_parity_gold_rows() -> None:
    if not _GOLD.is_file():
        pytest.skip("gold set missing")
    for line in _GOLD.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if not row.get("corrected"):
            continue
        a = derive_edits(row["text"], row["corrected"])
        b = spike_diff.derive_edits(row["text"], row["corrected"])
        assert _edits_equal(a, b), row.get("id")


def test_prompt_text_matches_spikes() -> None:
    bundle = load_gec_prompts()
    sentence = "Yesterday I go home."
    assert build_corrector_prompt(sentence, bundle) == spike_corrector(sentence)
    edit = derive_edits(sentence, "Yesterday I went home.")[0]
    corrected = "Yesterday I went home."
    assert build_classifier_v2_prompt(sentence, corrected, edit, bundle) == spike_classifier(
        sentence, corrected, edit
    )


@pytest.mark.parametrize(
    ("original", "replacement", "dropped"),
    [
        ("colour", "color", True),
        ("organise", "organize", True),
        ("gray", "grey", True),
        ("go", "went", False),
    ],
)
def test_spelling_variant_style_drop(original: str, replacement: str, dropped: bool) -> None:
    text = f"I {original} things."
    corrected = f"I {replacement} things."
    edits = derive_edits(text, corrected)
    assert edits
    assert should_drop_style_edit(edits[0]) is dropped
    assert is_spelling_variant(original, replacement) is dropped or original == replacement


def test_allowlist_demotes_different_to_not_bare_to() -> None:
    dialect = "It is different to mine."
    assert edit_overlaps_allowlist(
        dialect, dialect.index("different"), dialect.index("to") + 2
    )
    plain = "I went to the store."
    idx = plain.index("to")
    assert not edit_overlaps_allowlist(plain, idx, idx + 2)


def test_vote_edits_by_pair_first_sample_op() -> None:
    text = "She don't like it."
    c1 = "She doesn't like it."
    c2 = "She doesn't like it."
    e1 = derive_edits(text, c1)
    samples = [(c1, e1), (c2, e1)]
    voted = vote_edits_by_pair(samples)
    assert len(voted) == 1
    assert voted[0].votes == 2
    assert voted[0].edit.op == e1[0].op
