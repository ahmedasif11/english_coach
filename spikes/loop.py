"""End-to-end voice loop helpers for T-009 latency and soak probes."""

from __future__ import annotations

import json
import random
import re
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, Protocol

import psutil
from pydantic import BaseModel

from spikes.asr_engines import AsrEngine, TranscribeResult
from spikes.memory import (
    find_ollama_runner_pids,
    memory_pressure_max_avg10,
    system_memory_snapshot,
    vmstat_swap_pages,
)
from spikes.ollama_client import OllamaClient
from spikes.speech_fixtures import AsrSpeechClip
from spikes.timing import percentile_nearest_rank
from spikes.tts_engines import SynthResult, TtsEngine

DEFAULT_LLM_MODEL_PRIMARY = "qwen3:4b-instruct"
DEFAULT_LLM_MODEL_SECONDARY = "qwen3:1.7b"
KEEP_ALIVE = "45m"
NUM_PREDICT_CAP = 80
HISTORY_TOKEN_BUDGET = 900
TRUNCATE_BLOCK_TURNS = 6

SYSTEM_PROMPT = (
    "You are a friendly English conversation coach helping a B1 learner practise spoken English. "
    "Answer in one or two short sentences suitable for text-to-speech. "
    "Be warm, concrete, and easy to understand."
)

MEMORY_SNIPPET = (
    "Learner memory: practising small talk and short replies; moved recently; "
    "wants confidence in casual conversations."
)

_SENTENCE_BOUNDARY = re.compile(r"[.!?](?:\s|$)")


class TurnLatency(BaseModel):
    clip_duration_s: float
    asr_s: float
    llm_ttft_s: float
    llm_first_sentence_s: float
    tts_ttfa_s: float
    total_first_audio_s: float
    total_full_reply_s: float
    total_audio_ready_s: float = 0.0
    mode: str = "pipelined"
    first_sentence: str = ""
    prefix_reset: bool = False
    prompt_eval_count: int | None = None
    prompt_eval_duration_ns: int | None = None
    clip_id: str = ""
    measurement_label: str = "measured"


@dataclass
class HistoryTurn:
    user: str
    assistant: str


