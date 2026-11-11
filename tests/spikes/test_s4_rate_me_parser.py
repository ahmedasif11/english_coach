from pathlib import Path

from spikes.s4_rate_me_parser import (
    load_rate_me_md,
    parse_rate_me_md,
    rate_me_rows_have_any_score,
)
from spikes.score_s4 import (
    DEFAULT_RATE_ME,
    resolve_rating_rows,
    score_ratings,
)

_SAMPLE_MD = """
## Dialogue: d01_work_intro — Introducing yourself

| Label | Natural | Keeps talking | Length | Level | No lecture | Rank (1=best) | Comment |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A | 4 | 4 | 5 | 4 | 5 | 1 | ok |
| B | 3 | 3 | 4 | 3 | 4 | 2 | |
| C | 2 | 2 | 3 | 2 | 3 | 3 | |
"""


def test_parse_rate_me_md_table_rows() -> None:
    rows = parse_rate_me_md(_SAMPLE_MD)
    assert len(rows) == 3
    assert rows[0].dialogue == "d01_work_intro"
    assert rows[0].label == "A"
    assert rows[0].natural == "4"
    assert rows[0].rank == "1"
    assert rate_me_rows_have_any_score(rows) is True


def test_parse_rate_me_md_empty_cells() -> None:
    empty = """
## Dialogue: d01_work_intro — Topic

| Label | Natural | Keeps talking | Length | Level | No lecture | Rank (1=best) | Comment |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A | | | | | | | |
"""
    rows = parse_rate_me_md(empty)
    assert len(rows) == 1
    assert rate_me_rows_have_any_score(rows) is False


def test_resolve_prefers_csv_when_both_empty(tmp_path: Path) -> None:
    csv_path = tmp_path / "ratings.csv"
    md_path = tmp_path / "RATE_ME.md"
    csv_path.write_text(
        "dialogue,label,natural,keeps_talking,length,level,no_lecture,rank,comment\n"
        "d01_work_intro,A,,,,,,,\n",
        encoding="utf-8",
    )
    md_path.write_text(
        "## Dialogue: d01_work_intro — T\n\n"
        "| Label | Natural | Keeps talking | Length | Level | "
        "No lecture | Rank (1=best) | Comment |\n"
        "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
        "| A | | | | | | | |\n",
        encoding="utf-8",
    )
    _rows, chosen, _errs = resolve_rating_rows(
        csv_path=csv_path, rate_me_path=md_path, source="auto"
    )
    assert chosen == "none"


def test_resolve_conflict_when_both_filled(tmp_path: Path) -> None:
    csv_path = tmp_path / "ratings.csv"
    md_path = tmp_path / "RATE_ME.md"
    csv_path.write_text(
        "dialogue,label,natural,keeps_talking,length,level,no_lecture,rank,comment\n"
        "d01_work_intro,A,4,4,5,4,5,1,\n",
        encoding="utf-8",
    )
    md_path.write_text(_SAMPLE_MD, encoding="utf-8")
    _rows, chosen, errs = resolve_rating_rows(
        csv_path=csv_path, rate_me_path=md_path, source="auto"
    )
    assert chosen == "conflict"
    assert any("both" in e for e in errs)


def test_real_rate_me_scoring_state() -> None:
    if not DEFAULT_RATE_ME.is_file():
        return
    rows = load_rate_me_md(DEFAULT_RATE_ME)
    assert len(rows) >= 10
    assert rate_me_rows_have_any_score(rows) is False
    key = DEFAULT_RATE_ME.parent / "key.json"
    if not key.is_file():
        return
    csv_path = DEFAULT_RATE_ME.parent / "ratings.csv"
    csv_has_scores = False
    if csv_path.is_file():
        from spikes.score_s4 import load_ratings_csv, rating_rows_have_any_score

        csv_has_scores = rating_rows_have_any_score(load_ratings_csv(csv_path))
    payload = score_ratings(
        csv_path,
        key,
        rate_me_path=DEFAULT_RATE_ME,
        source="auto",
    )
    if csv_has_scores:
        assert payload["rating_status"] == "scored"
        assert payload["validation_errors"] == []
    else:
        assert payload["rating_status"] == "no_scores_yet"
