"""Analysis pipeline stages 4–6: GEC corrector, type classifier, confirm (T-024)."""

from __future__ import annotations

import asyncio
import json
import logging
import math
import re
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field, ValidationError

from backend.analysis.divergence import normalize
from backend.analysis.gec_diff import (
    ERROR_TYPE_IDS,
    GEC_CATEGORY_IDS,
    DiffEdit,
    category_id_from_op_type,
    derive_edits,
    edit_overlaps_allowlist,
    should_drop_style_edit,
    token_spans,
    vote_edits_by_pair,
)
from backend.analysis.gmap_refine import load_gmap_v2_rules, refine_concept_id
from backend.analysis.pipeline import FILLER_TOKENS, a_words_json_for_gate, parse_words_json
from backend.core.errors import (
    ConfigError,
    ModelUnavailable,
    ProviderTimeout,
    ProviderUnavailable,
)
from backend.providers.base import LLMOptions, Msg, ProviderCapabilities

_LOG = logging.getLogger(__name__)

_REPO_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_GEC_PROMPTS = _REPO_ROOT / "content" / "prompts" / "gec.yaml"
_DEFAULT_GRAMMAR_MAP = _REPO_ROOT / "content" / "concepts" / "grammar_map.yaml"
_CLASSIFIER_MARKER = "error TYPE"

_SENT_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


class GecPromptBundle(BaseModel):
    version: str
    corrector_system: str
    classifier_fewshot: str
    classifier_system: str


class CorrectorOutputModel(BaseModel):
    corrected: str


class TypeClassifierOutputModel(BaseModel):
    type: str
    confidence: float = Field(ge=0.0, le=1.0)
    why: str = ""


def default_gec_prompts_path() -> Path:
    return _DEFAULT_GEC_PROMPTS


def default_grammar_map_path() -> Path:
    return _DEFAULT_GRAMMAR_MAP


def load_gec_prompts(path: Path | None = None) -> GecPromptBundle:
    resolved = path or default_gec_prompts_path()
    if not resolved.is_file():
        from backend.core.errors import ConfigError

        raise ConfigError(f"gec prompts not found: {resolved}")
    with resolved.open(encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}
    try:
        return GecPromptBundle.model_validate(raw)
    except ValidationError as exc:
        from backend.core.errors import ConfigError

        raise ConfigError(f"invalid gec prompts: {exc}") from exc


def load_grammar_map(
    path: Path | None = None,
    *,
    concept_ids: frozenset[str] | None = None,
) -> dict[str, str]:
    from backend.core.errors import ConfigError
    from backend.learner.concepts import load_concepts

    resolved = path or default_grammar_map_path()
    if not resolved.is_file():
        raise ConfigError(f"grammar map not found: {resolved}")
    with resolved.open(encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}
    mapping = raw.get("map")
    if not isinstance(mapping, dict):
        raise ConfigError("grammar_map.map must be a mapping")
    valid_ids = concept_ids or frozenset(e.id for e in load_concepts())
    if set(mapping.keys()) != set(GEC_CATEGORY_IDS):
        missing = GEC_CATEGORY_IDS - set(mapping.keys())
        extra = set(mapping.keys()) - GEC_CATEGORY_IDS
        raise ConfigError(
            f"grammar_map must cover every GEC category; missing={missing!r} extra={extra!r}"
        )
    out: dict[str, str] = {}
    for cat, concept_id in mapping.items():
        cid = str(concept_id)
        if cid not in valid_ids:
            raise ConfigError(f"grammar_map target {cid!r} not in concept seed")
        out[str(cat)] = cid
    return out


def classifier_v2_system(bundle: GecPromptBundle) -> str:
    return f"{bundle.classifier_system}\n{bundle.classifier_fewshot}"


def build_corrector_prompt(sentence: str, bundle: GecPromptBundle) -> str:
    return (
        f"{bundle.corrector_system}\n\n"
        f"Sentence:\n{sentence}\n\n"
        'Return JSON with key "corrected".'
    )


def build_classifier_v2_prompt(
    original: str,
    corrected: str,
    edit: DiffEdit,
    bundle: GecPromptBundle,
) -> str:
    op_label = {"M": "missing", "R": "replacement", "U": "unnecessary"}[edit.op]
    orig_bit = f'"{edit.original}"' if edit.original else "(nothing)"
    repl_bit = f'"{edit.replacement}"' if edit.replacement else "(nothing)"
    system = classifier_v2_system(bundle)
    return (
        f"{system}\n\n"
        f"Original sentence: {original}\n"
        f"Corrected sentence: {corrected}\n"
        f"Edit ({edit.op}={op_label}): {orig_bit} -> {repl_bit} "
        f"(chars {edit.start}-{edit.end})\n\n"
        f"Return JSON with {_CLASSIFIER_MARKER} (enum), confidence, optional why."
    )


