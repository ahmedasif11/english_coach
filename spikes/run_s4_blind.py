"""S4 blind conversation generation against local Ollama."""

# ruff: noqa: E501

from __future__ import annotations

import argparse
import json
import logging
import random
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from spikes.ollama_client import OllamaClient
from spikes.report import SpikeReport, host_info, write_report
from spikes.s4_common import (
    GENERATION_OPTIONS,
    KEEP_ALIVE,
    LABELS,
    MODELS,
    FakeS4LlmRunner,
    ModelDialogueState,
    S4LlmRunner,
    aggregate_automatic_metrics,
    build_blind_key,
    invert_blind_map,
    reply_metrics,
    stable_prefix,
    system_prompt_sha256,
    turn_seed,
    uses_think_field,
)
from spikes.s4_dialogues import load_dialogues, validate_dialogues

OUT_DIR = Path("spikes/out/s4")
CHECKPOINT_PATH = OUT_DIR / "checkpoint.json"
KEY_PATH = OUT_DIR / "key.json"
RATE_ME_PATH = OUT_DIR / "RATE_ME.md"
RATINGS_CSV_PATH = OUT_DIR / "ratings.csv"

INSTRUCTIONS = """# S4 conversation blind test — rate me

**Do not open `key.json`** until scoring is done.

For each dialogue below, read the learner turns and the three partner replies **A**, **B**, and **C**.

Score each label **1–5** on:

| Criterion | Question |
|-----------|----------|
| Natural | Sounds like a real person speaking |
| Keeps me talking | Good follow-up so I want to continue |
| Right length | Short enough to listen to |
| Right level | I understand it; not too simple |
| Never lectures | No explicit grammar correction |

Then **rank A/B/C** from **1 = best** to **3 = worst** for that dialogue. Optional comment per label.

Fill in the tables below **or** edit `ratings.csv` in this folder (same columns). The scorer accepts the CSV.

"""


def _uptime_text() -> str:
    try:
        return Path("/proc/uptime").read_text(encoding="utf-8").split()[0]
    except OSError:
        return "unknown"


def _free_m_text() -> str:
    try:
        out = subprocess.run(
            ["free", "-m"],
            capture_output=True,
            text=True,
            check=False,
        )
        return out.stdout.strip() if out.returncode == 0 else "unavailable"
    except OSError:
        return "unavailable"


def checkpoint_key(dialogue_id: str, model: str, turn_index: int) -> str:
    return f"{dialogue_id}|{model}|{turn_index}"


def load_checkpoint(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"completed": {}, "replies": []}
    return json.loads(path.read_text(encoding="utf-8"))


