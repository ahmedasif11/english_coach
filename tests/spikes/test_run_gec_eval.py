import json
from pathlib import Path

from spikes.gold_gec import DEFAULT_JSONL, DEFAULT_TAXONOMY, GecRow, load_rows, load_taxonomy
from spikes.run_gec_eval import (
    DEFAULT_MODEL_PRIMARY,
    ValidationStats,
    eval_sentence,
    eval_sentence_json_edits,
    eval_sentence_reuse_corrector,
    locate_span,
    parse_corrector_response,
    parse_llm_response,
    run_eval,
    sample_specs_for_model,
    validate_edits_for_sentence,
)


def test_locate_span_unique_only() -> None:
    assert locate_span("aba", "a") is None
    assert locate_span("She go home.", "go") == (4, 6)
    assert locate_span("She go home.", "missing") is None


def test_parse_and_validate_edits_legacy() -> None:
    categories = set(load_taxonomy(DEFAULT_TAXONOMY).categories)
    stats = ValidationStats()
    raw = json.dumps(
        {
            "edits": [
                {
                    "original": "go",
                    "replacement": "went",
                    "category": "R:VERB:TENSE",
                    "confidence": 0.85,
                }
            ]
        }
    )
    parsed = parse_llm_response(raw, categories=categories, stats=stats)
    validated = validate_edits_for_sentence("Yesterday I go there.", parsed, stats=stats)
    assert len(validated) == 1
    assert validated[0].start == 12


def test_parse_corrector() -> None:
    stats = ValidationStats()
    text = parse_corrector_response('{"corrected": "She walks."}', stats)
    assert text == "She walks."


def test_sample_specs_primary_has_three() -> None:
    assert len(sample_specs_for_model(DEFAULT_MODEL_PRIMARY)) == 3
    assert len(sample_specs_for_model("qwen3:1.7b")) == 1


def test_eval_sentence_corrector_fake() -> None:
    row = GecRow(
        id="t1",
        text="Yesterday I go there.",
        source="test",
        label="incorrect",
        edits=[],
        corrected="Yesterday I went there.",
    )
    categories = set(load_taxonomy(DEFAULT_TAXONOMY).categories)
    stats = ValidationStats()

    def llm(_model: str, prompt: str, _temp: float, _seed: int | None) -> str:
        if "Original sentence:" in prompt:
            return json.dumps({"type": "VERB:TENSE", "confidence": 0.9})
        return json.dumps({"corrected": row.corrected})

    sr = eval_sentence(row, DEFAULT_MODEL_PRIMARY, categories, llm, stats, pipeline="corrector")
    assert len(sr.validated_samples) == 3
    assert any(len(s) == 1 for s in sr.validated_samples)
    assert any(e.tier == "confirmed" for e in sr.merged)


def test_eval_sentence_json_edits_fake() -> None:
    row = GecRow(
        id="t1",
        text="Yesterday I go there.",
        source="test",
        label="incorrect",
        edits=[],
        corrected="",
    )
    categories = set(load_taxonomy(DEFAULT_TAXONOMY).categories)
    stats = ValidationStats()

    def llm(_model: str, prompt: str, _temp: float, _seed: int | None) -> str:
        return json.dumps(
            {
                "edits": [
                    {
                        "original": "go",
                        "replacement": "went",
                        "category": "R:VERB:TENSE",
                        "confidence": 0.9,
                    }
                ]
            }
        )

    sr = eval_sentence_json_edits(row, DEFAULT_MODEL_PRIMARY, categories, llm, stats)
    assert len(sr.validated_samples) == 3


def test_eval_sentence_reuse_corrector_fake() -> None:
    row = GecRow(
        id="t_reuse",
        text="Yesterday I go there.",
        source="test",
        label="incorrect",
        edits=[],
        corrected="Yesterday I went there.",
    )
    cached = {
        "samples": [
            {"corrected": row.corrected, "stage": "corrector", "temperature": 0.0, "seed": 42},
        ],
        "validated_samples": [
            [
                {
                    "start": 12,
                    "end": 14,
                    "original": "go",
                    "replacement": "went",
                    "category": "",
                    "confidence": 0.0,
                    "tier": "suspected",
                }
            ]
        ],
    }
    categories = set(load_taxonomy(DEFAULT_TAXONOMY).categories)
    stats = ValidationStats()

    def llm(_model: str, prompt: str, _temp: float, _seed: int | None) -> str:
        if "Original sentence:" in prompt:
            return json.dumps({"type": "VERB:TENSE", "confidence": 0.88})
        return "{}"

    sr = eval_sentence_reuse_corrector(
        row, cached, DEFAULT_MODEL_PRIMARY, categories, llm, stats,
    )
    assert sr.samples
    assert sr.merged
    assert sr.merged[0].category == "R:VERB:TENSE"


def test_run_eval_fake_corrector_end_to_end(tmp_path: Path) -> None:
    rows = load_rows(DEFAULT_JSONL)[:4]
    fake: dict[str, str] = {}
    for row in rows:
        if row.label == "incorrect":
            fake[row.id] = json.dumps({"corrected": row.corrected})
            from spikes.gec_diff import strip_op_from_category

            cat = row.edits[0].category if row.edits else "R:OTHER"
            _op, typ = strip_op_from_category(cat)
            fake[f"classify:{row.id}"] = json.dumps({"type": typ, "confidence": 0.95})
        else:
            fake[row.id] = json.dumps({"corrected": row.text})
        for temp, seed in [(0.0, 42), (0.5, 43), (0.5, 44)]:
            key = f"{row.id}:{temp}:{seed}"
            fake[key] = fake[row.id]

    ckpt = tmp_path / "ckpt.json"
    path = run_eval(
        models=[DEFAULT_MODEL_PRIMARY],
        limit=4,
        checkpoint_path=ckpt,
        resume=False,
        llm_fn=None,
        fake_responses=fake,
        pipeline="corrector",
        report_dir=tmp_path / "reports",
    )
    assert path.is_file()
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["spike_id"] == "S3-gec"
    assert data["results"][0]["pipeline"] == "corrector"
    assert "edit_strict_confirmed_tier" in data["results"][0]["metrics"]