def corrector_json_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {"corrected": {"type": "string"}},
        "required": ["corrected"],
    }


def type_classifier_json_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "type": {"type": "string", "enum": list(ERROR_TYPE_IDS)},
            "confidence": {"type": "number"},
            "why": {"type": "string"},
        },
        "required": ["type", "confidence"],
    }


def display_tokens_with_spans(text_display: str) -> list[dict[str, Any]]:
    """Non-filler display tokens with char spans in ``text_display``."""
    out: list[dict[str, Any]] = []
    for tok, start, end in token_spans(text_display):
        base = normalize(tok).split()[0] if normalize(tok) else ""
        if base in FILLER_TOKENS:
            continue
        out.append({"text": tok, "start": start, "end": end})
    return out


def strip_fillers_display(text: str) -> str:
    return " ".join(t["text"] for t in display_tokens_with_spans(text))


def words_conf_aligned(
    display_tokens: list[dict[str, Any]],
    words_json_raw: str | None,
) -> list[float | None] | None:
    words_raw = parse_words_json(words_json_raw)
    gated = a_words_json_for_gate(words_raw)
    if len(gated) != len(display_tokens):
        return None
    out: list[float | None] = []
    for item in gated:
        c = item.get("conf")
        if isinstance(c, (int, float)) and not math.isnan(float(c)):
            out.append(float(c))
        else:
            out.append(None)
    return out


def build_norm_token_map(
    display_tokens: list[dict[str, Any]],
    stage1_tokens: list[str],
) -> tuple[bool, list[tuple[int, int]]]:
    """Per display-token index → [norm_start, norm_end) in stage-1 token space."""
    flat: list[str] = []
    ranges: list[tuple[int, int]] = []
    for tok in display_tokens:
        parts = [p for p in normalize(tok["text"]).split() if p]
        start = len(flat)
        flat.extend(parts)
        ranges.append((start, len(flat)))
    return flat == list(stage1_tokens), ranges


def sent_token_offset_in_turn(stripped: str, sent_char_offset: int) -> int:
    count = 0
    for _tok, s, end in token_spans(stripped):
        if end <= sent_char_offset:
            count += 1
        elif s >= sent_char_offset:
            break
    return count


def edit_sentence_token_indices(edit: DiffEdit, sentence: str) -> list[int]:
    sent_spans = token_spans(sentence)
    if not sent_spans:
        return []
    indices: list[int] = []
    if edit.op == "M":
        for i, (_t, s, e) in enumerate(sent_spans):
            if s <= edit.start <= e:
                if i > 0:
                    indices.append(i - 1)
                if i + 1 < len(sent_spans):
                    indices.append(i + 1)
                elif i < len(sent_spans):
                    indices.append(i)
    else:
        for i, (_t, s, e) in enumerate(sent_spans):
            if s < edit.end and e > edit.start:
                indices.append(i)
    return indices


def _m_display_anchor(
    edit: DiffEdit,
    sentence: str,
    sent_token_offset: int,
    display_tokens: list[dict[str, Any]],
) -> tuple[int, int]:
    """Zero-width finding span at the M-edit anchor in ``text_display``."""
    sent_spans = token_spans(sentence)
    if not sent_spans:
        return (0, 0)
    anchor = edit.start
    for i, (_t, s, _e) in enumerate(sent_spans):
        if anchor <= s:
            gi = sent_token_offset + i
            if 0 <= gi < len(display_tokens):
                pos = display_tokens[gi]["start"]
                return pos, pos
            break
    gi = sent_token_offset + len(sent_spans) - 1
    if 0 <= gi < len(display_tokens):
        pos = display_tokens[gi]["end"]
        return pos, pos
    return (0, 0)


def edit_to_display_char_span(
    edit: DiffEdit,
    sentence: str,
    sent_token_offset: int,
    display_tokens: list[dict[str, Any]],
) -> tuple[int, int]:
    if edit.op == "M":
        return _m_display_anchor(edit, sentence, sent_token_offset, display_tokens)
    local = edit_sentence_token_indices(edit, sentence)
    global_idx = [sent_token_offset + i for i in local]
    global_idx = [i for i in global_idx if 0 <= i < len(display_tokens)]
    if not global_idx:
        return (0, 0)
    return display_tokens[min(global_idx)]["start"], display_tokens[max(global_idx)]["end"]


