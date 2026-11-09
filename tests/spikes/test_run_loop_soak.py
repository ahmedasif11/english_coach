import random
from pathlib import Path

from spikes.asr_engines import FakeAsrEngine
from spikes.fixtures import ensure_asr_clips, write_sine_wav
from spikes.loop import (
    HISTORY_TOKEN_BUDGET,
    ConversationState,
    FakeLlmTurnRunner,
    SoakMemoryTracker,
    build_prompt,
    estimate_history_tokens,
    has_first_sentence,
    next_clip_for_turn,
    run_voice_turn,
    split_first_sentence,
    stable_prefix,
    summarize_latencies,
)
from spikes.run_loop_soak import run_latency_suite
from spikes.speech_fixtures import AsrSpeechClip
from spikes.tts_engines import FakeTtsEngine


def test_build_prompt_append_only_history() -> None:
    prefix = stable_prefix()
    state = ConversationState()
    for i in range(6):
        state.append(f"user-{i}", f"assistant-{i}")
    prompt = build_prompt(prefix, state, "latest")
    assert prompt.count("User:") == 7
    assert "user-0" in prompt
    assert "user-5" in prompt
    assert prompt.endswith("Assistant: ")


def test_prepare_turn_truncates_in_blocks() -> None:
    state = ConversationState()
    long_user = "word " * 500
    long_asst = "reply " * 500
    for _ in range(4):
        state.append(long_user, long_asst)
    assert estimate_history_tokens(state.turns) > HISTORY_TOKEN_BUDGET
    reset = state.prepare_turn()
    assert reset is True
    assert estimate_history_tokens(state.turns) <= HISTORY_TOKEN_BUDGET


def test_would_reset_on_next_turn() -> None:
    state = ConversationState()
    long_user = "word " * 500
    long_asst = "reply " * 500
    for _ in range(4):
        state.append(long_user, long_asst)
    assert state.would_reset_on_next_turn() is True
    state.prepare_turn()
    assert state.would_reset_on_next_turn() is False


def test_sentence_split_helpers() -> None:
    assert has_first_sentence("Hello there.")
    first, rest = split_first_sentence("Hi. How are you?")
    assert first == "Hi."
    assert "How are you?" in rest


def test_run_voice_turn_pipelined_vs_sequential(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("spikes.tts_engines.OUT_DIR", tmp_path)
    wav = write_sine_wav(tmp_path / "clip.wav", duration_s=1.0)
    asr = FakeAsrEngine(rtf=0.01, load_s=0.0)
    tts = FakeTtsEngine(rtf=0.01, load_s=0.0)
    llm = FakeLlmTurnRunner(full_extra_s=0.5)
    asr.load()
    tts.load()
    for mode in ("sequential", "pipelined"):
        state = ConversationState()
        lat = run_voice_turn(
            wav_path=wav,
            asr=asr,
            llm=llm,
            tts=tts,
            prefix=stable_prefix(),
            state=state,
            mode=mode,  # type: ignore[arg-type]
        )
        assert lat.mode == mode
        assert lat.total_first_audio_s > 0
        assert lat.tts_ttfa_s >= 0
    asr.close()
    tts.close()


def test_run_voice_turn_fake_stack(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("spikes.tts_engines.OUT_DIR", tmp_path)
    wav = write_sine_wav(tmp_path / "clip.wav", duration_s=1.0)
    asr = FakeAsrEngine(rtf=0.01, load_s=0.0)
    tts = FakeTtsEngine(rtf=0.01, load_s=0.0)
    llm = FakeLlmTurnRunner()
    asr.load()
    tts.load()
    state = ConversationState()
    lat = run_voice_turn(
        wav_path=wav,
        asr=asr,
        llm=llm,
        tts=tts,
        prefix=stable_prefix(),
        state=state,
    )
    asr.close()
    tts.close()
    assert lat.total_first_audio_s > 0
    assert lat.asr_s >= 0
    assert lat.prompt_eval_count == 42
    assert len(state.turns) == 1


def test_summarize_latencies_percentiles() -> None:
    from spikes.loop import TurnLatency

    rows = [
        TurnLatency(
            clip_duration_s=3.0,
            asr_s=0.1,
            llm_ttft_s=0.1,
            llm_first_sentence_s=0.2,
            tts_ttfa_s=0.1,
            total_first_audio_s=0.5,
            total_full_reply_s=0.6,
            prefix_reset=False,
        ),
        TurnLatency(
            clip_duration_s=3.0,
            asr_s=0.2,
            llm_ttft_s=0.2,
            llm_first_sentence_s=0.3,
            tts_ttfa_s=0.2,
            total_first_audio_s=1.0,
            total_full_reply_s=1.1,
            prefix_reset=True,
        ),
    ]
    summary = summarize_latencies(rows)
    summary_warm = summarize_latencies(rows, include_only=[rows[0]])
    assert summary["total_first_audio_s"]["p50"] == 0.5
    assert summary_warm["total_first_audio_s"]["p50"] == 0.5
    assert summary_warm["total_first_audio_s"]["p95"] == 0.5


def test_next_clip_avoids_consecutive_identical_pair() -> None:
    clips = [
        AsrSpeechClip(Path(f"c{i}.wav"), "t", float(i)) for i in range(6)
    ]
    state = ConversationState()
    rng = random.Random(0)
    last: tuple[str, str] | None = None
    pairs: list[tuple[str, str]] = []
    for _ in range(8):
        _, pair = next_clip_for_turn(clips, state, last, rng)
        pairs.append(pair)
        last = pair
        state.append("u", "a")
    for i in range(1, len(pairs)):
        assert pairs[i] != pairs[i - 1]


def test_run_latency_suite_fake(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("spikes.tts_engines.OUT_DIR", tmp_path)
    clips = []
    for dur in (1.0, 2.0):
        p = write_sine_wav(tmp_path / f"c_{dur}.wav", duration_s=dur)
        clips.append(AsrSpeechClip(path=p, reference_text="x", target_duration_s=dur))
    asr = FakeAsrEngine(rtf=0.001, load_s=0.0)
    tts = FakeTtsEngine(rtf=0.001, load_s=0.0)
    asr.load()
    tts.load()
    out = run_latency_suite(
        asr=asr,
        tts=tts,
        models=["fake-llm"],
        turns_per_model=2,
        clips=clips,
        llm_fake=True,
        client=None,
        use_loop_clips=False,
    )
    asr.close()
    tts.close()
    key = "fake-llm|pipelined|prewarm=False"
    assert key in out
    assert len(out[key]["turns"]) == 2
    assert "summary_non_reset_turns" in out[key]


def test_soak_tracker_swap_fields() -> None:
    import time

    tracker = SoakMemoryTracker(interval_s=0.05, runner_pids=[])
    tracker.start()
    time.sleep(0.12)
    tracker.stop()
    summary = tracker.summary()
    assert tracker.peak_self_mb > 0
    assert "swap_in_pages" in summary
    assert "memory_pressure_some_avg10_max" in summary


def test_ensure_asr_clips_sine_only_for_tests(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("spikes.fixtures.OUT_DIR", tmp_path)
    paths = ensure_asr_clips(tmp_path / "clips")
    assert len(paths) == 3