def estimate_history_tokens(turns: list[HistoryTurn]) -> int:
    text = "".join(f"{t.user}{t.assistant}" for t in turns)
    return max(0, len(text) // 4)


@dataclass
class ConversationState:
    turns: list[HistoryTurn] = field(default_factory=list)

    def history_token_count(self) -> int:
        return estimate_history_tokens(self.turns)

    def prepare_turn(self) -> bool:
        """Truncate oldest turns in blocks when over token budget; True => prefix reset."""
        reset = False
        while self.turns and self.history_token_count() > HISTORY_TOKEN_BUDGET:
            drop = min(TRUNCATE_BLOCK_TURNS, len(self.turns))
            self.turns = self.turns[drop:]
            reset = True
        return reset

    def append(self, user: str, assistant: str) -> None:
        self.turns.append(HistoryTurn(user=user, assistant=assistant))

    def would_reset_on_next_turn(self) -> bool:
        """Dry-run prepare_turn for the upcoming turn (user text not yet in history)."""
        probe = ConversationState(turns=list(self.turns))
        return probe.prepare_turn()

    def history_signature(self) -> str:
        return "|".join(f"{t.user}:{t.assistant}" for t in self.turns)


def stable_prefix() -> str:
    return f"{SYSTEM_PROMPT}\n\nMemory:\n{MEMORY_SNIPPET}\n\n"


def build_prompt(prefix: str, state: ConversationState, user_text: str) -> str:
    lines = [prefix.rstrip()]
    for turn in state.turns:
        lines.append(f"User: {turn.user}")
        lines.append(f"Assistant: {turn.assistant}")
    lines.append(f"User: {user_text}")
    lines.append("Assistant:")
    return "\n".join(lines) + " "


def has_first_sentence(text: str) -> bool:
    return _SENTENCE_BOUNDARY.search(text.strip()) is not None


def split_first_sentence(text: str) -> tuple[str, str]:
    stripped = text.strip()
    match = _SENTENCE_BOUNDARY.search(stripped)
    if not match:
        return stripped, ""
    end = match.end()
    first = stripped[:end].strip()
    rest = stripped[end:].strip()
    return first, rest


class LlmTurnRunner(Protocol):
    def prewarm(self, prefix: str) -> None: ...

    def prewarm_prompt(self, prompt: str) -> float:
        """num_predict=1 on a full prompt; returns wall seconds (off critical path)."""

    def iter_turn(
        self, prompt: str
    ) -> Iterator[tuple[str, dict[str, Any]]]: ...

    def complete_turn(
        self, prompt: str, *, llm_start_offset_s: float
    ) -> tuple[float, float, float, str, str, int | None, int | None]: ...


@dataclass
class FakeLlmTurnRunner:
    """Simulated streaming LLM with deterministic reply."""

    reply: str = "That sounds like a good start. Keep practising short greetings."
    ttft_s: float = 0.02
    first_sentence_extra_s: float = 0.05
    full_extra_s: float = 0.12

    def prewarm(self, prefix: str) -> None:
        time.sleep(0.001)

    def prewarm_prompt(self, prompt: str) -> float:
        del prompt
        time.sleep(0.002)
        return 0.002

    def iter_turn(self, prompt: str) -> Iterator[tuple[str, dict[str, Any]]]:
        del prompt
        time.sleep(self.ttft_s)
        first, rest = split_first_sentence(self.reply)
        if not first:
            first = self.reply
            rest = ""
        yield first[: max(1, len(first) // 2)], {}
        time.sleep(self.first_sentence_extra_s)
        if len(first) > 1:
            yield first[len(first) // 2 :], {}
        time.sleep(max(0.0, self.full_extra_s - self.first_sentence_extra_s))
        if rest:
            yield " " + rest, {}
        yield "", {
            "done": True,
            "prompt_eval_count": 42,
            "prompt_eval_duration": 1_000_000,
        }

    def complete_turn(
        self, prompt: str, *, llm_start_offset_s: float
    ) -> tuple[float, float, float, str, str, int | None, int | None]:
        del prompt, llm_start_offset_s
        time.sleep(self.ttft_s)
        first, rest = split_first_sentence(self.reply)
        if not first:
            first = self.reply
            rest = ""
        time.sleep(self.first_sentence_extra_s)
        first_done = self.ttft_s + self.first_sentence_extra_s
        time.sleep(max(0.0, self.full_extra_s - self.first_sentence_extra_s))
        full_done = self.ttft_s + self.full_extra_s
        full_text = f"{first} {rest}".strip()
        return self.ttft_s, first_done, full_done, first, full_text, 42, 1_000_000


@dataclass
class OllamaLlmTurnRunner:
    client: OllamaClient
    model: str
    num_predict: int = NUM_PREDICT_CAP

    def prewarm(self, prefix: str) -> None:
        self.client.generate_stream(
            self.model,
            prefix + "Assistant:",
            num_predict=1,
            think=False,
            keep_alive=KEEP_ALIVE,
        )

    def prewarm_prompt(self, prompt: str) -> float:
        t0 = time.perf_counter()
        for _delta, chunk in self.client.iter_generate_chunks(
            self.model,
            prompt,
            num_predict=1,
            think=False,
            keep_alive=KEEP_ALIVE,
        ):
            if chunk.get("done"):
                break
        return time.perf_counter() - t0

    def iter_turn(self, prompt: str) -> Iterator[tuple[str, dict[str, Any]]]:
        yield from self.client.iter_generate_chunks(
            self.model,
            prompt,
            num_predict=self.num_predict,
            think=False,
            keep_alive=KEEP_ALIVE,
        )

    def complete_turn(
        self, prompt: str, *, llm_start_offset_s: float
    ) -> tuple[float, float, float, str, str, int | None, int | None]:
        del llm_start_offset_s
        llm_start = time.perf_counter()
        ttft: float | None = None
        first_sentence_s: float | None = None
        accumulated = ""
        first_sentence = ""
        final: dict[str, Any] = {}

        for delta, chunk in self.client.iter_generate_chunks(
            self.model,
            prompt,
            num_predict=self.num_predict,
            think=False,
            keep_alive=KEEP_ALIVE,
        ):
            if delta:
                if ttft is None:
                    ttft = time.perf_counter() - llm_start
                accumulated += delta
                if first_sentence_s is None and has_first_sentence(accumulated):
                    first_sentence_s = time.perf_counter() - llm_start
                    first_sentence, _ = split_first_sentence(accumulated)
            if chunk.get("done"):
                final = chunk
                break

        full_reply_s = time.perf_counter() - llm_start
        if ttft is None:
            ttft = full_reply_s
        if first_sentence_s is None:
            first_sentence_s = full_reply_s
            first_sentence, _ = split_first_sentence(accumulated)
            if not first_sentence:
                first_sentence = accumulated.strip()
        full_text = accumulated.strip()
        if not first_sentence and full_text:
            first_sentence, _ = split_first_sentence(full_text)

        prompt_eval_count = int(final.get("prompt_eval_count") or 0) or None
        prompt_eval_duration_ns = int(final.get("prompt_eval_duration") or 0) or None
        return (
            ttft,
            first_sentence_s,
            full_reply_s,
            first_sentence,
            full_text,
            prompt_eval_count,
            prompt_eval_duration_ns,
        )


def run_voice_turn(
    *,
    wav_path: Path,
    asr: AsrEngine,
    llm: LlmTurnRunner,
    tts: TtsEngine,
    prefix: str,
    state: ConversationState,
    tts_out: Path | None = None,
    clip_id: str = "",
    mode: Literal["sequential", "pipelined"] = "pipelined",
) -> TurnLatency:
    """One turn: WAV in -> first TTS audio ready (user-speech-end = turn start)."""
    clip_duration = _wav_duration_s(wav_path)
    turn_start = time.perf_counter()

    asr_start = time.perf_counter()
    asr_result: TranscribeResult = asr.transcribe(wav_path)
    asr_s = time.perf_counter() - asr_start

    prefix_reset = state.prepare_turn()
    prompt = build_prompt(prefix, state, asr_result.text)

    tts_ttfa_s = 0.0
    total_audio_ready_s = 0.0
    first_audio_ready_at: float | None = None

    if mode == "sequential":
        (
            llm_ttft_s,
            llm_first_sentence_s,
            llm_full_s,
            first_sentence,
            full_text,
            prompt_eval_count,
            prompt_eval_duration_ns,
        ) = llm.complete_turn(prompt, llm_start_offset_s=asr_s)
        synth: SynthResult = tts.synth(first_sentence or "Okay.", out_path=tts_out)
        tts_ttfa_s = (
            synth.time_to_first_audio_s
            if synth.time_to_first_audio_s is not None
            else synth.process_s
        )
        first_audio_ready_at = time.perf_counter()
        total_audio_ready_s = first_audio_ready_at - turn_start
        _, rest = split_first_sentence(full_text)
        if rest.strip():
            tail = tts.synth(rest.strip(), out_path=None)
            total_audio_ready_s = time.perf_counter() - turn_start
            del tail
    else:
        llm_start = time.perf_counter()
        ttft = None
        first_sentence_s = None
        accumulated = ""
        first_sentence = ""
        final: dict[str, Any] = {}
        tts_holder: dict[str, Any] = {"ttfa_s": 0.0, "error": None}
        tts_thread: threading.Thread | None = None

        def _tts_worker(text: str) -> None:
            try:
                sr = tts.synth(text, out_path=tts_out)
                tts_holder["ttfa_s"] = (
                    sr.time_to_first_audio_s
                    if sr.time_to_first_audio_s is not None
                    else sr.process_s
                )
                tts_holder["ready_at"] = time.perf_counter()
            except Exception as exc:  # pragma: no cover - live only
                tts_holder["error"] = exc

        for delta, chunk in llm.iter_turn(prompt):
            if delta:
                if ttft is None:
                    ttft = time.perf_counter() - llm_start
                accumulated += delta
                if first_sentence_s is None and has_first_sentence(accumulated):
                    first_sentence_s = time.perf_counter() - llm_start
                    first_sentence, _ = split_first_sentence(accumulated)
                    if first_sentence and tts_thread is None:
                        tts_thread = threading.Thread(
                            target=_tts_worker,
                            args=(first_sentence,),
                            daemon=True,
                        )
                        tts_thread.start()
            if chunk.get("done"):
                final = chunk
                break

        llm_full_s = time.perf_counter() - llm_start
        if ttft is None:
            ttft = llm_full_s
        if first_sentence_s is None:
            first_sentence_s = llm_full_s
            first_sentence, _ = split_first_sentence(accumulated)
            if not first_sentence:
                first_sentence = accumulated.strip()
        full_text = accumulated.strip()
        if not first_sentence and full_text:
            first_sentence, _ = split_first_sentence(full_text)
        if tts_thread is None and (first_sentence or full_text):
            _tts_worker(first_sentence or full_text[:80] or "Okay.")
        elif tts_thread is not None:
            tts_thread.join()
        if tts_holder.get("error") is not None:
            raise tts_holder["error"]
        tts_ttfa_s = float(tts_holder["ttfa_s"])
        first_audio_ready_at = tts_holder.get("ready_at", time.perf_counter())
        llm_ttft_s = ttft
        llm_first_sentence_s = first_sentence_s
        prompt_eval_count = int(final.get("prompt_eval_count") or 0) or None
        prompt_eval_duration_ns = int(final.get("prompt_eval_duration") or 0) or None
        total_audio_ready_s = first_audio_ready_at - turn_start
        _, rest = split_first_sentence(full_text)
        if rest.strip():
            tts.synth(rest.strip(), out_path=None)
            total_audio_ready_s = time.perf_counter() - turn_start

    total_first_audio_s = (
        (first_audio_ready_at - turn_start)
        if first_audio_ready_at is not None
        else time.perf_counter() - turn_start
    )
    total_full_reply_s = asr_s + llm_full_s

    state.append(asr_result.text, full_text)

    return TurnLatency(
        clip_duration_s=clip_duration,
        asr_s=asr_s,
        llm_ttft_s=llm_ttft_s,
        llm_first_sentence_s=llm_first_sentence_s,
        tts_ttfa_s=tts_ttfa_s,
        total_first_audio_s=total_first_audio_s,
        total_full_reply_s=total_full_reply_s,
        total_audio_ready_s=total_audio_ready_s,
        mode=mode,
        first_sentence=first_sentence or full_text[:120],
        prefix_reset=prefix_reset,
        prompt_eval_count=prompt_eval_count,
        prompt_eval_duration_ns=prompt_eval_duration_ns,
        clip_id=clip_id or wav_path.name,
    )


@dataclass
class PrewarmStats:
    count: int = 0
    total_s: float = 0.0

    def record(self, seconds: float) -> None:
        self.count += 1
        self.total_s += seconds


def prewarm_next_turn_if_reset(
    *,
    llm: LlmTurnRunner,
    prefix: str,
    state: ConversationState,
    next_user_text: str,
    stats: PrewarmStats,
) -> None:
    """Off critical path: prefill KV when the next turn will truncate history."""
    if not state.would_reset_on_next_turn():
        return
    probe = ConversationState(turns=list(state.turns))
    probe.prepare_turn()
    prompt = build_prompt(prefix, probe, next_user_text)
    stats.record(llm.prewarm_prompt(prompt))


def _wav_duration_s(path: Path) -> float:
    from spikes.asr_engines import wav_duration_s

    return wav_duration_s(path)


def summarize_latencies(
    rows: list[TurnLatency],
    *,
    include_only: list[TurnLatency] | None = None,
) -> dict[str, dict[str, float]]:
    subset = include_only if include_only is not None else rows
    keys = (
        "asr_s",
        "llm_ttft_s",
        "llm_first_sentence_s",
        "tts_ttfa_s",
        "total_first_audio_s",
        "total_full_reply_s",
        "total_audio_ready_s",
    )
    out: dict[str, dict[str, float]] = {}
    for key in keys:
        values = [getattr(r, key) for r in subset]
        out[key] = {
            "p50": percentile_nearest_rank(values, 50) if values else 0.0,
            "p95": percentile_nearest_rank(values, 95) if values else 0.0,
        }
    return out


def next_clip_for_turn(
    pool: list[AsrSpeechClip],
    state: ConversationState,
    last_pair: tuple[str, str] | None,
    rng: random.Random,
) -> tuple[AsrSpeechClip, tuple[str, str]]:
    """Avoid consecutive identical (clip, history) pairs."""
    hist = state.history_signature()
    candidates = pool[:]
    rng.shuffle(candidates)
    for clip in candidates:
        pair = (clip.path.name, hist)
        if pair != last_pair:
            return clip, pair
    clip = rng.choice(pool)
    return clip, (clip.path.name, hist)


def measured(value: float | int | str | dict[str, Any] | None) -> dict[str, Any]:
    return {"value": value, "measurement_label": "measured"}


@dataclass
class SoakMemoryTracker:
    interval_s: float = 5.0
    runner_pids: list[int] = field(default_factory=list)

    _stop: threading.Event = field(default_factory=threading.Event, init=False)
    _thread: threading.Thread | None = field(default=None, init=False)
    peak_self_mb: float = field(default=0.0, init=False)
    peak_runner_mb: float = field(default=0.0, init=False)
    peak_total_mb: float = field(default=0.0, init=False)
    mean_self_mb: float = field(default=0.0, init=False)
    mean_runner_mb: float = field(default=0.0, init=False)
    swap_start_mb: float = field(default=0.0, init=False)
    swap_end_mb: float = field(default=0.0, init=False)
    mem_available_start_mb: float = field(default=0.0, init=False)
    _pswpin_start: int = field(default=0, init=False)
    _pswpout_start: int = field(default=0, init=False)
    _pswpin_end: int = field(default=0, init=False)
    _pswpout_end: int = field(default=0, init=False)
    _pressure_some_max: float = field(default=0.0, init=False)
    _pressure_full_max: float = field(default=0.0, init=False)
    _self_samples: list[float] = field(default_factory=list, init=False)
    _runner_samples: list[float] = field(default_factory=list, init=False)

    def _runner_rss_mb(self) -> float:
        total = 0.0
        for pid in self.runner_pids:
            try:
                total += psutil.Process(pid).memory_info().rss
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        if total <= 0 and self.runner_pids:
            self.runner_pids = find_ollama_runner_pids()
            for pid in self.runner_pids:
                try:
                    total += psutil.Process(pid).memory_info().rss
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
        return total / (1024 * 1024)

    def _self_rss_mb(self) -> float:
        return psutil.Process().memory_info().rss / (1024 * 1024)

    def _sample_loop(self) -> None:
        snap = system_memory_snapshot()
        self.swap_start_mb = snap.swap_used_mb if self.swap_start_mb == 0 else self.swap_start_mb
        if self.mem_available_start_mb == 0:
            self.mem_available_start_mb = snap.available_mb
        pin, pout = vmstat_swap_pages()
        if self._pswpin_start == 0:
            self._pswpin_start = pin
            self._pswpout_start = pout
        while not self._stop.is_set():
            self_m = self._self_rss_mb()
            runner_m = self._runner_rss_mb()
            total_m = self_m + runner_m
            self._self_samples.append(self_m)
            self._runner_samples.append(runner_m)
            if self_m > self.peak_self_mb:
                self.peak_self_mb = self_m
            if runner_m > self.peak_runner_mb:
                self.peak_runner_mb = runner_m
            if total_m > self.peak_total_mb:
                self.peak_total_mb = total_m
            snap = system_memory_snapshot()
            self.swap_end_mb = snap.swap_used_mb
            pin, pout = vmstat_swap_pages()
            self._pswpin_end = pin
            self._pswpout_end = pout
            pressure = memory_pressure_max_avg10()
            self._pressure_some_max = max(
                self._pressure_some_max, pressure.get("some_avg10_max", 0.0)
            )
            self._pressure_full_max = max(
                self._pressure_full_max, pressure.get("full_avg10_max", 0.0)
            )
            if self._stop.wait(self.interval_s):
                break

    def start(self) -> None:
        if not self.runner_pids:
            self.runner_pids = find_ollama_runner_pids()
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._sample_loop,
            name="SoakMemTracker",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=self.interval_s * 3)
        if self._self_samples:
            self.mean_self_mb = sum(self._self_samples) / len(self._self_samples)
        if self._runner_samples:
            self.mean_runner_mb = sum(self._runner_samples) / len(self._runner_samples)

    def summary(self) -> dict[str, Any]:
        return {
            "peak_self_rss_mb": measured(self.peak_self_mb),
            "peak_runner_rss_mb": measured(self.peak_runner_mb),
            "peak_total_rss_mb": measured(self.peak_total_mb),
            "mean_self_rss_mb": measured(self.mean_self_mb),
            "mean_runner_rss_mb": measured(self.mean_runner_mb),
            "swap_used_mb_start": measured(self.swap_start_mb),
            "swap_used_mb_end": measured(self.swap_end_mb),
            "swap_delta_mb": measured(self.swap_end_mb - self.swap_start_mb),
            "mem_available_start_mb": measured(self.mem_available_start_mb),
            "swap_in_pages": measured(max(0, self._pswpin_end - self._pswpin_start)),
            "swap_out_pages": measured(max(0, self._pswpout_end - self._pswpout_start)),
            "memory_pressure_some_avg10_max": measured(self._pressure_some_max),
            "memory_pressure_full_avg10_max": measured(self._pressure_full_max),
        }


def load_s1_tts_summaries(reports_dir: Path) -> list[dict[str, Any]]:
    """Aggregate latest S1-tts report per engine name for S6 table."""
    summaries: dict[str, dict[str, Any]] = {}
    for path in sorted(reports_dir.glob("S1-tts-*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        for row in data.get("results") or []:
            engine = str(row.get("engine", "unknown"))
            bucket = {
                "engine": engine,
                "rtf": [],
                "ttfa": [],
                "peak_rss_mb": [],
                "source_report": str(path),
            }
            rtfs = summaries.setdefault(engine, bucket)
            rtf = row.get("rtf") or {}
            ttfa = row.get("time_to_first_audio_s") or {}
            peak = row.get("peak_rss_mb") or {}
            if rtf.get("value") is not None:
                rtfs["rtf"].append(float(rtf["value"]))
            ttfa_val = ttfa.get("value")
            if ttfa_val is None:
                proc = row.get("process_s") or {}
                ttfa_val = proc.get("value")
            if ttfa_val is not None:
                rtfs["ttfa"].append(float(ttfa_val))
            if peak.get("value") is not None:
                rtfs["peak_rss_mb"].append(float(peak["value"]))

    table: list[dict[str, Any]] = []
    for engine, bucket in summaries.items():
        rtfs = bucket["rtf"]
        ttfas = bucket["ttfa"]
        peaks = bucket["peak_rss_mb"]
        table.append(
            {
                "engine": engine,
                "source_report": bucket["source_report"],
                "rtf_p50": measured(percentile_nearest_rank(rtfs, 50) if rtfs else None),
                "ttfa_p50_s": measured(percentile_nearest_rank(ttfas, 50) if ttfas else None),
                "peak_rss_p50_mb": measured(percentile_nearest_rank(peaks, 50) if peaks else None),
            }
        )
    return sorted(table, key=lambda r: r["engine"])