def mean_conf_for_edit(
    edit: DiffEdit,
    sentence: str,
    *,
    sent_token_offset: int,
    words_conf: list[float | None] | None,
) -> float | None:
    if words_conf is None:
        return None
    local = edit_sentence_token_indices(edit, sentence)
    indices = [sent_token_offset + i for i in local]
    confs: list[float] = []
    for gi in indices:
        if gi < 0 or gi >= len(words_conf):
            continue
        c = words_conf[gi]
        if c is not None:
            confs.append(c)
    if not confs:
        return None
    return sum(confs) / len(confs)


def _norm_range_for_display_indices(
    display_indices: list[int],
    display_to_norm: list[tuple[int, int]],
) -> tuple[int, int] | None:
    if not display_indices:
        return None
    lo = min(display_to_norm[i][0] for i in display_indices if i < len(display_to_norm))
    hi = max(display_to_norm[i][1] for i in display_indices if i < len(display_to_norm))
    return lo, hi


def _ranges_overlap_or_adjacent(a0: int, a1: int, b0: int, b1: int) -> bool:
    if a0 < b1 and b0 < a1:
        return True
    return a1 == b0 or b1 == a0


def divergence_support_for_edit(
    edit: DiffEdit,
    sentence: str,
    *,
    sent_token_offset: int,
    norm_map_ok: bool,
    display_to_norm: list[tuple[int, int]],
    kept_candidates: list[dict[str, Any]],
) -> bool | None:
    if not norm_map_ok:
        return None
    local = edit_sentence_token_indices(edit, sentence)
    display_idx = [sent_token_offset + i for i in local]
    display_idx = [i for i in display_idx if 0 <= i < len(display_to_norm)]
    norm_rng = _norm_range_for_display_indices(display_idx, display_to_norm)
    if norm_rng is None:
        return False
    n_start, n_end = norm_rng
    is_m = edit.op == "M"
    for cand in kept_candidates:
        rs, re_ = int(cand["ref_start"]), int(cand["ref_end"])
        if rs == re_:
            if _ranges_overlap_or_adjacent(n_start, n_end, rs, re_):
                return True
            if is_m and (n_start == rs or n_end == re_):
                return True
        elif n_start < re_ and rs < n_end:
            return True
    return False


def split_sentences(text: str) -> list[tuple[str, int]]:
    if not text.strip():
        return []
    parts = _SENT_SPLIT_RE.split(text.strip())
    out: list[tuple[str, int]] = []
    offset = 0
    base = text.strip()
    for part in parts:
        part = part.strip()
        if not part:
            continue
        idx = base.find(part, offset)
        if idx < 0:
            idx = offset
        out.append((part, idx))
        offset = idx + len(part)
    if not out and text.strip():
        out.append((text.strip(), 0))
    return out


def word_count(sentence: str) -> int:
    return len([t for t in token_spans(sentence)])


def derive_edits_for_correction(sentence: str, corrected: str) -> list[DiffEdit]:
    if corrected == sentence:
        return []
    raw = derive_edits(sentence, corrected)
    out: list[DiffEdit] = []
    for d in raw:
        if should_drop_style_edit(d):
            continue
        out.append(d)
    return out


def parse_corrector_response(raw: str) -> str | None:
    try:
        data = json.loads(raw)
        return CorrectorOutputModel.model_validate(data).corrected
    except (json.JSONDecodeError, ValidationError):
        return None


def parse_type_classifier_response(raw: str) -> TypeClassifierOutputModel | None:
    try:
        data = json.loads(raw)
        parsed = TypeClassifierOutputModel.model_validate(data)
    except (json.JSONDecodeError, ValidationError):
        return None
    if parsed.type not in ERROR_TYPE_IDS:
        return None
    return parsed


@dataclass(frozen=True)
class GrammarRuntime:
    temperatures: tuple[float, ...]
    llm_extra: dict[str, object]
    analysis_model: str
    capabilities: ProviderCapabilities


def _llm_capability_fallbacks(caps: ProviderCapabilities) -> list[str]:
    fallbacks: list[str] = []
    if not caps.seed:
        fallbacks.append("seed")
    if not caps.structured_output:
        fallbacks.append("structured_output")
    if not caps.prewarm:
        fallbacks.append("prewarm")
    return fallbacks


def _merge_provider_fallbacks(
    llm_fallbacks: list[str],
    stage3: dict[str, Any],
) -> list[str]:
    merged = list(llm_fallbacks)
    for item in stage3.get("provider_fallbacks") or []:
        if isinstance(item, str) and item not in merged:
            merged.append(item)
    return merged


