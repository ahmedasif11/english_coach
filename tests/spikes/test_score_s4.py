from pathlib import Path

from spikes.s4_rate_me_parser import parse_rate_me_md
from spikes.score_s4 import (
    load_ratings_csv,
    rate_me_table_to_rating_rows,
    resolve_rating_rows,
    score_ratings,
    unblind_ratings,
    validate_ratings,
    verdict_from_summaries,
)


def _write_sample_rating_csv(path: Path, dialogue: str = "d01_work_intro") -> None:
    path.write_text(
        "\n".join(
            [
                "dialogue,label,natural,keeps_talking,length,level,no_lecture,rank,comment",
                f"{dialogue},A,4,4,5,4,5,1,",
                f"{dialogue},B,3,3,4,3,4,2,",
                f"{dialogue},C,2,2,3,2,3,3,",
            ]
        )
        + "\n",
        encoding="utf-8",
    )


def test_validate_and_unblind(tmp_path: Path) -> None:
    csv_path = tmp_path / "ratings.csv"
    _write_sample_rating_csv(csv_path)
    rows = load_ratings_csv(csv_path)
    key = {
        "d01_work_intro": {"A": "qwen3:4b-instruct", "B": "gemma3:4b", "C": "qwen3:1.7b"},
    }
    errors = validate_ratings(rows, dialogue_ids=["d01_work_intro"])
    assert errors == []
    unblinded = unblind_ratings(rows, key)
    assert unblinded[0]["model"] == "qwen3:4b-instruct"
    assert unblinded[0]["label"] == "A"


def test_validate_bad_rank(tmp_path: Path) -> None:
    csv_path = tmp_path / "ratings.csv"
    csv_path.write_text(
        "dialogue,label,natural,keeps_talking,length,level,no_lecture,rank,comment\n"
        "d01_work_intro,A,4,4,5,4,5,2,\n"
        "d01_work_intro,B,3,3,4,3,4,2,\n"
        "d01_work_intro,C,2,2,3,2,3,3,\n",
        encoding="utf-8",
    )
    rows = load_ratings_csv(csv_path)
    errors = validate_ratings(rows, dialogue_ids=["d01_work_intro"])
    assert any("rank" in e for e in errors)


def test_verdict_acceptable() -> None:
    human = {
        "qwen3:4b-instruct": {"mean_overall_score": 4.0, "mean_rank": 1.2, "first_place_count": 6},
        "gemma3:4b": {"mean_overall_score": 3.0, "mean_rank": 2.1, "first_place_count": 2},
        "qwen3:1.7b": {"mean_overall_score": 2.5, "mean_rank": 2.7, "first_place_count": 2},
    }
    auto = {
        "qwen3:4b-instruct": {"explicit_correction_rate_pct": 5.0},
        "gemma3:4b": {"explicit_correction_rate_pct": 0.0},
        "qwen3:1.7b": {"explicit_correction_rate_pct": 15.0},
    }
    v = verdict_from_summaries(human, auto)
    assert "qwen3:4b-instruct" in v["acceptable_models"]
    assert v["clear_winner_model"] == "qwen3:4b-instruct"


def test_score_ratings_from_rate_me_md(tmp_path: Path) -> None:
    md_path = tmp_path / "RATE_ME.md"
    csv_path = tmp_path / "ratings.csv"
    csv_path.write_text(
        "dialogue,label,natural,keeps_talking,length,level,no_lecture,rank,comment\n"
        "d01_work_intro,A,,,,,,,\n",
        encoding="utf-8",
    )
    md_path.write_text(
        "## Dialogue: d01_work_intro — Topic\n\n"
        "| Label | Natural | Keeps talking | Length | Level | "
        "No lecture | Rank (1=best) | Comment |\n"
        "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
        "| A | 5 | 4 | 4 | 4 | 5 | 1 | |\n"
        "| B | 4 | 3 | 3 | 3 | 4 | 2 | |\n"
        "| C | 3 | 2 | 2 | 2 | 3 | 3 | |\n",
        encoding="utf-8",
    )
    key_path = tmp_path / "key.json"
    key_path.write_text(
        '{"d01_work_intro": {"A": "qwen3:4b-instruct", "B": "gemma3:4b", "C": "qwen3:1.7b"}}\n',
        encoding="utf-8",
    )
    table = parse_rate_me_md(md_path.read_text(encoding="utf-8"))
    rows = rate_me_table_to_rating_rows(table)
    assert len(rows) == 3
    _rows, chosen, _ = resolve_rating_rows(
        csv_path=csv_path, rate_me_path=md_path, source="auto"
    )
    assert chosen == "md"
    payload = score_ratings(csv_path, key_path, rate_me_path=md_path, source="auto")
    assert payload["validation_errors"] == []
    assert payload["ratings_source"] == "md"
    assert payload["human_summary_by_model"]["gemma3:4b"]["mean_rank"] == 2.0


def test_score_ratings_pipeline(tmp_path: Path) -> None:
    csv_path = tmp_path / "ratings.csv"
    key_path = tmp_path / "key.json"
    _write_sample_rating_csv(csv_path)
    key_path.write_text(
        '{"d01_work_intro": {"A": "qwen3:4b-instruct", "B": "gemma3:4b", "C": "qwen3:1.7b"}}\n',
        encoding="utf-8",
    )
    payload = score_ratings(csv_path, key_path)
    assert payload["validation_errors"] == []
    assert payload["human_summary_by_model"]["qwen3:4b-instruct"]["mean_rank"] == 1.0
