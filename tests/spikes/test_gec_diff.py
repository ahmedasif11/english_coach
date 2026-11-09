import pytest

from spikes.gec_diff import (
    canonical_gold_edits,
    category_id_from_op_type,
    derive_edits,
    edit_spans_overlap,
    is_style_change,
    strip_op_from_category,
)
from spikes.gold_gec import DEFAULT_JSONL, GecEdit, GecRow, load_rows

# T-007f: hand-labelled multi-word spans vs minimal diff (read from gold; do not edit JSONL).
_T007F_ENCODING_ROWS: list[tuple[str, str, str, str, str]] = [
    (
        "gec_023",
        "I bought new phone because my old one broke.",
        "I bought a new phone because my old one broke.",
        "bought new",
        "bought a new",
    ),
    (
        "gec_030",
        "They live in same building as my cousin and me.",
        "They live in the same building as my cousin and me.",
        "in same",
        "in the same",
    ),
    (
        "gec_040",
        "She studies the maths at university with international friends.",
        "She studies maths at university with international friends.",
        "the maths",
        "maths",
    ),
    (
        "gec_060",
        "I belong a local running club near the river.",
        "I belong to a local running club near the river.",
        "belong",
        "belong to",
    ),
    (
        "gec_081",
        "In the morning always I drink tea before I leave.",
        "In the morning I always drink tea before I leave.",
        "always I drink",
        "I always drink",
    ),
    (
        "gec_090",
        "We looking forward to meeting you at the conference hall.",
        "We are looking forward to meeting you at the conference hall.",
        "looking",
        "are looking",
    ),
]


def test_derive_single_replace() -> None:
    edits = derive_edits("Yesterday I go there.", "Yesterday I went there.")
    assert len(edits) == 1
    assert edits[0].original == "go"
    assert edits[0].replacement == "went"
    assert edits[0].start == 12
    assert edits[0].end == 14


def test_derive_unchanged_empty() -> None:
    assert derive_edits("Same text.", "Same text.") == []


def test_style_case_only() -> None:
    assert is_style_change("color", "Color") is True
    assert is_style_change("go", "went") is False


def test_canonical_maps_category() -> None:
    rows = load_rows(DEFAULT_JSONL)
    row = next(r for r in rows if r.id == "gec_001")
    canon = canonical_gold_edits(row)
    assert len(canon) == 1
    assert canon[0].category == "R:VERB:TENSE"


def test_category_id_from_op_type() -> None:
    tax = {"R:VERB:TENSE", "M:DET", "M:VERB", "R:OTHER"}
    assert category_id_from_op_type("R", "VERB:TENSE", tax) == "R:VERB:TENSE"
    assert category_id_from_op_type("M", "DET", tax) == "M:DET"
    assert category_id_from_op_type("M", "VERB", tax) == "M:VERB"
    assert category_id_from_op_type("R", "WO", tax) == "R:OTHER"
    assert strip_op_from_category("M:PREP") == ("M", "PREP")


def test_multiword_gold_diff() -> None:
    row = GecRow(
        id="t",
        text="She is work in a hospital.",
        source="test",
        label="incorrect",
        edits=[
            GecEdit(
                start=4,
                end=11,
                original="is work",
                replacement="has been working",
                category="R:VERB:TENSE",
            )
        ],
        corrected="She has been working in a hospital.",
    )
    canon = canonical_gold_edits(row)
    assert canon
    assert canon[0].category == "R:VERB:TENSE"


def _t007f_row(
    rid: str, text: str, corrected: str, original: str, replacement: str, category: str
) -> GecRow:
  # hand edit span from gold file conventions (search original in text)
    start = text.index(original)
    end = start + len(original)
    return GecRow(
        id=rid,
        text=text,
        source="test",
        label="incorrect",
        edits=[
            GecEdit(
                start=start,
                end=end,
                original=original,
                replacement=replacement,
                category=category,
            )
        ],
        corrected=corrected,
    )


@pytest.mark.parametrize(
    "rid,text,corrected,original,replacement",
    _T007F_ENCODING_ROWS,
    ids=[r[0] for r in _T007F_ENCODING_ROWS],
)
def test_t007f_canonical_category_matches_hand(
    rid: str, text: str, corrected: str, original: str, replacement: str
) -> None:
    cats = {
        "gec_023": "M:DET",
        "gec_030": "M:DET",
        "gec_040": "U:DET",
        "gec_060": "M:PREP",
        "gec_081": "R:WO",
        "gec_090": "M:VERB",
    }
    row = _t007f_row(rid, text, corrected, original, replacement, cats[rid])
    canon = canonical_gold_edits(row)
    assert len(canon) == 1
    assert canon[0].category == cats[rid]


def test_edit_spans_overlap_zero_width_insertions() -> None:
    text = "I bought new phone."
    hand = (2, 12)  # 'bought new'
    ins = derive_edits(text, "I bought a new phone.")[0]
    assert ins.start == ins.end
    assert edit_spans_overlap(
        text, ins.start, ins.end, ins.original, hand[0], hand[1], "bought new"
    )
    assert edit_spans_overlap(
        text, ins.start, ins.end, ins.original, ins.start, ins.end, ""
    )