def load_grammar_runtime(*, grammar_seeds: list[int]) -> GrammarRuntime:
    from backend.core.config import load_settings
    from backend.providers.llm_select import (
        effective_llm_provider_name,
        llm_provider_name,
        openai_model_name,
    )
    from backend.providers.models_config import (
        analysis_llm_model_name,
        analysis_llm_temperatures,
        load_models_yaml,
    )
    from backend.providers.provider_registry import default_provider_registry

    doc = load_models_yaml()
    role = doc.provider_role("analysis_llm")
    temps_tuple = analysis_llm_temperatures()
    if len(temps_tuple) != len(grammar_seeds):
        raise ConfigError(
            "analysis_llm.options.temperature count must match grammar.seeds "
            f"({len(temps_tuple)} != {len(grammar_seeds)})"
        )
    model = (
        openai_model_name() if llm_provider_name() == "openai" else analysis_llm_model_name()
    )
    settings = load_settings()
    llm_extra = dict(role.options)
    # App keep_alive drives the Ollama runner; models.yaml token is ModelManager policy only.
    llm_extra["keep_alive"] = settings.conversation.keep_alive
    provider_name = effective_llm_provider_name(role)
    caps = default_provider_registry().get_capabilities(provider_name)
    return GrammarRuntime(
        temperatures=temps_tuple,
        llm_extra=llm_extra,
        analysis_model=model,
        capabilities=caps,
    )


def _load_turns_from_db(
    session_factory: Any,
    turn_ids: list[int],
) -> dict[int, dict[str, Any]]:
    from backend.storage.models import Turn

    out: dict[int, dict[str, Any]] = {}
    with session_factory() as db:
        for tid in turn_ids:
            turn = db.get(Turn, tid)
            if turn is None:
                continue
            typed = False
            if turn.asr_info_json:
                try:
                    info = json.loads(turn.asr_info_json)
                    typed = info.get("source") == "typed"
                except json.JSONDecodeError:
                    pass
            out[tid] = {
                "text_display": turn.text_display or "",
                "words_json": turn.words_json,
                "typed": typed,
            }
    return out


def _prepare_turn_gec_context(
    *,
    turn_id: int,
    idx: int,
    text_display: str,
    words_json_raw: str | None,
    typed: bool,
    stage1_tokens: list[str],
    s3_row: dict[str, Any],
) -> dict[str, Any]:
    display_tokens = display_tokens_with_spans(text_display)
    words_conf = words_conf_aligned(display_tokens, words_json_raw)
    norm_map_ok, display_to_norm = build_norm_token_map(display_tokens, stage1_tokens)
    return {
        "turn_id": turn_id,
        "idx": idx,
        "text_display": text_display,
        "display_tokens": display_tokens,
        "words_conf": words_conf,
        "typed": typed,
        "reduced_confidence": bool(s3_row.get("reduced_confidence")),
        "kept_candidates": list(s3_row.get("kept_candidates") or []),
        "norm_map_ok": norm_map_ok,
        "display_to_norm": display_to_norm,
        "stage1_tokens": list(stage1_tokens),
    }


async def _llm_chat_once(
    llm: Any,
    prompt: str,
    *,
    schema: dict[str, Any],
    temperature: float,
    seed: int | None,
    grammar: Any,
    runtime: GrammarRuntime,
) -> str:
    seed_eff = seed if runtime.capabilities.seed else None
    schema_for_provider = schema if runtime.capabilities.structured_output else None
    opts = LLMOptions(
        temperature=temperature,
        seed=seed_eff,
        max_tokens=grammar.num_predict,
        extra=dict(runtime.llm_extra),
    )
    out = await llm.chat(
        [Msg(role="user", content=prompt)],
        schema=schema_for_provider,
        stream=False,
        options=opts,
    )
    return str(out)


async def _llm_chat_retry(
    llm: Any,
    prompt: str,
    *,
    schema: dict[str, Any],
    temperature: float,
    seed: int | None,
    grammar: Any,
    runtime: GrammarRuntime,
) -> str | None:
    try:
        return await _llm_chat_once(
            llm,
            prompt,
            schema=schema,
            temperature=temperature,
            seed=seed,
            grammar=grammar,
            runtime=runtime,
        )
    except ProviderTimeout:
        try:
            return await _llm_chat_once(
                llm,
                prompt,
                schema=schema,
                temperature=temperature,
                seed=seed,
                grammar=grammar,
                runtime=runtime,
            )
        except (ProviderTimeout, ModelUnavailable, ProviderUnavailable):
            return None
    except (ModelUnavailable, ProviderUnavailable):
        return None