def save_checkpoint(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(path)


@dataclass
class OllamaS4Runner:
    client: OllamaClient

    def _generate_once(
        self,
        model: str,
        prompt: str,
        *,
        seed: int,
        think: bool | None,
    ) -> tuple[str, dict[str, Any]]:
        extra = {"top_p": GENERATION_OPTIONS["top_p"]}
        start = time.perf_counter()
        ttft: float | None = None
        parts: list[str] = []
        final: dict[str, Any] = {}

        for delta, chunk in self.client.iter_generate_chunks(
            model,
            prompt,
            num_predict=GENERATION_OPTIONS["num_predict"],
            temperature=GENERATION_OPTIONS["temperature"],
            seed=seed,
            keep_alive=KEEP_ALIVE,
            think=think if think is not None else False,
            extra_options=extra,
        ):
            if delta:
                if ttft is None:
                    ttft = time.perf_counter() - start
                parts.append(delta)
            if chunk.get("done"):
                final = chunk
                break

        total = time.perf_counter() - start
        if ttft is None:
            ttft = total
        text = "".join(parts)
        return text, {
            "eval_count": int(final.get("eval_count") or 0),
            "ttft_s": ttft,
            "total_s": total,
        }

    def generate(
        self,
        model: str,
        prompt: str,
        *,
        seed: int,
    ) -> tuple[str, dict[str, Any]]:
        think: bool | None = False if uses_think_field(model) else None
        return self._generate_once(model, prompt, seed=seed, think=think)


def write_key(path: Path, key: dict[str, dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(key, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def write_ratings_template(path: Path, dialogue_ids: list[str]) -> None:
    import csv

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "dialogue",
                "label",
                "natural",
                "keeps_talking",
                "length",
                "level",
                "no_lecture",
                "rank",
                "comment",
            ],
        )
        writer.writeheader()
        for did in dialogue_ids:
            for label in LABELS:
                writer.writerow(
                    {
                        "dialogue": did,
                        "label": label,
                        "natural": "",
                        "keeps_talking": "",
                        "length": "",
                        "level": "",
                        "no_lecture": "",
                        "rank": "",
                        "comment": "",
                    }
                )


def write_rate_me(
    path: Path,
    dialogues: list[Any],
    replies: dict[str, dict[str, list[dict[str, Any]]]],
) -> None:
    """replies[dialogue_id][label] -> list of turn replies in order."""
    lines = [INSTRUCTIONS]
    for d in dialogues:
        lines.append(f"\n## Dialogue: {d.id} — {d.topic}\n")
        for turn_i, learner in enumerate(d.turns):
            lines.append(f"\n### Turn {turn_i + 1}\n")
            lines.append(f"**Learner:** {learner}\n")
            for label in LABELS:
                block = replies.get(d.id, {}).get(label, [])
                text = block[turn_i]["text"] if turn_i < len(block) else "(missing)"
                lines.append(f"**{label}:** {text}\n")
        lines.append(
            "\n| Label | Natural | Keeps talking | Length | Level | No lecture | Rank (1=best) | Comment |\n"
        )
        lines.append("| --- | --- | --- | --- | --- | --- | --- | --- |\n")
        for label in LABELS:
            lines.append(f"| {label} | | | | | | | |\n")
    path.write_text("".join(lines), encoding="utf-8")


@dataclass
class RunState:
    legs: list[dict[str, Any]] = field(default_factory=list)
    replies: list[dict[str, Any]] = field(default_factory=list)


def run_generation(
    *,
    runner: S4LlmRunner,
    dialogues: list[Any],
    client: OllamaClient | None,
    smoke: bool,
    checkpoint: dict[str, Any],
    log: logging.Logger,
) -> RunState:
    prefix = stable_prefix()
    prompt_hash = system_prompt_sha256()
    state = RunState()
    completed: dict[str, bool] = dict(checkpoint.get("completed") or {})
    state.replies = list(checkpoint.get("replies") or [])

    subset = dialogues[:1] if smoke else dialogues

    for dialogue in subset:
        blind_map = dialogue_blind_map_from_key_or_build(dialogue.id)
        model_to_label = invert_blind_map(blind_map)
        model_states: dict[str, ModelDialogueState] = {
            m: ModelDialogueState() for m in MODELS
        }

        for model in MODELS:
            if client is not None:
                resident_before = client.loaded_models()
                resident_after = client.unload_all_except(model)
                leg_ps = {
                    "before_unload": resident_before,
                    "after_unload": resident_after,
                    "during_leg_end": None,
                }
            else:
                leg_ps = {"before_unload": [], "after_unload": [], "during_leg_end": []}

            leg_replies: list[dict[str, Any]] = []

            for turn_i, user_text in enumerate(dialogue.turns):
                ck = checkpoint_key(dialogue.id, model, turn_i)
                if completed.get(ck):
                    cached = next(
                        (
                            r
                            for r in state.replies
                            if r.get("dialogue_id") == dialogue.id
                            and r.get("model") == model
                            and r.get("turn_index") == turn_i
                        ),
                        None,
                    )
                    if cached:
                        model_states[model].record(user_text, cached["text"])
                        leg_replies.append(cached)
                    continue

                prompt = model_states[model].prompt_for_turn(prefix, user_text)
                seed = turn_seed(dialogue.id, turn_i)
                raw, stats = runner.generate(model, prompt, seed=seed)
                metrics = reply_metrics(raw)
                row = {
                    "dialogue_id": dialogue.id,
                    "turn_index": turn_i,
                    "model": model,
                    "blind_label": model_to_label[model],
                    "learner_turn": user_text,
                    "text": metrics["text"],
                    "word_count": metrics["word_count"],
                    "sentence_count": metrics["sentence_count"],
                    "ends_with_question": metrics["ends_with_question"],
                    "contains_explicit_correction": metrics["contains_explicit_correction"],
                    "contains_markdown_or_emoji": metrics["contains_markdown_or_emoji"],
                    "think_leak_count": metrics["think_leak_count"],
                    "eval_count": stats.get("eval_count"),
                    "ttft_s": stats.get("ttft_s"),
                    "total_s": stats.get("total_s"),
                    "latency_label": "informational",
                    "prompt_sha256": prompt_hash,
                    "seed": seed,
                }
                model_states[model].record(user_text, row["text"])
                state.replies.append(row)
                leg_replies.append(row)
                completed[ck] = True
                checkpoint["completed"] = completed
                checkpoint["replies"] = state.replies
                save_checkpoint(CHECKPOINT_PATH, checkpoint)
                log.info("done %s %s turn %s", dialogue.id, model, turn_i)

            if client is not None:
                leg_ps["during_leg_end"] = client.loaded_models()

            state.legs.append(
                {
                    "dialogue_id": dialogue.id,
                    "model": model,
                    "loaded_models_ps": leg_ps,
                    "system_prompt_sha256": prompt_hash,
                    "reply_count": len(leg_replies),
                }
            )

    return state


_KEY_CACHE: dict[str, dict[str, str]] | None = None


def dialogue_blind_map_from_key_or_build(dialogue_id: str) -> dict[str, str]:
    global _KEY_CACHE
    if _KEY_CACHE is None:
        if KEY_PATH.is_file():
            _KEY_CACHE = json.loads(KEY_PATH.read_text(encoding="utf-8"))
        else:
            dialogues = load_dialogues()
            _KEY_CACHE = build_blind_key([d.id for d in dialogues])
    return _KEY_CACHE[dialogue_id]


def build_report_payload(
    state: RunState,
    *,
    smoke: bool,
    spot_check: list[dict[str, Any]],
) -> dict[str, Any]:
    blind_replies = [
        {k: v for k, v in r.items() if k != "model"}
        for r in state.replies
    ]
    auto = aggregate_automatic_metrics(state.replies)
    return {
        "smoke": smoke,
        "system_prompt_sha256": system_prompt_sha256(),
        "uptime_s": _uptime_text(),
        "free_m_snapshot": _free_m_text(),
        "validity_legs": state.legs,
        "replies": blind_replies,
        "automatic_metrics_by_model": auto,
        "spot_check_notes": spot_check,
    }


def spot_check_replies(replies: list[dict[str, Any]], n: int = 6) -> list[dict[str, Any]]:
    rng = random.Random(4008)
    sample = replies[:]
    rng.shuffle(sample)
    notes: list[dict[str, Any]] = []
    for row in sample[:n]:
        issues: list[str] = []
        if row.get("think_leak_count"):
            issues.append("think_leak")
        if row.get("contains_explicit_correction"):
            issues.append("explicit_correction")
        if row.get("contains_markdown_or_emoji"):
            issues.append("markdown_or_emoji")
        if (row.get("word_count") or 0) > 80:
            issues.append("long_reply")
        notes.append(
            {
                "dialogue_id": row.get("dialogue_id"),
                "turn_index": row.get("turn_index"),
                "blind_label": row.get("blind_label"),
                "issues": issues,
                "word_count": row.get("word_count"),
            }
        )
    return notes


def assemble_rate_replies(replies: list[dict[str, Any]]) -> dict[str, dict[str, list[dict[str, Any]]]]:
    out: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for row in replies:
        did = row["dialogue_id"]
        label = row.get("blind_label") or "?"
        out.setdefault(did, {}).setdefault(label, [])
        out[did][label].append(row)
    for did in out:
        for label in out[did]:
            out[did][label].sort(key=lambda r: r.get("turn_index", 0))
    return out


def run(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="S4 blind conversation generation")
    parser.add_argument("--smoke", action="store_true", help="First dialogue only")
    parser.add_argument("--fake", action="store_true", help="Use fake LLM (tests)")
    parser.add_argument("--resume", action="store_true", help="Resume from checkpoint")
    parser.add_argument("--log-file", type=Path, default=OUT_DIR / "run_s4.log")
    parser.add_argument(
        "--report-dir",
        type=Path,
        default=None,
        help="Spike JSON report directory (default: spikes/reports)",
    )
    args = parser.parse_args(argv)

    errors = validate_dialogues()
    if errors:
        for e in errors:
            print(f"dialogue error: {e}", file=sys.stderr)
        return 1

    dialogues = load_dialogues()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    args.log_file.parent.mkdir(parents=True, exist_ok=True)

    logging.basicConfig(
        filename=args.log_file,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    log = logging.getLogger("run_s4")

    key = build_blind_key([d.id for d in dialogues])
    write_key(KEY_PATH, key)
    write_ratings_template(RATINGS_CSV_PATH, [d.id for d in dialogues])

    checkpoint = load_checkpoint(CHECKPOINT_PATH) if args.resume or CHECKPOINT_PATH.is_file() else {
        "completed": {},
        "replies": [],
    }

    client: OllamaClient | None = None
    runner: S4LlmRunner
    if args.fake:
        runner = FakeS4LlmRunner()
    else:
        try:
            client = OllamaClient()
            client.version()
        except Exception as exc:
            print(f"error: Ollama not reachable ({exc})", file=sys.stderr)
            return 1
        for model in MODELS:
            if model not in client.list_models():
                print(f"error: missing model {model!r}", file=sys.stderr)
                return 1
        runner = OllamaS4Runner(client=client)

    try:
        state = run_generation(
            runner=runner,
            dialogues=dialogues,
            client=client,
            smoke=args.smoke,
            checkpoint=checkpoint,
            log=log,
        )

        rate_data = assemble_rate_replies(state.replies)
        write_rate_me(RATE_ME_PATH, dialogues if not args.smoke else dialogues[:1], rate_data)

        spot = spot_check_replies(state.replies)
        payload = build_report_payload(state, smoke=args.smoke, spot_check=spot)

        report = SpikeReport(
            spike_id="S4-blind-gen",
            created_at=datetime.now(UTC).isoformat(),
            host=host_info(),
            results=[payload],
            notes=f"smoke={args.smoke}; latency metrics informational only",
        )
        path = write_report(report, dir=args.report_dir)
        print(path)

        if client is not None:
            for name in list(client.loaded_models()):
                client.unload(name)
            deadline = time.monotonic() + 20.0
            while time.monotonic() < deadline:
                if not client.loaded_models():
                    break
                time.sleep(0.25)

        return 0
    finally:
        if client is not None:
            client.close()


if __name__ == "__main__":
    raise SystemExit(run())
