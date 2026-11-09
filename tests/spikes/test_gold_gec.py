from spikes.gold_gec import (
    DEFAULT_JSONL,
    DEFAULT_TAXONOMY,
    GecEdit,
    apply_edits,
    dataset_stats,
    load_rows,
    load_taxonomy,
    validate_dataset,
)


def test_apply_edits_non_overlapping() -> None:
    text = "She go to the store yesterday."
    edits = [
        GecEdit(start=4, end=6, original="go", replacement="went", category="R:VERB:TENSE"),
    ]
    assert apply_edits(text, edits) == "She went to the store yesterday."


def test_taxonomy_loads() -> None:
    tax = load_taxonomy(DEFAULT_TAXONOMY)
    assert tax.version == "v0"
    assert "R:VERB:TENSE" in tax.categories
    assert len(tax.categories) >= 14


def test_gold_gec_jsonl_validates() -> None:
    taxonomy = load_taxonomy(DEFAULT_TAXONOMY)
    rows = load_rows(DEFAULT_JSONL)
    errors = validate_dataset(rows, taxonomy)
    assert errors == [], errors


def test_gold_gec_content_rules() -> None:
    rows = load_rows(DEFAULT_JSONL)
    stats = dataset_stats(rows)
    assert stats["rows"] == 150
    by_label = stats["by_label"]
    incorrect = by_label.get("incorrect", 0)
    assert 95 <= incorrect <= 105
    assert by_label.get("correct", 0) >= 30
    assert by_label.get("acceptable", 0) >= 20

    by_cat = stats["by_category"]
    # top 10 by count must each have at least 5 edits
    top10 = sorted(by_cat.items(), key=lambda x: -x[1])[:10]
    assert len(top10) == 10
    for cat, count in top10:
        assert count >= 5, f"{cat} has only {count} edits in top 10"


def test_incorrect_rows_mostly_one_or_two_errors() -> None:
    rows = load_rows(DEFAULT_JSONL)
    incorrect = [r for r in rows if r.label == "incorrect"]
    assert 95 <= len(incorrect) <= 105
    for row in incorrect:
        assert 1 <= len(row.edits) <= 2, row.id


def test_word_count_spoken_style() -> None:
    rows = load_rows(DEFAULT_JSONL)
    for row in rows:
        n_words = len(row.text.split())
        assert 6 <= n_words <= 25, f"{row.id}: {n_words} words"