def _stage3_by_turn(stage3: dict[str, Any]) -> dict[int, dict[str, Any]]:
    return {int(r["turn_id"]): r for r in (stage3.get("turns") or [])}


def _sample_edit_spans(edits: list[DiffEdit]) -> list[dict[str, int]]:
    return [{"start": int(d.start), "end": int(d.end)} for d in edits]


def _sentence_record(
    *,
    turn_id: int,
    idx: int,
    sent_idx: int,
    text: str,
    skip_reason: str | None = None,
    n_valid_samples: int = 0,
    edits: list[dict[str, Any]] | None = None,
    sample_edits: list[list[dict[str, int]]] | None = None,
    sent_token_offset: int = 0,
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "turn_id": turn_id,
        "idx": idx,
        "sent_idx": sent_idx,
        "text": text,
        "skip_reason": skip_reason,
        "n_valid_samples": n_valid_samples,
        "edits": edits or [],
        "sent_token_offset": sent_token_offset,
    }
    if sample_edits is not None:
        out["sample_edits"] = sample_edits
    return out


async def run_grammar_stage4(
    ctx: Any,
    *,
    session_factory: Any,
    model_manager: Any,
    prompts: GecPromptBundle,
    grammar: Any,
    runtime: GrammarRuntime,
    stage1: dict[str, Any],
    stage3: dict[str, Any],
    progress_start: float,
    progress_end: float,
) -> dict[str, Any]:
    turns = list(stage1.get("turns") or [])
    s3_by = _stage3_by_turn(stage3)
    sentences_out: list[dict[str, Any]] = []
    totals = Counter()
    gec_status = "ok"
    skip_reason: str | None = None
    llm_ms = 0
    consecutive_sentence_failures = 0
    llm_stop = False
    acquire_failed = False

    turn_ids = [int(r["turn_id"]) for r in turns]
    db_rows = await asyncio.to_thread(_load_turns_from_db, session_factory, turn_ids)
    turn_contexts: list[dict[str, Any]] = []
    for row in turns:
        tid = int(row["turn_id"])
        db = db_rows.get(tid, {})
        turn_contexts.append(
            _prepare_turn_gec_context(
                turn_id=tid,
                idx=int(row["idx"]),
                text_display=str(db.get("text_display", "")),
                words_json_raw=db.get("words_json"),
                typed=bool(db.get("typed")),
                stage1_tokens=list(row.get("tokens") or []),
                s3_row=s3_by.get(tid, {}),
            )
        )
    turn_by_id = {t["turn_id"]: t for t in turn_contexts}

    sent_idx_counter: dict[int, int] = defaultdict(int)
    all_tasks: list[tuple[dict[str, Any], str, int, int, int]] = []
    for row in turns:
        tcx = turn_by_id[int(row["turn_id"])]
        stripped = strip_fillers_display(tcx["text_display"])
        for sent, char_off in split_sentences(stripped):
            sent_idx = sent_idx_counter[int(row["turn_id"])]
            sent_idx_counter[int(row["turn_id"])] += 1
            sto = sent_token_offset_in_turn(stripped, char_off)
            wc = word_count(sent)
            if wc < grammar.min_words:
                sentences_out.append(
                    _sentence_record(
                        turn_id=int(row["turn_id"]),
                        idx=int(row["idx"]),
                        sent_idx=sent_idx,
                        text=sent,
                        skip_reason="too_short",
                        sent_token_offset=sto,
                    )
                )
                totals["skipped_by_reason:too_short"] += 1
                continue
            if wc > grammar.max_words:
                sentences_out.append(
                    _sentence_record(
                        turn_id=int(row["turn_id"]),
                        idx=int(row["idx"]),
                        sent_idx=sent_idx,
                        text=sent,
                        skip_reason="too_long",
                        sent_token_offset=sto,
                    )
                )
                totals["skipped_by_reason:too_long"] += 1
                continue
            all_tasks.append((row, sent, char_off, sto, sent_idx))

    mm = model_manager
    handle = None
    llm = None

    try:
        handle = await mm.acquire("analysis_llm")
        llm = handle.provider
    except (ModelUnavailable, ProviderUnavailable):
        acquire_failed = True
        gec_status = "skipped"
        skip_reason = "llm_unavailable"
        llm_stop = True

    try:
        n_work = len(all_tasks)
        for i, (row, sent, _char_off, sto, sent_idx) in enumerate(all_tasks):
            if ctx.is_cancelled() or ctx.is_stopping():
                return {}
            if n_work:
                frac = progress_start + (progress_end - progress_start) * (i + 1) / n_work
                await ctx.progress(frac)

            if llm_stop:
                sentences_out.append(
                    _sentence_record(
                        turn_id=int(row["turn_id"]),
                        idx=int(row["idx"]),
                        sent_idx=sent_idx,
                        text=sent,
                        skip_reason="llm_unavailable",
                        sent_token_offset=sto,
                    )
                )
                continue

            sample_pairs: list[tuple[str, list[DiffEdit]]] = []
            n_valid = 0
            invalid_samples = 0
            style_dropped = 0
            provider_sample_failures = 0
            samples_attempted = 0

            temps = list(runtime.temperatures)
            seeds = list(grammar.seeds)
            for temp, seed in zip(temps, seeds, strict=True):
                if consecutive_sentence_failures >= grammar.max_consecutive_failures:
                    llm_stop = True
                    break
                samples_attempted += 1
                prompt = build_corrector_prompt(sent, prompts)
                t0 = time.perf_counter()
                raw = await _llm_chat_retry(
                    llm,
                    prompt,
                    schema=corrector_json_schema(),
                    temperature=temp,
                    seed=seed,
                    grammar=grammar,
                    runtime=runtime,
                )
                llm_ms += int((time.perf_counter() - t0) * 1000)
                totals["llm_calls"] += 1
                if raw is None:
                    provider_sample_failures += 1
                    invalid_samples += 1
                    continue
                corrected = parse_corrector_response(raw)
                if corrected is None or not corrected.strip():
                    invalid_samples += 1
                    continue
                n_valid += 1
                edits = derive_edits_for_correction(sent, corrected)
                style_dropped += len(derive_edits(sent, corrected)) - len(edits)
                sample_pairs.append((corrected, edits))

            if (
                n_valid == 0
                and samples_attempted > 0
                and provider_sample_failures == samples_attempted
            ):
                consecutive_sentence_failures += 1
                if consecutive_sentence_failures >= grammar.max_consecutive_failures:
                    llm_stop = True
            elif n_valid > 0:
                consecutive_sentence_failures = 0

            sample_edits = [_sample_edit_spans(edits) for _corr, edits in sample_pairs]
            voted = vote_edits_by_pair(sample_pairs) if sample_pairs else []
            edit_records = [
                {
                    "start": v.edit.start,
                    "end": v.edit.end,
                    "original": v.edit.original,
                    "replacement": v.edit.replacement,
                    "op": v.edit.op,
                    "votes": v.votes,
                    "corrected": v.corrected,
                }
                for v in voted
            ]
            sent_skip = None
            if llm_stop and n_valid == 0 and provider_sample_failures > 0:
                sent_skip = "llm_unavailable"
            sentences_out.append(
                _sentence_record(
                    turn_id=int(row["turn_id"]),
                    idx=int(row["idx"]),
                    sent_idx=sent_idx,
                    text=sent,
                    skip_reason=sent_skip,
                    n_valid_samples=n_valid,
                    edits=edit_records,
                    sample_edits=sample_edits,
                    sent_token_offset=sto,
                )
            )
            totals["invalid_samples"] += invalid_samples
            totals["style_dropped"] += style_dropped
            totals["sentences"] += 1

        if acquire_failed:
            gec_status = "skipped"
        else:
            any_valid = any(int(s.get("n_valid_samples") or 0) > 0 for s in sentences_out)
            any_unavail = any(s.get("skip_reason") == "llm_unavailable" for s in sentences_out)
            if any_valid and (llm_stop or any_unavail):
                gec_status = "partial"
                skip_reason = None
            elif any_valid:
                gec_status = "ok"
                skip_reason = None
            else:
                gec_status = "skipped"
                skip_reason = "llm_unavailable"
    finally:
        if handle is not None:
            await mm.release(handle)

    _LOG.info(
        "analyze stage 4 sentences=%s gec=%s llm_calls=%s invalid=%s",
        totals.get("sentences", 0),
        gec_status,
        totals.get("llm_calls", 0),
        totals.get("invalid_samples", 0),
    )
    skipped_by_reason = {
        k.split(":", 1)[1]: v for k, v in totals.items() if k.startswith("skipped_by_reason:")
    }
    return {
        "turns": turn_contexts,
        "sentences": sentences_out,
        "totals": {
            "sentences": totals.get("sentences", 0),
            "skipped_by_reason": skipped_by_reason,
            "llm_calls": totals.get("llm_calls", 0),
            "invalid_samples": totals.get("invalid_samples", 0),
            "style_dropped": totals.get("style_dropped", 0),
            "llm_ms": llm_ms,
        },
        "gec": gec_status,
        "skip_reason": skip_reason,
        "model": runtime.analysis_model,
        "prompt_version": prompts.version,
        "provider_fallbacks": _merge_provider_fallbacks(
            _llm_capability_fallbacks(runtime.capabilities),
            stage3,
        ),
    }


