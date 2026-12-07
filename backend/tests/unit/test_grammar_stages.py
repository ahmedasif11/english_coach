from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
import yaml
from sqlalchemy.orm import Session, sessionmaker

from backend.analysis.gec_diff import (
    GEC_CATEGORY_IDS,
    category_id_from_op_type,
    derive_edits,
)
from backend.analysis.grammar import (
    build_corrector_prompt,
    build_norm_token_map,
    display_tokens_with_spans,
    divergence_support_for_edit,
    edit_to_display_char_span,
    load_gec_prompts,
    load_grammar_map,
    load_grammar_runtime,
    mean_conf_for_edit,
    run_grammar_stage6,
    words_conf_aligned,
)
from backend.core.config import load_settings
from backend.core.errors import ConfigError, ProviderTimeout, ProviderUnavailable
from backend.jobs.analyze import ANALYZE_STAGE_ORDER, AnalyzeDeps, build_analyze_handler
from backend.jobs.runner import JobRunner
from backend.learner.concepts import load_concepts
from backend.models_mgr.manager import ModelManager
from backend.models_mgr.registry import ModelRegistry, RoleName
from backend.providers.base import LLMOptions, Msg
from backend.providers.fakes import FakeLLM
from backend.storage.db import create_engine_for_settings, run_migrations
from backend.storage.models import Session as SessionRow
from backend.storage.models import Turn
from backend.tests.unit.manager_yaml_stub import stub_manager_yaml_config
from backend.tests.unit.test_divergence_gate import FakeAsrB, _default_grammar_deps


class GecScriptedLLM(FakeLLM):
    def __init__(self, *, fail_timeouts: int = 0, unavailable: bool = False) -> None:
        super().__init__()
        self.fail_timeouts = fail_timeouts
        self.unavailable = unavailable
        self.calls = 0
        self.prompts: list[str] = []

    async def chat(
        self,
        messages: list[Msg],
        *,
        schema: dict | None = None,
        stream: bool = False,
        options: LLMOptions,
    ) -> str | AsyncIterator[str]:
        if self.unavailable:
            from backend.core.errors import ProviderUnavailable

            raise ProviderUnavailable("llm down")
        self.calls += 1
        text = messages[0].content if messages else ""
        self.prompts.append(text)
        if self.fail_timeouts > 0 and "Sentence:" in text and "error TYPE" not in text:
            self.fail_timeouts -= 1
            raise ProviderTimeout("slow")
        if "Return JSON with key" in text and "corrected" in text:
            # corrector
            if "Yesterday I go" in text:
                corrected = "Yesterday I went home."
            elif "She don't" in text:
                corrected = "She doesn't like spicy food."
            elif "different to" in text:
                corrected = text.split("Sentence:\n", 1)[-1].split("\n", 1)[0]
            else:
                line = text.split("Sentence:\n", 1)[-1].split("\n", 1)[0]
                corrected = line
            return json.dumps({"corrected": corrected})
        if "error TYPE" in text:
            if "invalid" in text:
                return json.dumps({"type": "OTHER", "confidence": 0.2})
            return json.dumps({"type": "VERB:TENSE", "confidence": 0.9})
        return json.dumps({"corrected": "ok"})


def _manager_with_gec_llm(
    llm: GecScriptedLLM,
    *,
    include_asr: bool = False,
    fake_asr: FakeAsrB | None = None,
) -> ModelManager:
    live = ("asr_a", "conversation_llm", "tts_coach", "vad")
    profiles: dict[str, tuple[str, ...]] = {
        "live": live,
        "analysis": ("analysis_llm",),
    }
    if include_asr:
        profiles["analysis"] = ("asr_b", "analysis_llm")
    cfg = stub_manager_yaml_config(profiles=profiles)  # type: ignore[arg-type]

    def create(role: RoleName) -> Any:
        if role == "analysis_llm":
            return llm
        if role == "asr_b" and fake_asr is not None:
            return fake_asr
        return FakeAsrB(name=f"fake_{role}")

    noop = lambda _p, _r: None  # noqa: E731
    reg = ModelRegistry(config=cfg, create=create, load=noop, unload=noop)
    return ModelManager(registry=reg, initial_profile="live")


