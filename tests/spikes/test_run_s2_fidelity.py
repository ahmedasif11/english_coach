from pathlib import Path

from spikes.read_items import load_s2_items
from spikes.run_s2_fidelity import _aggregate_engine, analyse_clip


def test_analyse_clip_surfaced_on_preservation() -> None:
    item = next(i for i in load_s2_items() if i.id == "s2_03")
    row = analyse_clip(
        item,
        Path("dummy.wav"),
        asr_a_name="fake",
        transcript_a="he don't like long meetings on monday",
        transcript_b="he doesn't like long meetings on monday",
        rtf_a=0.1,
        rtf_b=0.2,
    )
    assert row["preserved_by_a"]
    assert row["surfaced"]


def test_aggregate_engine_keys() -> None:
    rows = [
        {
            "label": "planted",
            "surfaced": True,
            "surfaced_filtered": True,
            "preserved_by_a": True,
            "divergence_candidates_raw": 1,
            "divergence_candidates_filtered": 0,
            "false_candidates_raw": 0,
            "false_candidates_filtered": 0,
            "category": "R:VERB:SVA",
            "wer_a": 0.1,
            "wer_b": 0.0,
        },
        {
            "label": "control",
            "control_candidates_raw": 2,
            "control_candidates_filtered": 0,
            "divergence_candidates_raw": 2,
            "divergence_candidates_filtered": 0,
            "wer_a": 0.0,
            "wer_b": 0.0,
        },
    ]
    agg = _aggregate_engine(rows, filtered=True)
    assert agg["a_b_surfacing_rate"] == 1.0