async def run_grammar_stage5(
    ctx: Any,
    *,
    model_manager: Any,
    prompts: GecPromptBundle,
    grammar: Any,
    runtime: GrammarRuntime,
    stage4: dict[str, Any],
    progress_start: float,
    progress_end: float,
) -> dict[str, Any]:
    if stage4.get("gec") == "skipped":
        return {
            "edits": [],
            "totals": {"llm_calls": 0, "dropped": 0, "llm_ms": 0},
            "skip_reason": stage4.get("skip_reason") or "llm_unavailable",
        }

    work: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for sent in stage4.get("sentences") or []:
        if sent.get("skip_reason"):
            continue
        if int(sent.get("n_valid_samples") or 0) <= 0:
            continue
        for ed in sent.get("edits") or []:
            work.append((sent, ed))

    mm = model_manager
    handle = None
    llm = None
    edits_out: list[dict[str, Any]] = []
    totals = Counter()
    try:
        try:
            handle = await mm.acquire("analysis_llm")
            llm = handle.provider
        except (ModelUnavailable, ProviderUnavailable):
            return {
                "edits": [],
                "totals": {"llm_calls": 0, "dropped": 0, "llm_ms": 0},
                "skip_reason": "llm_unavailable",
            }

        for i, (sent_blob, item) in enumerate(work):
            if ctx.is_cancelled() or ctx.is_stopping():
                return {}
            if work:
                frac = progress_start + (progress_end - progress_start) * (i + 1) / len(work)
                await ctx.progress(frac)
            sentence = str(sent_blob["text"])
            diff = DiffEdit(
                start=int(item["start"]),
                end=int(item["end"]),
                original=str(item["original"]),
                replacement=str(item["replacement"]),
                op=item["op"],  # type: ignore[arg-type]
            )
            prompt = build_classifier_v2_prompt(
                sentence, str(item["corrected"]), diff, prompts
            )
            parsed = None
            for attempt in range(2):
                totals["llm_calls"] += 1
                raw = await _llm_chat_retry(
                    llm,
                    prompt,
                    schema=type_classifier_json_schema(),
                    temperature=0.0,
                    seed=None,
                    grammar=grammar,
                    runtime=runtime,
                )
                if raw is None:
                    if attempt == 0:
                        continue
                    break
                parsed = parse_type_classifier_response(raw)
                if parsed is not None:
                    break
            if parsed is None:
                totals["dropped"] += 1
                continue
            category_id = category_id_from_op_type(diff.op, parsed.type, set(GEC_CATEGORY_IDS))
            edits_out.append(
                {
                    "turn_id": int(sent_blob["turn_id"]),
                    "idx": int(sent_blob["idx"]),
                    "sent_idx": int(sent_blob["sent_idx"]),
                    "start": int(item["start"]),
                    "end": int(item["end"]),
                    "original": str(item["original"]),
                    "replacement": str(item["replacement"]),
                    "op": item["op"],
                    "votes": int(item["votes"]),
                    "corrected": str(item["corrected"]),
                    "type": parsed.type,
                    "category_id": category_id,
                    "classifier_conf": parsed.confidence,
                }
            )
    finally:
        if handle is not None:
            await mm.release(handle)

    _LOG.info(
        "analyze stage 5 classified=%s dropped=%s llm_calls=%s",
        len(edits_out),
        totals.get("dropped", 0),
        totals.get("llm_calls", 0),
    )
    return {
        "edits": edits_out,
        "totals": {
            "llm_calls": totals.get("llm_calls", 0),
            "dropped": totals.get("dropped", 0),
            "llm_ms": 0,
        },
        "skip_reason": None,
    }