@pytest.fixture
def session_factory(tmp_path, monkeypatch) -> sessionmaker[Session]:
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setenv("ENGLISH_COACH_DATA_DIR", str(data))
    settings = load_settings()
    run_migrations(settings)
    engine = create_engine_for_settings(settings)
    factory = sessionmaker(bind=engine, autoflush=False)
    yield factory
    engine.dispose()


def _enqueue_analyze(runner: JobRunner, session_id: int, **payload_extra: Any) -> int:
    payload: dict[str, Any] = {"session_id": session_id, "stages": {}, "progress": 0.0}
    payload.update(payload_extra)
    return runner.enqueue("analyze_session", payload)


async def _wait_until(predicate, *, timeout: float = 30.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        await asyncio.sleep(0.02)
    raise AssertionError("timeout")


def _add_turn(
    factory: sessionmaker[Session],
    *,
    text: str,
    words_json: str | None = None,
    asr_info: str | None = None,
) -> tuple[int, int]:
    with factory() as db:
        sess = SessionRow(mode="conversation", status="analyzing")
        db.add(sess)
        db.flush()
        turn = Turn(
            session_id=sess.id,
            idx=0,
            speaker="learner",
            text_display=text,
            words_json=words_json,
            asr_info_json=asr_info,
        )
        db.add(turn)
        db.commit()
        return sess.id, turn.id


def _turn_row(
    text_display: str,
    tokens: list[str],
    *,
    words_conf: list[float | None] | None = None,
    reduced: bool = False,
    typed: bool = False,
    kept: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    display_tokens = display_tokens_with_spans(text_display)
    if words_conf is None:
        words_conf = words_conf_aligned(display_tokens, None)
    norm_map_ok, display_to_norm = build_norm_token_map(display_tokens, tokens)
    return {
        "turn_id": 1,
        "idx": 0,
        "text_display": text_display,
        "display_tokens": display_tokens,
        "words_conf": words_conf,
        "typed": typed,
        "reduced_confidence": reduced,
        "kept_candidates": kept or [],
        "norm_map_ok": norm_map_ok,
        "display_to_norm": display_to_norm,
        "stage1_tokens": list(tokens),
    }


def _stage4_payload(
    turn: dict[str, Any],
    sentences: list[dict[str, Any]],
    *,
    gec: str = "ok",
) -> dict[str, Any]:
    return {"gec": gec, "turns": [turn], "sentences": sentences}


def _sent_blob(text: str, *, sent_idx: int = 0, offset: int = 0) -> dict[str, Any]:
    return {
        "turn_id": 1,
        "idx": 0,
        "sent_idx": sent_idx,
        "text": text,
        "sent_token_offset": offset,
        "n_valid_samples": 3,
        "edits": [],
    }


def _run_stage6(stage4: dict[str, Any], stage5: dict[str, Any]) -> dict[str, Any]:
    settings = load_settings()
    return run_grammar_stage6(
        grammar=settings.grammar,
        grammar_map=load_grammar_map(),
        stage4=stage4,
        stage5=stage5,
    )


def test_grammar_map_loader(tmp_path: Path) -> None:
    load_grammar_map()
    bad = tmp_path / "bad_map.yaml"
    bad.write_text("version: gmap.v1\nmap:\n  R:OTHER: missing.concept\n", encoding="utf-8")
    with pytest.raises(ConfigError):
        load_grammar_map(bad)
    bad.write_text("version: gmap.v1\nmap:\n  R:OTHER: gram.other.general\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="must cover every"):
        load_grammar_map(bad)


def test_grammar_map_rejects_unknown_concept(tmp_path: Path) -> None:
    src = Path(__file__).resolve().parents[3] / "content" / "concepts" / "grammar_map.yaml"
    data = yaml.safe_load(src.read_text(encoding="utf-8"))
    data["map"]["R:VERB:TENSE"] = "gram.not.a.real.concept"
    bad = tmp_path / "bad_target.yaml"
    bad.write_text(yaml.dump(data), encoding="utf-8")
    with pytest.raises(ConfigError, match="not in concept seed"):
        load_grammar_map(bad)


def test_concept_seed_includes_six_new_grammar_concepts() -> None:
    ids = {e.id for e in load_concepts()}
    for cid in (
        "gram.verb.tense",
        "gram.verb.form",
        "gram.prep.general",
        "gram.order.general",
        "gram.adj.form",
        "gram.other.general",
    ):
        assert cid in ids


def test_stage6_votes_and_allowlist() -> None:
    settings = load_settings()
    text = "It is different to mine."
    tokens = ["it", "is", "different", "to", "mine"]
    turn = _turn_row(text, tokens)
    stage4 = _stage4_payload(
        turn,
        [
            {
                "turn_id": 1,
                "idx": 0,
                "sent_idx": 0,
                "text": text,
                "sent_token_offset": 0,
                "n_valid_samples": 3,
                "edits": [],
            }
        ],
    )
    stage5 = {
        "edits": [
            {
                "turn_id": 1,
                "idx": 0,
                "sent_idx": 0,
                "start": 6,
                "end": 18,
                "original": "different to",
                "replacement": "different from",
                "op": "R",
                "votes": 2,
                "corrected": "It is different from mine.",
                "type": "PREP",
                "category_id": "R:PREP",
                "classifier_conf": 0.9,
            }
        ]
    }
    out = run_grammar_stage6(
        grammar=settings.grammar,
        grammar_map=load_grammar_map(),
        stage4=stage4,
        stage5=stage5,
    )
    assert out["findings"][0]["tier"] == "suspected"
    assert "allowlist" in out["findings"][0]["demoted_by"]


def test_stage6_word_confidence_fallback_demotes() -> None:
    settings = load_settings()
    text = "Yesterday I go home."
    tokens = ["yesterday", "i", "go", "home"]
    turn = _turn_row(text, tokens, words_conf=[0.95, 0.95, 0.95, 0.95])
    stage4 = _stage4_payload(turn, [_sent_blob(text)])
    stage4["provider_fallbacks"] = ["word_confidence"]
    stage5 = {
        "edits": [
            {
                "turn_id": 1,
                "idx": 0,
                "sent_idx": 0,
                "start": 12,
                "end": 14,
                "original": "go",
                "replacement": "went",
                "op": "R",
                "votes": 3,
                "corrected": "Yesterday I went home.",
                "type": "VERB:TENSE",
                "category_id": "R:VERB:TENSE",
                "classifier_conf": 0.95,
            }
        ]
    }
    out = run_grammar_stage6(
        grammar=settings.grammar,
        grammar_map=load_grammar_map(),
        stage4=stage4,
        stage5=stage5,
    )
    finding = out["findings"][0]
    assert finding["tier"] == "suspected"
    assert "word_confidence" in finding["demoted_by"]


def test_stage6_typed_turn_confirmed_marker() -> None:
    settings = load_settings()
    text = "Yesterday I go home."
    tokens = ["yesterday", "i", "go", "home"]
    turn = _turn_row(text, tokens, typed=True)
    stage4 = _stage4_payload(turn, [_sent_blob(text)])
    stage5 = {
        "edits": [
            {
                "turn_id": 1,
                "idx": 0,
                "sent_idx": 0,
                "start": 12,
                "end": 14,
                "original": "go",
                "replacement": "went",
                "op": "R",
                "votes": 3,
                "corrected": "Yesterday I went home.",
                "type": "VERB:TENSE",
                "category_id": "R:VERB:TENSE",
                "classifier_conf": 0.95,
            }
        ]
    }
    out = run_grammar_stage6(
        grammar=settings.grammar,
        grammar_map=load_grammar_map(),
        stage4=stage4,
        stage5=stage5,
    )
    assert "typed_input" in out["findings"][0]["confirmed_by"]


def test_llm_options_num_ctx_matches_conversation() -> None:
    settings = load_settings()
    runtime = load_grammar_runtime(grammar_seeds=settings.grammar.seeds)
    assert runtime.llm_extra.get("num_ctx") == 4096
    assert runtime.llm_extra.get("keep_alive") == settings.conversation.keep_alive
    assert runtime.llm_extra.get("keep_alive") != "managed"


def test_acquire_unavailable_skips_gec(session_factory: sessionmaker[Session]) -> None:
    settings = load_settings()
    session_id, _ = _add_turn(session_factory, text="Yesterday I go home.")
    llm = GecScriptedLLM(unavailable=True)
    deps = AnalyzeDeps(
        session_factory=session_factory,
        model_manager=_manager_with_gec_llm(llm),
        data_dir=settings.data_dir,
        **_default_grammar_deps(settings, session_factory=session_factory),
    )

    async def _run() -> None:
        runner = JobRunner(session_factory)
        runner.register("analyze_session", build_analyze_handler(deps))
        await runner.start()
        job_id = _enqueue_analyze(runner, session_id)
        await _wait_until(lambda: runner.get(job_id).status == "done")
        await runner.stop()
        s4 = runner.get(job_id).payload["stages"]["4"]["result"]
        assert s4["gec"] == "skipped"
        assert runner.get(job_id).payload["stages"]["6"]["result"]["findings"] == []

    asyncio.run(_run())


def test_resume_skips_done_stage4(session_factory: sessionmaker[Session]) -> None:
    settings = load_settings()
    session_id, turn_id = _add_turn(session_factory, text="Yesterday I go home.")
    llm = GecScriptedLLM()
    deps = AnalyzeDeps(
        session_factory=session_factory,
        model_manager=_manager_with_gec_llm(llm),
        data_dir=settings.data_dir,
        **_default_grammar_deps(settings, session_factory=session_factory),
    )
    turn_stub = {"turn_id": turn_id, "idx": 0}
    pre = {
        "1": {
            "done": True,
            "result": {
                "turns": [
                    {
                        **turn_stub,
                        "tokens": ["yesterday", "i", "go", "home"],
                        "filler_count": 0,
                    }
                ]
            },
        },
        "2": {
            "done": True,
            "result": {
                "turns": [
                    {
                        **turn_stub,
                        "asr_b": "skipped",
                        "reduced_confidence": True,
                        "skip_reason": "no_audio",
                    }
                ],
                "asr_b_available": True,
            },
        },
        "3": {
            "done": True,
            "result": {
                "turns": [
                    {
                        **turn_stub,
                        "raw_candidates": 0,
                        "kept_candidates": [],
                        "reduced_confidence": True,
                    }
                ]
            },
        },
        "4": {
            "done": True,
            "result": {
                "gec": "ok",
                "sentences": [],
                "totals": {"sentences": 0},
                "prompt_version": "gec.v1",
            },
        },
        "5": {"done": True, "result": {"edits": [], "totals": {}, "skip_reason": None}},
        "6": {"done": True, "result": {"findings": [], "totals": {}}},
        "7": {
            "done": True,
            "result": {"metrics": {"words": 4, "learner_turns": 1}, "version": "flu.v1"},
        },
        "8": {
            "done": True,
            "result": {
                "distinct_words": 4,
                "new_words": [],
                "first_session": True,
                "overused": [],
                "gaps": [],
                "version": "voc.v1",
            },
        },
        "10": {
            "done": True,
            "result": {
                "observation_ids": [],
                "inserted": False,
                "confirmed": 0,
                "suspected": 0,
                "promoted_ids": [],
            },
        },
        "11": {"done": True, "result": {"review": "ok", "summary_source": "template", "focus": 0}},
    }

    async def _run() -> None:
        runner = JobRunner(session_factory)
        runner.register("analyze_session", build_analyze_handler(deps))
        await runner.start()
        job_id = _enqueue_analyze(runner, session_id, stages=pre, progress=0.35)
        await _wait_until(lambda: runner.get(job_id).status == "done")
        await runner.stop()
        assert llm.calls == 0

    asyncio.run(_run())


def test_corrector_timeout_retried_once(session_factory: sessionmaker[Session]) -> None:
    settings = load_settings()
    session_id, _ = _add_turn(session_factory, text="Yesterday I go home.")
    llm = GecScriptedLLM(fail_timeouts=1)
    deps = AnalyzeDeps(
        session_factory=session_factory,
        model_manager=_manager_with_gec_llm(llm),
        data_dir=settings.data_dir,
        **_default_grammar_deps(settings, session_factory=session_factory),
    )

    async def _run() -> None:
        runner = JobRunner(session_factory)
        runner.register("analyze_session", build_analyze_handler(deps))
        await runner.start()
        job_id = _enqueue_analyze(runner, session_id)
        await _wait_until(lambda: runner.get(job_id).status == "done")
        await runner.stop()
        assert llm.calls >= 4

    asyncio.run(_run())


def test_analyze_stage_six_has_findings_shape(session_factory: sessionmaker[Session]) -> None:
    settings = load_settings()
    words = json.dumps(
        [
            {"w": "yesterday", "conf": 0.9},
            {"w": "i", "conf": 0.9},
            {"w": "go", "conf": 0.9},
            {"w": "home", "conf": 0.9},
        ]
    )
    session_id, _ = _add_turn(session_factory, text="Yesterday I go home.", words_json=words)
    llm = GecScriptedLLM()
    deps = AnalyzeDeps(
        session_factory=session_factory,
        model_manager=_manager_with_gec_llm(llm),
        data_dir=settings.data_dir,
        **_default_grammar_deps(settings, session_factory=session_factory),
    )

    async def _run() -> None:
        runner = JobRunner(session_factory)
        runner.register("analyze_session", build_analyze_handler(deps))
        await runner.start()
        job_id = _enqueue_analyze(runner, session_id)
        await _wait_until(lambda: runner.get(job_id).status == "done")
        await runner.stop()
        findings = runner.get(job_id).payload["stages"]["6"]["result"].get("findings", [])
        for f in findings:
            assert "tier" in f and "category_id" in f and "concept_id" in f
            assert "confirmed_by" in f

    asyncio.run(_run())


def test_stage_order_unchanged() -> None:
    assert "4" in ANALYZE_STAGE_ORDER and ANALYZE_STAGE_ORDER.index("6") == 5


def test_gec_prompt_loads() -> None:
    bundle = load_gec_prompts()
    assert bundle.version == "gec.v1"
    assert build_corrector_prompt("Hi.", bundle)


def test_vote_tiers_in_stage6() -> None:
    settings = load_settings()
    text = "Yesterday I go home."
    tokens = ["yesterday", "i", "go", "home"]
    turn = _turn_row(text, tokens, typed=True)
    s4 = _stage4_payload(turn, [_sent_blob(text)])
    edit = derive_edits(text, "Yesterday I went home.")[0]
    for votes, tier, expect_demoted in ((2, "confirmed", False), (1, "suspected", True)):
        stage5 = {
            "edits": [
                {
                    "turn_id": 1,
                    "idx": 0,
                    "sent_idx": 0,
                    "start": edit.start,
                    "end": edit.end,
                    "original": edit.original,
                    "replacement": edit.replacement,
                    "op": edit.op,
                    "votes": votes,
                    "corrected": "Yesterday I went home.",
                    "type": "VERB:TENSE",
                    "category_id": "R:VERB:TENSE",
                    "classifier_conf": 0.9,
                }
            ]
        }
        out = run_grammar_stage6(
            grammar=settings.grammar,
            grammar_map=load_grammar_map(),
            stage4=s4,
            stage5=stage5,
        )
        assert out["findings"][0]["tier"] == tier
        has_votes_demote = "votes" in out["findings"][0]["demoted_by"]
        assert has_votes_demote == expect_demoted


def test_category_fallback_other() -> None:
    cat = category_id_from_op_type("R", "OTHER", set(GEC_CATEGORY_IDS))
    assert cat == "R:OTHER"


def test_m_edit_zero_width_at_store_anchor() -> None:
    text = "Um, I went to store yesterday."
    display_tokens = display_tokens_with_spans(text)
    sent = "I went to store yesterday."
    edit = next(
        e for e in derive_edits(sent, "I went to the store yesterday.") if e.op == "M"
    )
    start, end = edit_to_display_char_span(edit, sent, 0, display_tokens)
    assert start == end == text.index("store")
    assert edit.original == ""


def test_r_edit_second_sentence_with_filler_turn() -> None:
    text_display = "Um, first sentence only. Yesterday I go home."
    tokens = ["first", "sentence", "only", "yesterday", "i", "go", "home"]
    turn = _turn_row(text_display, tokens, typed=True)
    s1 = "first sentence only."
    s2 = "Yesterday I go home."
    edit = derive_edits(s2, "Yesterday I went home.")[0]
    assert edit.op == "R"
    s4 = _stage4_payload(
        turn,
        [_sent_blob(s1), _sent_blob(s2, sent_idx=1, offset=3)],
    )
    stage5 = {
        "edits": [
            {
                "turn_id": 1,
                "idx": 0,
                "sent_idx": 1,
                "start": edit.start,
                "end": edit.end,
                "original": edit.original,
                "replacement": edit.replacement,
                "op": edit.op,
                "votes": 3,
                "corrected": "Yesterday I went home.",
                "type": "VERB:TENSE",
                "category_id": "R:VERB:TENSE",
                "classifier_conf": 0.9,
            }
        ]
    }
    f = _run_stage6(s4, stage5)["findings"][0]
    assert text_display[f["start"] : f["end"]] == edit.original


def test_display_offset_um_filler() -> None:
    text = "Um, yesterday I go to school."
    tokens = ["yesterday", "i", "go", "to", "school"]
    display_tokens = display_tokens_with_spans(text)
    ok, _ = build_norm_token_map(display_tokens, tokens)
    assert ok
    sent = "yesterday I go to school."
    edit = derive_edits(sent, "yesterday I went to school.")[0]
    start, end = edit_to_display_char_span(edit, sent, 0, display_tokens)
    assert text[start:end] == "go"
    turn = _turn_row(text, tokens, typed=True)
    s4 = _stage4_payload(turn, [_sent_blob(sent)])
    stage5 = {
        "edits": [
            {
                "turn_id": 1,
                "idx": 0,
                "sent_idx": 0,
                "start": edit.start,
                "end": edit.end,
                "original": edit.original,
                "replacement": edit.replacement,
                "op": edit.op,
                "votes": 3,
                "corrected": "yesterday I went to school.",
                "type": "VERB:TENSE",
                "category_id": "R:VERB:TENSE",
                "classifier_conf": 0.9,
            }
        ]
    }
    out = _run_stage6(s4, stage5)
    f = out["findings"][0]
    assert text[f["start"] : f["end"]] == "go"


def test_span_conf_second_sentence_only() -> None:
    settings = load_settings()
    text_display = "Hello there friend. Yesterday I go home."
    tokens = ["hello", "there", "friend", "yesterday", "i", "go", "home"]
    words_conf: list[float | None] = [0.95, 0.95, 0.95, 0.95, 0.95, 0.2, 0.95]
    turn = _turn_row(text_display, tokens, words_conf=words_conf)
    s1 = "Hello there friend."
    s2 = "Yesterday I go home."
    edit2 = derive_edits(s2, "Yesterday I went home.")[0]
    span2 = mean_conf_for_edit(edit2, s2, sent_token_offset=3, words_conf=words_conf)
    assert span2 is not None and span2 < settings.grammar.span_conf_min
    s4 = _stage4_payload(turn, [_sent_blob(s1), _sent_blob(s2, sent_idx=1, offset=3)])
    stage5 = {
        "edits": [
            {
                "turn_id": 1,
                "idx": 0,
                "sent_idx": 1,
                "start": edit2.start,
                "end": edit2.end,
                "original": edit2.original,
                "replacement": edit2.replacement,
                "op": edit2.op,
                "votes": 3,
                "corrected": "Yesterday I went home.",
                "type": "VERB:TENSE",
                "category_id": "R:VERB:TENSE",
                "classifier_conf": 0.9,
            }
        ]
    }
    out = _run_stage6(s4, stage5)
    assert "low_asr_conf" in out["findings"][0]["demoted_by"]


def test_divergence_support_true_false_null() -> None:
    text = "Yesterday I go home."
    tokens = ["yesterday", "i", "go", "home"]
    display_tokens = display_tokens_with_spans(text)
    ok, d2n = build_norm_token_map(display_tokens, tokens)
    edit = derive_edits(text, "Yesterday I went home.")[0]
    assert (
        divergence_support_for_edit(
            edit,
            text,
            sent_token_offset=0,
            norm_map_ok=ok,
            display_to_norm=d2n,
            kept_candidates=[{"ref_start": 2, "ref_end": 3}],
        )
        is True
    )
    assert (
        divergence_support_for_edit(
            edit,
            text,
            sent_token_offset=0,
            norm_map_ok=ok,
            display_to_norm=d2n,
            kept_candidates=[{"ref_start": 0, "ref_end": 1}],
        )
        is False
    )
    bad_tokens = ["x", "i", "go", "home"]
    ok2, d2n2 = build_norm_token_map(display_tokens, bad_tokens)
    assert not ok2
    assert (
        divergence_support_for_edit(
            edit,
            text,
            sent_token_offset=0,
            norm_map_ok=False,
            display_to_norm=d2n2,
            kept_candidates=[],
        )
        is None
    )


def test_fillers_stripped_from_corrector_prompt(session_factory: sessionmaker[Session]) -> None:
    settings = load_settings()
    session_id, _ = _add_turn(session_factory, text="Um, yesterday I go home.")
    llm = GecScriptedLLM()
    deps = AnalyzeDeps(
        session_factory=session_factory,
        model_manager=_manager_with_gec_llm(llm),
        data_dir=settings.data_dir,
        **_default_grammar_deps(settings, session_factory=session_factory),
    )

    async def _run() -> None:
        runner = JobRunner(session_factory)
        runner.register("analyze_session", build_analyze_handler(deps))
        await runner.start()
        job_id = _enqueue_analyze(runner, session_id)
        await _wait_until(lambda: runner.get(job_id).status == "done")
        await runner.stop()
        corrector_prompts = [p for p in llm.prompts if "Sentence:" in p and "error TYPE" not in p]
        assert corrector_prompts
        assert "Um," not in corrector_prompts[0]
        assert "yesterday I go home." in corrector_prompts[0]

    asyncio.run(_run())


def test_too_short_and_too_long_counted(session_factory: sessionmaker[Session]) -> None:
    settings = load_settings()
    session_id, _ = _add_turn(session_factory, text="Hi. " + " ".join(["word"] * 65) + ".")
    llm = GecScriptedLLM(unavailable=True)
    deps = AnalyzeDeps(
        session_factory=session_factory,
        model_manager=_manager_with_gec_llm(llm),
        data_dir=settings.data_dir,
        **_default_grammar_deps(settings, session_factory=session_factory),
    )

    async def _run() -> None:
        runner = JobRunner(session_factory)
        runner.register("analyze_session", build_analyze_handler(deps))
        await runner.start()
        job_id = _enqueue_analyze(runner, session_id)
        await _wait_until(lambda: runner.get(job_id).status == "done")
        await runner.stop()
        s4 = runner.get(job_id).payload["stages"]["4"]["result"]
        reasons = s4["totals"]["skipped_by_reason"]
        assert reasons.get("too_short", 0) >= 1
        assert reasons.get("too_long", 0) >= 1

    asyncio.run(_run())


def test_reduced_confidence_span_rules() -> None:
    text = "Yesterday I go home."
    tokens = ["yesterday", "i", "go", "home"]
    edit = derive_edits(text, "Yesterday I went home.")[0]
    base = _stage4_payload(
        _turn_row(text, tokens, words_conf=[0.9, 0.9, None, 0.9], reduced=True),
        [_sent_blob(text)],
    )
    stage5 = {
        "edits": [
            {
                "turn_id": 1,
                "idx": 0,
                "sent_idx": 0,
                "start": edit.start,
                "end": edit.end,
                "original": edit.original,
                "replacement": edit.replacement,
                "op": edit.op,
                "votes": 3,
                "corrected": "Yesterday I went home.",
                "type": "VERB:TENSE",
                "category_id": "R:VERB:TENSE",
                "classifier_conf": 0.9,
            }
        ]
    }
    out = _run_stage6(base, stage5)
    assert "reduced_confidence" in out["findings"][0]["demoted_by"]
    high = _stage4_payload(
        _turn_row(text, tokens, words_conf=[0.9, 0.9, 0.95, 0.9], reduced=True),
        [_sent_blob(text)],
    )
    out2 = _run_stage6(high, stage5)
    assert out2["findings"][0]["tier"] == "confirmed"


class PartialFailLLM(GecScriptedLLM):
    async def chat(self, messages, *, schema=None, stream=False, options: LLMOptions):
        text = messages[0].content if messages else ""
        if "Sentence:" in text and "error TYPE" not in text:
            sent = text.split("Sentence:\n", 1)[-1].split("\n", 1)[0].strip()
            if not sent.startswith("Yesterday I go"):
                raise ProviderUnavailable("provider fail")
        return await super().chat(messages, schema=schema, stream=stream, options=options)


def test_partial_gec_consecutive_failures(session_factory: sessionmaker[Session]) -> None:
    settings = load_settings()
    text = (
        "Yesterday I go home. Two three four here. "
        "Three four five here. Four five six here."
    )
    session_id, _ = _add_turn(session_factory, text=text)
    llm = PartialFailLLM()
    deps = AnalyzeDeps(
        session_factory=session_factory,
        model_manager=_manager_with_gec_llm(llm),
        data_dir=settings.data_dir,
        **_default_grammar_deps(settings, session_factory=session_factory),
    )

    async def _run() -> None:
        runner = JobRunner(session_factory)
        runner.register("analyze_session", build_analyze_handler(deps))
        await runner.start()
        job_id = _enqueue_analyze(runner, session_id)
        await _wait_until(lambda: runner.get(job_id).status == "done")
        await runner.stop()
        s4 = runner.get(job_id).payload["stages"]["4"]["result"]
        assert s4["gec"] == "partial"
        findings = runner.get(job_id).payload["stages"]["6"]["result"]["findings"]
        assert findings

    asyncio.run(_run())


class ClassifierInvalidLLM(GecScriptedLLM):
    def __init__(self) -> None:
        super().__init__()
        self.classifier_calls = 0

    async def chat(self, messages, *, schema=None, stream=False, options: LLMOptions):
        text = messages[0].content if messages else ""
        if "error TYPE" in text:
            self.classifier_calls += 1
            return '{"type": "NOT_A_REAL", "confidence": 0.5}'
        return await super().chat(messages, schema=schema, stream=stream, options=options)


def test_classifier_invalid_twice_drops_edit(session_factory: sessionmaker[Session]) -> None:
    settings = load_settings()
    session_id, _ = _add_turn(session_factory, text="Yesterday I go home.")
    llm = ClassifierInvalidLLM()
    deps = AnalyzeDeps(
        session_factory=session_factory,
        model_manager=_manager_with_gec_llm(llm),
        data_dir=settings.data_dir,
        **_default_grammar_deps(settings, session_factory=session_factory),
    )

    async def _run() -> None:
        runner = JobRunner(session_factory)
        runner.register("analyze_session", build_analyze_handler(deps))
        await runner.start()
        job_id = _enqueue_analyze(runner, session_id)
        await _wait_until(lambda: runner.get(job_id).status == "done")
        await runner.stop()
        s5 = runner.get(job_id).payload["stages"]["5"]["result"]
        assert s5["totals"]["dropped"] >= 1
        assert s5["edits"] == []

    asyncio.run(_run())


class ClassifierTimeoutLLM(GecScriptedLLM):
    def __init__(self, *, timeouts: int = 1) -> None:
        super().__init__()
        self._classifier_timeouts = timeouts

    async def chat(self, messages, *, schema=None, stream=False, options: LLMOptions):
        text = messages[0].content if messages else ""
        if "error TYPE" in text and self._classifier_timeouts:
            self._classifier_timeouts -= 1
            raise ProviderTimeout("classifier slow")
        return await super().chat(messages, schema=schema, stream=stream, options=options)


def test_classifier_timeout_retried_once(session_factory: sessionmaker[Session]) -> None:
    settings = load_settings()
    session_id, _ = _add_turn(session_factory, text="Yesterday I go home.")
    llm = ClassifierTimeoutLLM()
    deps = AnalyzeDeps(
        session_factory=session_factory,
        model_manager=_manager_with_gec_llm(llm),
        data_dir=settings.data_dir,
        **_default_grammar_deps(settings, session_factory=session_factory),
    )

    async def _run() -> None:
        runner = JobRunner(session_factory)
        runner.register("analyze_session", build_analyze_handler(deps))
        await runner.start()
        job_id = _enqueue_analyze(runner, session_id)
        await _wait_until(lambda: runner.get(job_id).status == "done")
        await runner.stop()
        assert llm.calls >= 4
        assert llm._classifier_timeouts == 0

    asyncio.run(_run())
