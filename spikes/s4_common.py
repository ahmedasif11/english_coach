"""Shared helpers for S4 blind conversation spike."""

# ruff: noqa: E501

from __future__ import annotations

import hashlib
import random
import re
from dataclasses import dataclass, field
from typing import Any, Protocol

from spikes.loop import ConversationState, build_prompt
from spikes.timing import percentile_nearest_rank

MODELS: tuple[str, ...] = ("qwen3:4b-instruct", "gemma3:4b", "qwen3:1.7b")
LABELS: tuple[str, ...] = ("A", "B", "C")
BLIND_MASTER_SEED = 4_008

SYSTEM_PROMPT = (
    "You are a friendly English conversation partner for an intermediate learner. "
    "Reply in one to three short spoken sentences. Usually end with one natural follow-up question. "
    "Use simple everyday vocabulary with an occasional useful phrase. "
    "Never correct mistakes explicitly or mention grammar; a natural implicit recast is fine. "
    "No lists, no emojis, no markdown."
)

GENERATION_OPTIONS = {
    "temperature": 0.7,
    "top_p": 0.9,
    "num_predict": 90,
}

KEEP_ALIVE = "45m"

_THINK_BLOCK = re.compile(
    r"<think(?:ing)?>\s*.*?\s*</think(?:ing)?>",
    re.DOTALL | re.IGNORECASE,
)
_THINK_OPEN = re.compile(r"<think(?:ing)?>", re.IGNORECASE)
_THINK_CLOSE = re.compile(r"</think(?:ing)?>", re.IGNORECASE)

_EXPLICIT_CORRECTION = re.compile(
    r"(?:you should say|correct form|\bgrammar\b|instead of|\bmistake\b|you meant|the right way)",
    re.IGNORECASE,
)
_MARKDOWN_OR_EMOJI = re.compile(r"(?:[*#`_]{1,3}|\[[^\]]+\]\([^)]+\)|[\U0001F300-\U0001FAFF])")
_SENTENCE_SPLIT = re.compile(r"[.!?]+")


def system_prompt_sha256() -> str:
    return hashlib.sha256(SYSTEM_PROMPT.encode("utf-8")).hexdigest()


def stable_prefix() -> str:
    return f"{SYSTEM_PROMPT}\n\n"


def uses_think_field(model: str) -> bool:
    return model.lower().startswith("qwen3")


def turn_seed(dialogue_id: str, turn_index: int) -> int:
    digest = hashlib.sha256(f"s4:{dialogue_id}:{turn_index}".encode()).digest()
    return int.from_bytes(digest[:4], "big") % (2**31 - 1)


def dialogue_blind_map(dialogue_id: str) -> dict[str, str]:
    """Map blind labels A/B/C to model names for one dialogue."""
    seed = BLIND_MASTER_SEED + int.from_bytes(
        hashlib.sha256(dialogue_id.encode()).digest()[:4], "big"
    )
    rng = random.Random(seed)
    shuffled = list(MODELS)
    rng.shuffle(shuffled)
    return {label: shuffled[i] for i, label in enumerate(LABELS)}


def build_blind_key(dialogue_ids: list[str]) -> dict[str, dict[str, str]]:
    return {did: dialogue_blind_map(did) for did in dialogue_ids}


def invert_blind_map(label_to_model: dict[str, str]) -> dict[str, str]:
    return {model: label for label, model in label_to_model.items()}


def strip_think_blocks(text: str) -> tuple[str, int]:
    leaks = 0
    out = text
    while True:
        match = _THINK_BLOCK.search(out)
        if match is None:
            break
        leaks += 1
        out = out[: match.start()] + out[match.end() :]
    leaks += len(_THINK_OPEN.findall(out))
    leaks += len(_THINK_CLOSE.findall(out))
    out = _THINK_OPEN.sub("", out)
    out = _THINK_CLOSE.sub("", out)
    return out.strip(), leaks


def count_sentences(text: str) -> int:
    parts = [p.strip() for p in _SENTENCE_SPLIT.split(text) if p.strip()]
    return max(1, len(parts)) if text.strip() else 0


def ends_with_question(text: str) -> bool:
    return text.strip().endswith("?")


def reply_metrics(text: str) -> dict[str, Any]:
    cleaned, think_leaks = strip_think_blocks(text)
    words = len(cleaned.split()) if cleaned else 0
    return {
        "text": cleaned,
        "raw_text": text,
        "word_count": words,
        "sentence_count": count_sentences(cleaned),
        "ends_with_question": ends_with_question(cleaned),
        "contains_explicit_correction": bool(_EXPLICIT_CORRECTION.search(cleaned)),
        "contains_markdown_or_emoji": bool(_MARKDOWN_OR_EMOJI.search(cleaned)),
        "think_leak_count": think_leaks,
    }


class S4LlmRunner(Protocol):
    def generate(
        self,
        model: str,
        prompt: str,
        *,
        seed: int,
    ) -> tuple[str, dict[str, Any]]: ...


@dataclass
class FakeS4LlmRunner:
    """Deterministic replies for unit tests."""

    reply_template: str = "That sounds interesting. What happened next?"

    def generate(
        self,
        model: str,
        prompt: str,
        *,
        seed: int,
    ) -> tuple[str, dict[str, Any]]:
        del model
        reply = f"{self.reply_template} (seed={seed})"
        stats = {
            "eval_count": len(reply.split()),
            "ttft_s": 0.01,
            "total_s": 0.05,
        }
        return reply, stats


def aggregate_automatic_metrics(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Per model aggregates from reply metric rows (must include 'model' key)."""
    by_model: dict[str, list[dict[str, Any]]] = {m: [] for m in MODELS}
    for row in rows:
        model = row.get("model")
        if model in by_model:
            by_model[model].append(row)

    out: dict[str, dict[str, Any]] = {}
    for model, items in by_model.items():
        if not items:
            out[model] = {}
            continue
        words = [float(r.get("word_count") or 0) for r in items]
        questions = [1.0 if r.get("ends_with_question") else 0.0 for r in items]
        explicit = sum(1 for r in items if r.get("contains_explicit_correction"))
        markdown = sum(1 for r in items if r.get("contains_markdown_or_emoji"))
        thinks = sum(int(r.get("think_leak_count") or 0) for r in items)
        ttfts = [float(r.get("ttft_s") or 0) for r in items if r.get("ttft_s") is not None]
        out[model] = {
            "reply_count": len(items),
            "mean_words": sum(words) / len(words),
            "pct_ends_with_question": 100.0 * sum(questions) / len(questions),
            "explicit_correction_count": explicit,
            "explicit_correction_rate_pct": 100.0 * explicit / len(items),
            "markdown_or_emoji_count": markdown,
            "think_leak_count": thinks,
            "latency_ttft_p50_s": percentile_nearest_rank(ttfts, 50) if ttfts else None,
            "latency_label": "informational",
        }
    return out


@dataclass
class ModelDialogueState:
    state: ConversationState = field(default_factory=ConversationState)

    def prompt_for_turn(self, prefix: str, user_text: str) -> str:
        self.state.prepare_turn()
        return build_prompt(prefix, self.state, user_text)

    def record(self, user_text: str, assistant_text: str) -> None:
        self.state.append(user_text, assistant_text)