def run_grammar_stage6(
    *,
    grammar: Any,
    grammar_map: dict[str, str],
    stage4: dict[str, Any],
    stage5: dict[str, Any],
    gmap_v2_rules: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    if stage4.get("gec") == "skipped" or stage5.get("skip_reason"):
        return {"findings": [], "totals": {"confirmed": 0, "suspected": 0, "by_category_id": {}}}

    turn_by_id = {int(t["turn_id"]): t for t in (stage4.get("turns") or [])}
    sentences_by_key = {
        (int(s["turn_id"]), int(s["sent_idx"])): s for s in (stage4.get("sentences") or [])
    }
    n_samples = len(grammar.seeds)
    seedless = "seed" in (stage4.get("provider_fallbacks") or [])
    refine_rules = gmap_v2_rules if gmap_v2_rules is not None else load_gmap_v2_rules()
    findings: list[dict[str, Any]] = []
    tier_counts: Counter = Counter()
    cat_counts: Counter = Counter()

    for ed in stage5.get("edits") or []:
        votes = int(ed["votes"])
        confirmed_by: list[str] = []
        demoted_by: list[str] = []
        tier: Literal["confirmed", "suspected"] = "confirmed"

        if votes >= grammar.min_votes:
            confirmed_by.append("samples_2of3")
        else:
            demoted_by.append("votes")
            tier = "suspected"

        if ed.get("type"):
            confirmed_by.append("classifier_valid")
        else:
            demoted_by.append("classifier_invalid")
            tier = "suspected"

        sent = sentences_by_key[(int(ed["turn_id"]), int(ed["sent_idx"]))]
        turn = turn_by_id[int(ed["turn_id"])]
        sentence = str(sent["text"])
        sent_token_offset = int(sent.get("sent_token_offset") or 0)
        diff = DiffEdit(
            start=int(ed["start"]),
            end=int(ed["end"]),
            original=str(ed["original"]),
            replacement=str(ed["replacement"]),
            op=ed["op"],  # type: ignore[arg-type]
        )
        turn_start, turn_end = edit_to_display_char_span(
            diff,
            sentence,
            sent_token_offset,
            turn["display_tokens"],
        )

        if edit_overlaps_allowlist(sentence, diff.start, diff.end):
            demoted_by.append("allowlist")
            tier = "suspected"
        else:
            confirmed_by.append("allowlist_clear")

        span_conf = mean_conf_for_edit(
            diff,
            sentence,
            sent_token_offset=sent_token_offset,
            words_conf=turn.get("words_conf"),
        )
        typed = bool(turn.get("typed"))
        reduced = bool(turn.get("reduced_confidence"))
        asr_pass = False
        if typed:
            confirmed_by.append("typed_input")
            asr_pass = True
        elif reduced:
            if span_conf is not None and span_conf >= grammar.span_conf_min:
                confirmed_by.append("asr_conf_ok")
                asr_pass = True
            else:
                demoted_by.append("reduced_confidence")
                tier = "suspected"
        elif span_conf is not None and span_conf < grammar.span_conf_min:
            demoted_by.append("low_asr_conf")
            tier = "suspected"
        else:
            confirmed_by.append("asr_conf_ok")
            asr_pass = True

        if "word_confidence" in (stage4.get("provider_fallbacks") or []):
            if "word_confidence" not in demoted_by:
                demoted_by.append("word_confidence")
            tier = "suspected"

        if demoted_by:
            tier = "suspected"
        elif votes >= grammar.min_votes and ed.get("type") and asr_pass:
            tier = "confirmed"

        div = divergence_support_for_edit(
            diff,
            sentence,
            sent_token_offset=sent_token_offset,
            norm_map_ok=bool(turn.get("norm_map_ok")),
            display_to_norm=list(turn.get("display_to_norm") or []),
            kept_candidates=list(turn.get("kept_candidates") or []),
        )
        concept_id = grammar_map.get(str(ed["category_id"]), "gram.other.general")
        concept_id = refine_concept_id(
            concept_id,
            category_id=str(ed["category_id"]),
            sentence=sentence,
            replacement=str(ed["replacement"]),
            rules=refine_rules,
        )
        finding = {
            "turn_id": ed["turn_id"],
            "idx": ed["idx"],
            "sent_idx": ed["sent_idx"],
            "start": turn_start,
            "end": turn_end,
            "original": ed["original"],
            "replacement": ed["replacement"],
            "op": ed["op"],
            "type": ed.get("type"),
            "category_id": ed["category_id"],
            "concept_id": concept_id,
            "tier": tier,
            "confirmed_by": confirmed_by,
            "demoted_by": demoted_by,
            "votes": votes,
            "confidence": votes / n_samples if n_samples else 0.0,
            "classifier_conf": ed.get("classifier_conf"),
            "span_conf": span_conf,
            "divergence_support": div,
        }
        if seedless:
            finding["seedless"] = True
        findings.append(finding)
        tier_counts[tier] += 1
        cat_counts[str(ed["category_id"])] += 1

    _LOG.info(
        "analyze stage 6 findings=%s confirmed=%s suspected=%s",
        len(findings),
        tier_counts.get("confirmed", 0),
        tier_counts.get("suspected", 0),
    )
    return {
        "findings": findings,
        "totals": {
            "confirmed": tier_counts.get("confirmed", 0),
            "suspected": tier_counts.get("suspected", 0),
            "by_category_id": dict(cat_counts),
        },
    }
