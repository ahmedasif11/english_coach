"""CLI: S3 GEC eval on evals/gold_gec.jsonl (T-007c corrector+classifier; T-007b legacy)."""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError

from spikes.gec_diff import (
    DIALECT_ACCEPTABLE_PHRASES,
    ERROR_TYPE_IDS,
    DiffEdit,
    category_id_from_op_type,
    derive_edits,
    edit_overlaps_allowlist,
    lookup_diff_edit_by_pair,
)
from spikes.gec_metrics import (
    GecTier,
    PredictedEdit,
    aggregate_metrics,
    canonical_pair_key,
    category_confusion_pairs,
    confirmed_tier_false_positives,
    false_positive_analysis,
    filter_by_confidence,
    gold_hand_span_mismatch_analysis,
    missed_edits_by_category,
    suspect_gold_label_mismatches,
    tier_from_samples,
    top_confirmed_false_positive_edits,
)
from spikes.gold_gec import DEFAULT_JSONL, DEFAULT_TAXONOMY, GecRow, load_rows, load_taxonomy
from spikes.memory import load_average, system_memory_snapshot
from spikes.ollama_client import OllamaClient
from spikes.report import SpikeReport, host_info, write_report

DEFAULT_MODEL_PRIMARY = "qwen3:4b-instruct"
DEFAULT_MODEL_SECONDARY = "qwen3:1.7b"
DEFAULT_CHECKPOINT = Path("spikes/out/gec_eval_checkpoint.json")
DEFAULT_REUSE_CHECKPOINT = Path("spikes/out/gec_eval_checkpoint.json")
DEFAULT_T007D_CHECKPOINT = Path("spikes/out/gec_eval_checkpoint-t007d.json")
SPIKE_ID = "S3-gec"
NO_ERROR = "no_error"
CLASSIFIER_V2_MARKER = "error TYPE"

PipelineMode = Literal["corrector", "json_edits"]
ClassifierMode = Literal["legacy", "type_only"]

CORRECTOR_SYSTEM = """You are a minimal grammar corrector for spoken learner English (A2–B2).
Fix grammar errors only. Keep British and American variants unchanged.
Keep contractions and informal spoken forms (kinda, gonna, No worries).
Do not rephrase for style. If the sentence is correct or acceptable, return it unchanged."""

CLASSIFIER_SYSTEM = (
    "You decide if a proposed edit should be reported as a learner grammar error.\n"
    "Pick a taxonomy category when the ORIGINAL span is wrong for standard learner English.\n"
    "Use no_error ONLY when the original is already correct or acceptable "
    "(British/American variant, informal contraction, dialect, style, fragment) "
    "and must not be flagged. Never use no_error because the replacement sounds better."
)

CLASSIFIER_V2_FEWSHOT = """
Examples (pick TYPE only; operation M/R/U is already known):

Original: "Last week I meet my cousin."
Corrected: "Last week I met my cousin."
Edit: replace "meet" -> "met" (R). TYPE: VERB:TENSE

Original: "She don't like spicy food."
Corrected: "She doesn't like spicy food."
Edit: replace "don't" -> "doesn't" (R). TYPE: VERB:SVA

Original: "I am interesting in learning guitar."
Corrected: "I am interested in learning guitar."
Edit: replace "interesting" -> "interested" (R). TYPE: ADJ/ADV

Original: "He suggested to go by train."
Corrected: "He suggested going by train."
Edit: replace "to go" -> "going" (R). TYPE: VERB:FORM

Original: "I went to store yesterday."
Corrected: "I went to the store yesterday."
Edit: insert "the" (M). TYPE: DET

Original: "Listen me carefully."
Corrected: "Listen to me carefully."
Edit: insert "to" (M). TYPE: PREP

Original: "We discussed about the plan."
Corrected: "We discussed the plan."
Edit: delete "about" (U). TYPE: PREP

Original: "There is many reasons."
Corrected: "There are many reasons."
Edit: replace "is" -> "are" (R). TYPE: VERB:SVA

Original: "Always I forget my keys."
Corrected: "I always forget my keys."
Edit: replace "Always I" -> "I always" (R). TYPE: WO

Original: "She is work in a bank."
Corrected: "She is working in a bank."
Edit: replace "work" -> "working" (R). TYPE: VERB:FORM
""".strip()

CLASSIFIER_V2_SYSTEM = (
    "You classify learner grammar errors. The operation (M=missing, R=replacement, "
    "U=unnecessary) is already determined from the diff.\n"
    "Return JSON with key \"type\" — one of the allowed TYPE values only.\n"
    "Use the full sentence context and the edit span. Do not veto valid errors.\n"
    f"{CLASSIFIER_V2_FEWSHOT}"
)

SampleSpec = tuple[float, int | None]
LlmFn = Callable[[str, str, float, int | None], str]


# --- T-007b legacy JSON-edit pipeline ---

LEGACY_SYSTEM_PROMPT = """You are a grammar error detector for spoken learner English (A2–B2).
Find grammar mistakes only. Return JSON with an "edits" array.
If the sentence is correct or acceptable (dialect, contractions, fragments), return edits: [].
When unsure, return edits: [].
Do not flag style-only differences."""


@dataclass
class RawLlmEdit:
    original: str
    replacement: str
    category: str
    confidence: float


class LlmEditModel(BaseModel):
    original: str
    replacement: str
    category: str
    confidence: float = Field(ge=0.0, le=1.0)


class LlmOutputModel(BaseModel):
    edits: list[LlmEditModel] = Field(default_factory=list)


class CorrectorOutputModel(BaseModel):
    corrected: str


class ClassifierOutputModel(BaseModel):
    category: str
    confidence: float = Field(ge=0.0, le=1.0)
    why: str = ""


class TypeClassifierOutputModel(BaseModel):
    type: str
    confidence: float = Field(ge=0.0, le=1.0)
    why: str = ""


class VetoClassifierOutputModel(BaseModel):
    acceptable: bool
    confidence: float = Field(ge=0.0, le=1.0)
    why: str = ""


def gec_json_schema(category_ids: list[str]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "edits": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "original": {"type": "string"},
                        "replacement": {"type": "string"},
                        "category": {"type": "string", "enum": category_ids},
                        "confidence": {"type": "number"},
                    },
                    "required": ["original", "replacement", "category", "confidence"],
                },
            },
        },
        "required": ["edits"],
    }


def corrector_json_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {"corrected": {"type": "string"}},
        "required": ["corrected"],
    }


def classifier_json_schema(category_ids: list[str]) -> dict[str, Any]:
    allowed = category_ids + [NO_ERROR]
    return {
        "type": "object",
        "properties": {
            "category": {"type": "string", "enum": allowed},
            "confidence": {"type": "number"},
            "why": {"type": "string"},
        },
        "required": ["category", "confidence"],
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


def veto_classifier_json_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "acceptable": {"type": "boolean"},
            "confidence": {"type": "number"},
            "why": {"type": "string"},
        },
        "required": ["acceptable", "confidence"],
    }


def build_corrector_prompt(sentence: str) -> str:
    return f"{CORRECTOR_SYSTEM}\n\nSentence:\n{sentence}\n\nReturn JSON with key \"corrected\"."


def build_classifier_prompt(sentence: str, edit: DiffEdit) -> str:
    return (
        f"{CLASSIFIER_SYSTEM}\n\n"
        f"Sentence: {sentence}\n"
        f"Edit: \"{edit.original}\" -> \"{edit.replacement}\" "
        f"(chars {edit.start}-{edit.end})\n\n"
        "Return JSON with category, confidence, optional why (max 25 words)."
    )


def build_classifier_v2_prompt(
    original: str,
    corrected: str,
    edit: DiffEdit,
) -> str:
    op_label = {"M": "missing", "R": "replacement", "U": "unnecessary"}[edit.op]
    orig_bit = f'"{edit.original}"' if edit.original else "(nothing)"
    repl_bit = f'"{edit.replacement}"' if edit.replacement else "(nothing)"
    return (
        f"{CLASSIFIER_V2_SYSTEM}\n\n"
        f"Original sentence: {original}\n"
        f"Corrected sentence: {corrected}\n"
        f"Edit ({edit.op}={op_label}): {orig_bit} -> {repl_bit} "
        f"(chars {edit.start}-{edit.end})\n\n"
        f"Return JSON with {CLASSIFIER_V2_MARKER} (enum), confidence, optional why."
    )


def build_veto_prompt(original: str, edit: DiffEdit) -> str:
    return (
        "Is the ORIGINAL sentence acceptable English (dialect, informal speech, "
        "British/American variant) with no grammar error at the edited span?\n\n"
        f"Original sentence: {original}\n"
        f"Span: \"{edit.original}\" (chars {edit.start}-{edit.end})\n\n"
        'Return JSON: acceptable (true/false), confidence, optional why.'
    )


def dialect_guard_demote(sentence: str, edit: PredictedEdit) -> bool:
    """Demote when the edit span overlaps an allow-list phrase occurrence (word boundaries)."""
    return edit_overlaps_allowlist(sentence, edit.start, edit.end)


def build_user_prompt(sentence: str) -> str:
    return f"Sentence:\n{sentence}\n\nList grammar edits as JSON, or [] if none."


def locate_span(text: str, original: str) -> tuple[int, int] | None:
    if not original:
        return None
    positions: list[int] = []
    start = 0
    while True:
        idx = text.find(original, start)
        if idx < 0:
            break
        positions.append(idx)
        start = idx + 1
    if len(positions) != 1:
        return None
    pos = positions[0]
    return pos, pos + len(original)


@dataclass
class ValidationStats:
    json_errors: int = 0
    schema_errors: int = 0
    offset_errors: int = 0
    category_errors: int = 0
    total_raw_edits: int = 0
    total_valid_edits: int = 0
    total_llm_calls: int = 0
    corrector_calls: int = 0
    classifier_calls: int = 0
    no_error_dropped: int = 0
    veto_dropped: int = 0
    dialect_demoted: int = 0
    style_dropped: int = 0
    unchanged_corrected: int = 0


def parse_llm_response(
    raw_text: str,
    *,
    categories: set[str],
    stats: ValidationStats,
) -> list[RawLlmEdit]:
    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError:
        stats.json_errors += 1
        return []
    try:
        parsed = LlmOutputModel.model_validate(data)
    except ValidationError:
        stats.schema_errors += 1
        return []

    out: list[RawLlmEdit] = []
    for item in parsed.edits:
        stats.total_raw_edits += 1
        if item.category not in categories:
            stats.category_errors += 1
            continue
        out.append(
            RawLlmEdit(
                original=item.original,
                replacement=item.replacement,
                category=item.category,
                confidence=float(item.confidence),
            )
        )
        stats.total_valid_edits += 1
    return out


def validate_edits_for_sentence(
    text: str,
    raw_edits: list[RawLlmEdit],
    *,
    stats: ValidationStats,
) -> list[PredictedEdit]:
    validated: list[PredictedEdit] = []
    for raw in raw_edits:
        span = locate_span(text, raw.original)
        if span is None:
            stats.offset_errors += 1
            continue
        start, end = span
        validated.append(
            PredictedEdit(
                start=start,
                end=end,
                original=raw.original,
                replacement=raw.replacement,
                category=raw.category,
                confidence=raw.confidence,
            )
        )
    return validated


def parse_corrector_response(raw_text: str, stats: ValidationStats) -> str | None:
    try:
        data = json.loads(raw_text)
        parsed = CorrectorOutputModel.model_validate(data)
        return parsed.corrected
    except (json.JSONDecodeError, ValidationError):
        stats.json_errors += 1
        return None


def parse_classifier_response(
    raw_text: str,
    *,
    categories: set[str],
    stats: ValidationStats,
) -> ClassifierOutputModel | None:
    try:
        data = json.loads(raw_text)
        parsed = ClassifierOutputModel.model_validate(data)
    except (json.JSONDecodeError, ValidationError):
        stats.json_errors += 1
        return None
    allowed = categories | {NO_ERROR}
    if parsed.category not in allowed:
        stats.category_errors += 1
        return None
    return parsed


def parse_type_classifier_response(
    raw_text: str,
    stats: ValidationStats,
) -> TypeClassifierOutputModel | None:
    try:
        data = json.loads(raw_text)
        parsed = TypeClassifierOutputModel.model_validate(data)
    except (json.JSONDecodeError, ValidationError):
        stats.json_errors += 1
        return None
    if parsed.type not in ERROR_TYPE_IDS:
        stats.category_errors += 1
        return None
    return parsed


def parse_veto_response(raw_text: str, stats: ValidationStats) -> VetoClassifierOutputModel | None:
    try:
        data = json.loads(raw_text)
        return VetoClassifierOutputModel.model_validate(data)
    except (json.JSONDecodeError, ValidationError):
        stats.json_errors += 1
        return None


def corrected_from_sentence_samples(samples: list[dict[str, Any]]) -> str | None:
    for blob in samples:
        if blob.get("corrected") is not None:
            return str(blob["corrected"])
    return None


def voted_edits_from_validated(
    validated_samples: list[list[PredictedEdit]],
    model: str,
) -> list[PredictedEdit]:
    min_votes = 2 if len(sample_specs_for_model(model)) >= 3 else 1
    return tier_from_samples(validated_samples, min_votes=min_votes, vote_by="pair")


def diff_edits_to_predicted(
    text: str,
    corrected: str,
    *,
    stats: ValidationStats,
) -> list[PredictedEdit]:
    if corrected == text:
        stats.unchanged_corrected += 1
        return []
    edits = derive_edits(text, corrected)
    out: list[PredictedEdit] = []
    for d in edits:
        if d.style:
            stats.style_dropped += 1
            continue
        out.append(
            PredictedEdit(
                start=d.start,
                end=d.end,
                original=d.original,
                replacement=d.replacement,
                category="",
                confidence=0.0,
            )
        )
    return out


def sample_specs_for_model(model: str) -> list[SampleSpec]:
    if model == DEFAULT_MODEL_PRIMARY:
        return [(0.0, 42), (0.5, 43), (0.5, 44)]
    return [(0.0, 42)]


@dataclass
class SentenceResult:
    row_id: str
    samples: list[dict[str, Any]] = field(default_factory=list)
    validated_samples: list[list[PredictedEdit]] = field(default_factory=list)
    merged: list[PredictedEdit] = field(default_factory=list)
    classifier_trace: list[dict[str, Any]] = field(default_factory=list)


def eval_sentence_json_edits(
    row: GecRow,
    model: str,
    categories: set[str],
    llm_fn: LlmFn,
    stats: ValidationStats,
) -> SentenceResult:
    prompt = f"{LEGACY_SYSTEM_PROMPT}\n\n{build_user_prompt(row.text)}"
    result = SentenceResult(row_id=row.id)

    for temp, seed in sample_specs_for_model(model):
        stats.total_llm_calls += 1
        t0 = time.perf_counter()
        raw = llm_fn(model, prompt, temp, seed)
        elapsed = time.perf_counter() - t0

        raw_edits = parse_llm_response(raw, categories=categories, stats=stats)
        validated = validate_edits_for_sentence(row.text, raw_edits, stats=stats)
        result.samples.append(
            {
                "temperature": temp,
                "seed": seed,
                "latency_s": elapsed,
                "raw_response": raw,
                "raw_edit_count": len(raw_edits),
                "valid_edit_count": len(validated),
            }
        )
        result.validated_samples.append(validated)

    min_votes = 2 if len(sample_specs_for_model(model)) >= 3 else 1
    result.merged = tier_from_samples(result.validated_samples, min_votes=min_votes)
    return result


def _classify_edits_v2(
    row: GecRow,
    corrected: str,
    edits: list[PredictedEdit],
    model: str,
    categories: set[str],
    llm_fn: LlmFn,
    stats: ValidationStats,
    result: SentenceResult,
    *,
    use_veto: bool = False,
) -> list[PredictedEdit]:
    classified: list[PredictedEdit] = []
    for edit in edits:
        diff = lookup_diff_edit_by_pair(
            row.text,
            corrected,
            edit.original,
            edit.replacement,
            start=edit.start,
            end=edit.end,
        )
        if diff is None or diff.style:
            continue
        prompt = build_classifier_v2_prompt(row.text, corrected, diff)
        stats.total_llm_calls += 1
        stats.classifier_calls += 1
        t0 = time.perf_counter()
        raw = llm_fn(model, prompt, 0.0, None)
        elapsed = time.perf_counter() - t0
        parsed = parse_type_classifier_response(raw, stats)
        trace: dict[str, Any] = {
            "edit": asdict(edit),
            "diff_op": diff.op,
            "latency_s": elapsed,
            "raw_response": raw,
        }
        if parsed is None:
            result.classifier_trace.append(trace)
            continue
        category = category_id_from_op_type(diff.op, parsed.type, categories)
        trace["parsed"] = {**parsed.model_dump(), "category": category}
        result.classifier_trace.append(trace)

        tier = edit.tier
        if dialect_guard_demote(row.text, edit):
            stats.dialect_demoted += 1
            tier = "suspected"

        if use_veto:
            vprompt = build_veto_prompt(row.text, diff)
            stats.total_llm_calls += 1
            stats.classifier_calls += 1
            vraw = llm_fn(model, vprompt, 0.0, None)
            vparsed = parse_veto_response(vraw, stats)
            trace["veto_raw"] = vraw
            if vparsed and vparsed.acceptable:
                stats.veto_dropped += 1
                continue

        classified.append(
            PredictedEdit(
                start=edit.start,
                end=edit.end,
                original=edit.original,
                replacement=edit.replacement,
                category=category,
                confidence=parsed.confidence,
                tier=tier,
            )
        )
    return classified


def _classify_edits(
    row: GecRow,
    edits: list[PredictedEdit],
    model: str,
    categories: set[str],
    llm_fn: LlmFn,
    stats: ValidationStats,
    result: SentenceResult,
) -> list[PredictedEdit]:
    classified: list[PredictedEdit] = []
    for edit in edits:
        if edit.category == NO_ERROR:
            continue
        prompt = build_classifier_prompt(row.text, DiffEdit(
            start=edit.start,
            end=edit.end,
            original=edit.original,
            replacement=edit.replacement,
            op="R",
        ))
        stats.total_llm_calls += 1
        stats.classifier_calls += 1
        t0 = time.perf_counter()
        raw = llm_fn(model, prompt, 0.0, None)
        elapsed = time.perf_counter() - t0
        parsed = parse_classifier_response(raw, categories=categories, stats=stats)
        trace = {
            "edit": asdict(edit),
            "latency_s": elapsed,
            "raw_response": raw,
        }
        if parsed is None:
            result.classifier_trace.append(trace)
            continue
        trace["parsed"] = parsed.model_dump()
        result.classifier_trace.append(trace)
        if parsed.category == NO_ERROR:
            stats.no_error_dropped += 1
            continue
        classified.append(
            PredictedEdit(
                start=edit.start,
                end=edit.end,
                original=edit.original,
                replacement=edit.replacement,
                category=parsed.category,
                confidence=parsed.confidence,
                tier=edit.tier,
            )
        )
    return classified


def eval_sentence_corrector(
    row: GecRow,
    model: str,
    categories: set[str],
    llm_fn: LlmFn,
    stats: ValidationStats,
    *,
    classifier_mode: ClassifierMode = "type_only",
    use_veto: bool = False,
) -> SentenceResult:
    result = SentenceResult(row_id=row.id)

    for temp, seed in sample_specs_for_model(model):
        prompt = build_corrector_prompt(row.text)
        stats.total_llm_calls += 1
        stats.corrector_calls += 1
        t0 = time.perf_counter()
        raw = llm_fn(model, prompt, temp, seed)
        elapsed = time.perf_counter() - t0
        corrected = parse_corrector_response(raw, stats)
        derived: list[PredictedEdit] = []
        if corrected is not None:
            derived = diff_edits_to_predicted(row.text, corrected, stats=stats)

        result.samples.append(
            {
                "stage": "corrector",
                "temperature": temp,
                "seed": seed,
                "latency_s": elapsed,
                "raw_response": raw,
                "corrected": corrected,
                "diff_edit_count": len(derived),
            }
        )
        result.validated_samples.append(derived)

    voted = voted_edits_from_validated(result.validated_samples, model)
    corrected_ref = corrected_from_sentence_samples(result.samples) or row.corrected
    if classifier_mode == "type_only":
        classified = _classify_edits_v2(
            row, corrected_ref, voted, model, categories, llm_fn, stats, result, use_veto=use_veto
        )
    else:
        classified = _classify_edits(row, voted, model, categories, llm_fn, stats, result)

    result.merged = [e for e in classified if e.tier == "confirmed" and e.category != NO_ERROR]
    suspected = [e for e in classified if e.tier == "suspected" and e.category != NO_ERROR]
    result.merged = result.merged + suspected
    return result


def eval_sentence_reuse_corrector(
    row: GecRow,
    cached: dict[str, Any],
    model: str,
    categories: set[str],
    llm_fn: LlmFn,
    stats: ValidationStats,
    *,
    use_veto: bool = False,
) -> SentenceResult:
    """Reuse corrector samples from a T-007c checkpoint; run classifier only."""
    result = SentenceResult(row_id=row.id)
    result.samples = list(cached.get("samples", []))
    result.validated_samples = [
        [PredictedEdit(**e) for e in sample] for sample in cached.get("validated_samples", [])
    ]
    voted = voted_edits_from_validated(result.validated_samples, model)
    corrected_ref = corrected_from_sentence_samples(result.samples) or row.corrected
    classified = _classify_edits_v2(
        row, corrected_ref, voted, model, categories, llm_fn, stats, result, use_veto=use_veto
    )
    result.merged = [e for e in classified if e.tier == "confirmed" and e.category != NO_ERROR]
    suspected = [e for e in classified if e.tier == "suspected" and e.category != NO_ERROR]
    result.merged = result.merged + suspected
    return result


def eval_sentence(
    row: GecRow,
    model: str,
    categories: set[str],
    llm_fn: LlmFn,
    stats: ValidationStats,
    *,
    pipeline: PipelineMode,
    classifier_mode: ClassifierMode = "type_only",
    use_veto: bool = False,
) -> SentenceResult:
    if pipeline == "json_edits":
        return eval_sentence_json_edits(row, model, categories, llm_fn, stats)
    return eval_sentence_corrector(
        row, model, categories, llm_fn, stats,
        classifier_mode=classifier_mode, use_veto=use_veto,
    )


def invalid_output_rate(stats: ValidationStats, *, pipeline: PipelineMode) -> dict[str, Any]:
    calls = stats.total_llm_calls or 1
    out: dict[str, Any] = {
        "json_errors": stats.json_errors,
        "schema_errors": stats.schema_errors,
        "total_llm_calls": stats.total_llm_calls,
        "json_error_rate": stats.json_errors / calls,
        "schema_error_rate": stats.schema_errors / calls,
    }
    if pipeline == "json_edits":
        out.update(
            {
                "offset_errors": stats.offset_errors,
                "category_errors": stats.category_errors,
                "offset_error_rate_per_raw_edit": (
                    stats.offset_errors / stats.total_raw_edits if stats.total_raw_edits else 0.0
                ),
            }
        )
    else:
        out.update(
            {
                "corrector_calls": stats.corrector_calls,
                "classifier_calls": stats.classifier_calls,
                "no_error_dropped": stats.no_error_dropped,
                "veto_dropped": stats.veto_dropped,
                "dialect_demoted": stats.dialect_demoted,
                "style_dropped": stats.style_dropped,
                "unchanged_corrected": stats.unchanged_corrected,
                "category_errors": stats.category_errors,
            }
        )
    return out


def confidence_sweep(
    rows: list[GecRow],
    merged_by_id: dict[str, list[PredictedEdit]],
    pass1_by_id: dict[str, list[PredictedEdit]],
    thresholds: tuple[float, ...] = (0.5, 0.7, 0.9),
) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for th in thresholds:
        filtered: dict[str, list[PredictedEdit]] = {}
        for row in rows:
            pass1 = pass1_by_id.get(row.id, [])
            filtered[row.id] = filter_by_confidence(pass1, th)
        out[str(th)] = aggregate_metrics(rows, filtered)["sentence_all_tiers"]
    return out


def _checkpoint_for_model(base: Path, model: str) -> Path:
    slug = model.replace(":", "_").replace("/", "-")
    return base.parent / f"{base.stem}-{slug}.json"


def load_checkpoint(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def save_checkpoint(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def merged_to_predictions(sentences: dict[str, SentenceResult]) -> dict[str, list[PredictedEdit]]:
    return {rid: sr.merged for rid, sr in sentences.items()}


def rebuild_predictions_from_checkpoint_blob(
    row: GecRow,
    blob: dict[str, Any],
    model: str,
    stats: ValidationStats,
) -> list[PredictedEdit]:
    """
  Re-apply dialect guard post-process only (classifier outputs from checkpoint).
  Guard runs after classification in _classify_edits_v2; tiers come from corrector voting.
    """
    validated_samples = [
        [PredictedEdit(**e) for e in sample]
        for sample in blob.get("validated_samples", [])
    ]
    voted = voted_edits_from_validated(validated_samples, model)
    vote_tier: dict[tuple[int, int, str, str], str] = {}
    for edit in voted:
        key = (
            edit.start,
            edit.end,
            *canonical_pair_key(edit.original, edit.replacement),
        )
        vote_tier[key] = edit.tier

    classified: list[PredictedEdit] = []
    for trace in blob.get("classifier_trace", []):
        if "parsed" not in trace:
            continue
        ed = trace["edit"]
        pair = canonical_pair_key(ed["original"], ed["replacement"])
        key = (ed["start"], ed["end"], pair[0], pair[1])
        tier: GecTier = vote_tier.get(key, ed.get("tier", "suspected"))  # type: ignore[assignment]
        pred = PredictedEdit(
            start=ed["start"],
            end=ed["end"],
            original=ed["original"],
            replacement=ed["replacement"],
            category=trace["parsed"]["category"],
            confidence=float(trace["parsed"].get("confidence", 0.0)),
            tier=tier,
        )
        if dialect_guard_demote(row.text, pred):
            stats.dialect_demoted += 1
            tier = "suspected"
        classified.append(
            PredictedEdit(
                start=pred.start,
                end=pred.end,
                original=pred.original,
                replacement=pred.replacement,
                category=pred.category,
                confidence=pred.confidence,
                tier=tier,
            )
        )
    return classified


def sentences_from_t007d_checkpoint(
    checkpoint: dict[str, Any],
    rows: list[GecRow],
    model: str,
) -> tuple[dict[str, SentenceResult], ValidationStats]:
    rows_by_id = {r.id: r for r in rows}
    stats = ValidationStats()
    sentences: dict[str, SentenceResult] = {}
    for rid, blob in checkpoint.get("sentences", {}).items():
        row = rows_by_id.get(rid)
        if row is None:
            continue
        sr = SentenceResult(row_id=rid)
        sr.samples = blob.get("samples", [])
        sr.validated_samples = [
            [PredictedEdit(**e) for e in sample]
            for sample in blob.get("validated_samples", [])
        ]
        sr.classifier_trace = blob.get("classifier_trace", [])
        sr.merged = rebuild_predictions_from_checkpoint_blob(row, blob, model, stats)
        sentences[rid] = sr
    return sentences, stats


def run_recompute_t007e(
    *,
    checkpoint_base: Path,
    models: list[str] | None = None,
    report_note: str = "T-007f offline recompute; zero-width overlap + encoding reclass; no LLM",
    report_dir: Path | None = None,
) -> Path:
    """Rebuild metrics from T-007d checkpoints (T-007f metrics; read-only)."""
    rows = load_rows(DEFAULT_JSONL)
    model_list = models or [DEFAULT_MODEL_PRIMARY, DEFAULT_MODEL_SECONDARY]
    mem = system_memory_snapshot()
    la = load_average()
    host_ctx = {
        "load_avg_1m": la[0],
        "mem_available_mb": mem.available_mb,
        "swap_used_mb": mem.swap_used_mb,
    }
    gold_encoding = gold_hand_span_mismatch_analysis(rows)
    legs: list[dict[str, Any]] = []
    for model in model_list:
        ckpt_path = _checkpoint_for_model(checkpoint_base, model)
        checkpoint = load_checkpoint(ckpt_path)
        if checkpoint.get("model") != model:
            msg = f"{ckpt_path}: model {checkpoint.get('model')!r} != {model!r}"
            raise ValueError(msg)
        sentences, stats = sentences_from_t007d_checkpoint(checkpoint, rows, model)
        leg = build_leg_report(
            model,
            rows,
            sentences,
            stats,
            wall_s=0.0,
            host_ctx=host_ctx,
            pipeline="corrector",
            classifier_mode="type_only",
        )
        leg["recompute"] = {
            "source_checkpoint": str(ckpt_path),
            "dialect_allowlist_phrases": list(DIALECT_ACCEPTABLE_PHRASES),
            "dialect_demotions": stats.dialect_demoted,
            "llm_calls": 0,
        }
        leg["t007d_baseline"] = T007D_BASELINES.get(model)
        leg["gold_span_mismatch_analysis"] = gold_encoding
        legs.append(leg)

    spike = SpikeReport(
        spike_id=SPIKE_ID,
        created_at=datetime.now(UTC).isoformat(),
        host=host_info(),
        results=legs,
        notes=report_note,
        system_memory={
            "available_mb_start": mem.available_mb,
            "swap_used_mb_start": mem.swap_used_mb,
        },
    )
    return write_report(spike, dir=report_dir)


def pass1_predictions(sentences: dict[str, SentenceResult]) -> dict[str, list[PredictedEdit]]:
    out: dict[str, list[PredictedEdit]] = {}
    for rid, sr in sentences.items():
        if sr.validated_samples:
            out[rid] = sr.validated_samples[0]
        else:
            out[rid] = []
    return out


def corrector_only_predictions(
    sentences: dict[str, SentenceResult],
    model: str,
) -> dict[str, list[PredictedEdit]]:
    """Voted diff edits before classifier (corrector ceiling)."""
    out: dict[str, list[PredictedEdit]] = {}
    for rid, sr in sentences.items():
        if not sr.validated_samples:
            out[rid] = []
            continue
        voted = voted_edits_from_validated(sr.validated_samples, model)
        out[rid] = [
            PredictedEdit(
                start=e.start,
                end=e.end,
                original=e.original,
                replacement=e.replacement,
                category="R:OTHER",
                confidence=1.0,
                tier=e.tier,
            )
            for e in voted
        ]
    return out


def run_leg_reuse(
    *,
    model: str,
    rows: list[GecRow],
    categories: set[str],
    llm_fn: LlmFn,
    checkpoint_path: Path,
    corrector_source: Path,
    resume: bool,
    use_veto: bool,
) -> tuple[dict[str, SentenceResult], ValidationStats, float]:
    src = load_checkpoint(corrector_source)
    if src.get("model") != model:
        msg = f"reuse checkpoint model {src.get('model')!r} != leg model {model!r}"
        raise ValueError(msg)
    src_sentences = src.get("sentences", {})

    ckpt = load_checkpoint(checkpoint_path) if resume else {}
    if ckpt.get("model") != model:
        ckpt = {
            "model": model,
            "pipeline": "corrector",
            "classifier": "type_only",
            "reuse_source": str(corrector_source),
            "sentences": {},
        }

    sentences: dict[str, SentenceResult] = {}
    for rid, blob in ckpt.get("sentences", {}).items():
        sr = SentenceResult(row_id=rid)
        sr.samples = blob.get("samples", [])
        sr.validated_samples = [
            [PredictedEdit(**e) for e in sample] for sample in blob.get("validated_samples", [])
        ]
        sr.merged = [PredictedEdit(**e) for e in blob.get("merged", [])]
        sr.classifier_trace = blob.get("classifier_trace", [])
        sentences[rid] = sr

    stats = ValidationStats()
    wall_start = time.perf_counter()
    completed = set(ckpt.get("sentences", {}))

    for row in rows:
        if row.id in completed:
            continue
        cached = src_sentences.get(row.id)
        if cached is None:
            continue
        sr = eval_sentence_reuse_corrector(
            row, cached, model, categories, llm_fn, stats, use_veto=use_veto,
        )
        sentences[row.id] = sr
        ckpt["sentences"][row.id] = {
            "samples": sr.samples,
            "validated_samples": [
                [asdict(e) for e in sample] for sample in sr.validated_samples
            ],
            "merged": [asdict(e) for e in sr.merged],
            "classifier_trace": sr.classifier_trace,
        }
        save_checkpoint(checkpoint_path, ckpt)

    wall_s = time.perf_counter() - wall_start
    return sentences, stats, wall_s


def run_leg(
    *,
    model: str,
    rows: list[GecRow],
    categories: set[str],
    llm_fn: LlmFn,
    checkpoint_path: Path,
    resume: bool,
    pipeline: PipelineMode,
    classifier_mode: ClassifierMode = "type_only",
    use_veto: bool = False,
) -> tuple[dict[str, SentenceResult], ValidationStats, float]:
    ckpt = load_checkpoint(checkpoint_path) if resume else {}
    if ckpt.get("model") != model:
        ckpt = {"model": model, "pipeline": pipeline, "sentences": {}}

    sentences: dict[str, SentenceResult] = {}
    for rid, blob in ckpt.get("sentences", {}).items():
        sr = SentenceResult(row_id=rid)
        sr.samples = blob.get("samples", [])
        sr.validated_samples = [
            [PredictedEdit(**e) for e in sample] for sample in blob.get("validated_samples", [])
        ]
        sr.merged = [PredictedEdit(**e) for e in blob.get("merged", [])]
        sr.classifier_trace = blob.get("classifier_trace", [])
        sentences[rid] = sr

    stats = ValidationStats()
    wall_start = time.perf_counter()
    completed = set(ckpt.get("sentences", {}))

    for row in rows:
        if row.id in completed:
            continue
        sr = eval_sentence(
            row,
            model,
            categories,
            llm_fn,
            stats,
            pipeline=pipeline,
            classifier_mode=classifier_mode,
            use_veto=use_veto,
        )
        sentences[row.id] = sr
        ckpt["sentences"][row.id] = {
            "samples": sr.samples,
            "validated_samples": [
                [asdict(e) for e in sample] for sample in sr.validated_samples
            ],
            "merged": [asdict(e) for e in sr.merged],
            "classifier_trace": sr.classifier_trace,
        }
        ckpt["model"] = model
        ckpt["pipeline"] = pipeline
        save_checkpoint(checkpoint_path, ckpt)

    wall_s = time.perf_counter() - wall_start
    return sentences, stats, wall_s


def make_ollama_llm_fn(
    client: OllamaClient,
    categories: set[str],
    pipeline: PipelineMode,
    *,
    classifier_mode: ClassifierMode = "type_only",
) -> LlmFn:
    legacy_schema = gec_json_schema(sorted(categories))
    corr_schema = corrector_json_schema()
    class_schema = classifier_json_schema(sorted(categories))
    type_schema = type_classifier_json_schema()
    veto_schema = veto_classifier_json_schema()

    def _fn(model: str, prompt: str, temperature: float, seed: int | None) -> str:
        if pipeline == "corrector":
            if "acceptable (true/false)" in prompt:
                schema = veto_schema
            elif CLASSIFIER_V2_MARKER in prompt or (
                classifier_mode == "type_only" and "Original sentence:" in prompt
            ):
                schema = type_schema
            elif "Edit:" in prompt and "chars " in prompt:
                schema = class_schema
            else:
                schema = corr_schema
        else:
            schema = legacy_schema

        parts: list[str] = []
        for delta, _chunk in client.iter_generate_chunks(
            model,
            prompt,
            temperature=temperature,
            seed=seed,
            think=False,
            num_predict=512,
            json_schema=schema,
        ):
            parts.append(delta)
        return "".join(parts)

    return _fn


T007D_BASELINES: dict[str, dict[str, float | int | None]] = {
    "qwen3:4b-instruct": {
        "sentence_confirmed_precision": 0.962,
        "sentence_confirmed_recall": 0.51,
        "edit_strict_confirmed_precision": 0.804,
        "edit_strict_confirmed_recall": 0.41,
        "category_confirmed_accuracy": 0.78,
        "false_positive_rate_correct": 0.0,
        "false_positive_rate_acceptable": 0.10,
        "dialect_demoted": 34,
    },
    "qwen3:1.7b": {
        "sentence_confirmed_precision": 1.0,
        "sentence_confirmed_recall": 0.29,
        "edit_strict_confirmed_precision": 0.828,
        "edit_strict_confirmed_recall": 0.24,
        "category_confirmed_accuracy": 0.458,
        "false_positive_rate_correct": 0.0,
        "false_positive_rate_acceptable": 0.0,
        "dialect_demoted": None,
    },
}

T007_BASELINES: dict[str, dict[str, Any]] = {
    "T-007b": {
        "qwen3:4b-instruct": {
            "sentence_confirmed_precision": 0.937,
            "sentence_confirmed_recall": 0.89,
            "edit_strict_confirmed_precision": 0.10,
            "edit_strict_confirmed_recall": 0.12,
            "category_confirmed_accuracy": 0.0,
            "false_positive_rate_correct": 0.0,
            "false_positive_rate_acceptable": 0.30,
        },
        "qwen3:1.7b": {
            "sentence_confirmed_recall": 0.0,
            "false_positive_rate_correct": 0.0,
            "false_positive_rate_acceptable": 0.0,
        },
    },
    "T-007c": {
        "qwen3:4b-instruct": {
            "sentence_confirmed_precision": 1.0,
            "sentence_confirmed_recall": 0.17,
            "edit_strict_confirmed_precision": 1.0,
            "edit_strict_confirmed_recall": 0.17,
            "category_confirmed_accuracy": 0.0588,
            "false_positive_rate_correct": 0.0,
            "false_positive_rate_acceptable": 0.0,
            "corrector_only_sentence_recall": 0.85,
        },
        "qwen3:1.7b": {
            "sentence_confirmed_recall": 0.0,
            "edit_strict_confirmed_recall": 0.0,
            "false_positive_rate_correct": 0.0,
            "false_positive_rate_acceptable": 0.0,
        },
    },
}


def build_leg_report(
    model: str,
    rows: list[GecRow],
    sentences: dict[str, SentenceResult],
    stats: ValidationStats,
    wall_s: float,
    *,
    host_ctx: dict[str, Any],
    pipeline: PipelineMode,
    classifier_mode: ClassifierMode = "type_only",
    t007b_baseline: dict[str, Any] | None = None,
) -> dict[str, Any]:
    preds = merged_to_predictions(sentences)
    pass1 = pass1_predictions(sentences)
    metrics = aggregate_metrics(rows, preds, canonical_gold=(pipeline == "corrector"))
    confirmed_preds = {
        rid: [e for e in edits if e.tier == "confirmed"]
        for rid, edits in preds.items()
    }
    corrector_preds = corrector_only_predictions(sentences, model)
    corrector_metrics = aggregate_metrics(rows, corrector_preds, canonical_gold=True)
    conf_pairs = category_confusion_pairs(rows, confirmed_preds, canonical_gold=True)
    cat_acc = metrics.get("category_confirmed_tier", {}).get("accuracy")
    return {
        "model": model,
        "pipeline": pipeline,
        "classifier_mode": classifier_mode,
        "sample_specs": sample_specs_for_model(model),
        "wall_clock_s": wall_s,
        "host_context": host_ctx,
        "metrics": metrics,
        "corrector_only_metrics": corrector_metrics,
        "t007_comparison": {
            "T-007b": T007_BASELINES["T-007b"].get(model),
            "T-007c": T007_BASELINES["T-007c"].get(model),
        },
        "t007b_sentence_baseline": t007b_baseline,
        "invalid_output": invalid_output_rate(stats, pipeline=pipeline),
        "confidence_threshold_sweep_pass1": confidence_sweep(rows, preds, pass1),
        "error_analysis": {
            "false_positives_correct_acceptable": false_positive_analysis(rows, preds),
            "confirmed_tier_false_positives": confirmed_tier_false_positives(rows, confirmed_preds),
            "top_confirmed_false_positive_edits": top_confirmed_false_positive_edits(
                rows, confirmed_preds, limit=10
            ),
            "top_missed_gold_edits": missed_edits_by_category(rows, preds, limit=10),
            "suspected_gold_label_errors": suspect_gold_label_mismatches(rows, limit=10),
            "category_confusion_pairs": conf_pairs if cat_acc is not None and cat_acc < 0.6 else [],
        },
    }


def run_eval(
    *,
    models: list[str],
    limit: int | None,
    checkpoint_path: Path,
    resume: bool,
    llm_fn: LlmFn | None,
    fake_responses: dict[str, str] | None = None,
    pipeline: PipelineMode = "corrector",
    classifier_mode: ClassifierMode = "type_only",
    reuse_corrector_checkpoint: Path | None = None,
    use_veto: bool = False,
    report_dir: Path | None = None,
) -> Path:
    taxonomy = load_taxonomy(DEFAULT_TAXONOMY)
    categories = set(taxonomy.categories)
    rows = load_rows(DEFAULT_JSONL)
    if limit is not None:
        rows = rows[:limit]

    mem = system_memory_snapshot()
    la = load_average()
    host_ctx = {
        "load_avg_1m": la[0],
        "mem_available_mb": mem.available_mb,
        "swap_used_mb": mem.swap_used_mb,
    }

    t007b_baseline: dict[str, Any] = {
        "qwen3:4b-instruct": {
            "sentence_confirmed_precision": 0.937,
            "sentence_confirmed_recall": 0.90,
        },
        "note": "T-007b row; edit metrics invalid",
    }

    legs: list[dict[str, Any]] = []

    if llm_fn is None and fake_responses is None:
        with OllamaClient() as client:
            for model in models:
                client.unload_all_except(model)
                fn = make_ollama_llm_fn(
                    client, categories, pipeline, classifier_mode=classifier_mode,
                )
                leg_ckpt = _checkpoint_for_model(checkpoint_path, model)
                if reuse_corrector_checkpoint is not None:
                    src_ckpt = _checkpoint_for_model(reuse_corrector_checkpoint, model)
                    sentences, stats, wall_s = run_leg_reuse(
                        model=model,
                        rows=rows,
                        categories=categories,
                        llm_fn=fn,
                        checkpoint_path=leg_ckpt,
                        corrector_source=src_ckpt,
                        resume=resume,
                        use_veto=use_veto,
                    )
                else:
                    sentences, stats, wall_s = run_leg(
                        model=model,
                        rows=rows,
                        categories=categories,
                        llm_fn=fn,
                        checkpoint_path=leg_ckpt,
                        resume=resume,
                        pipeline=pipeline,
                        classifier_mode=classifier_mode,
                        use_veto=use_veto,
                    )
                legs.append(
                    build_leg_report(
                        model,
                        rows,
                        sentences,
                        stats,
                        wall_s,
                        host_ctx=host_ctx,
                        pipeline=pipeline,
                        classifier_mode=classifier_mode,
                        t007b_baseline=(
                            t007b_baseline.get(model)
                            if isinstance(t007b_baseline.get(model), dict)
                            else None
                        ),
                    )
                )
                if model != models[-1]:
                    client.unload(model)
            for model in models:
                client.unload(model)
    else:
        if fake_responses is not None:

            def fake_fn(model: str, prompt: str, temperature: float, seed: int | None) -> str:
                for row in rows:
                    if row.text in prompt or (
                        "Original sentence:" in prompt and row.text in prompt
                    ):
                        if pipeline == "corrector":
                            if "acceptable (true/false)" in prompt:
                                return fake_responses.get(
                                    f"veto:{row.id}",
                                    json.dumps({"acceptable": False, "confidence": 0.9}),
                                )
                            if CLASSIFIER_V2_MARKER in prompt or (
                                classifier_mode == "type_only" and "Original sentence:" in prompt
                            ):
                                key = f"classify:{row.id}"
                                if key in fake_responses:
                                    return fake_responses[key]
                                from spikes.gec_diff import strip_op_from_category

                                cat = row.edits[0].category if row.edits else "R:OTHER"
                                _op, typ = strip_op_from_category(cat)
                                return json.dumps({"type": typ, "confidence": 0.9})
                            if "Edit:" in prompt:
                                key = f"classify:{row.id}:{prompt.count('Edit:')}"
                                if key in fake_responses:
                                    return fake_responses[key]
                                return fake_responses.get(
                                    f"classify:{row.id}",
                                    json.dumps(
                                        {
                                            "category": (
                                                row.edits[0].category if row.edits else NO_ERROR
                                            ),
                                            "confidence": 0.9,
                                        }
                                    ),
                                )
                            key = f"{row.id}:{temperature}:{seed}"
                            if key in fake_responses:
                                return fake_responses[key]
                            if row.id in fake_responses:
                                return fake_responses[row.id]
                        else:
                            key = f"{row.id}:{temperature}:{seed}"
                            if key in fake_responses:
                                return fake_responses[key]
                            if row.id in fake_responses:
                                return fake_responses[row.id]
                return fake_responses.get("_default", '{"corrected": ""}')

            llm_fn = fake_fn

        for model in models:
            leg_ckpt = _checkpoint_for_model(checkpoint_path, model)
            if reuse_corrector_checkpoint is not None:
                src_ckpt = _checkpoint_for_model(reuse_corrector_checkpoint, model)
                sentences, stats, wall_s = run_leg_reuse(
                    model=model,
                    rows=rows,
                    categories=categories,
                    llm_fn=llm_fn,
                    checkpoint_path=leg_ckpt,
                    corrector_source=src_ckpt,
                    resume=False,
                    use_veto=use_veto,
                )
            else:
                sentences, stats, wall_s = run_leg(
                    model=model,
                    rows=rows,
                    categories=categories,
                    llm_fn=llm_fn,
                    checkpoint_path=leg_ckpt,
                    resume=False,
                    pipeline=pipeline,
                    classifier_mode=classifier_mode,
                    use_veto=use_veto,
                )
            legs.append(
                build_leg_report(
                    model,
                    rows,
                    sentences,
                    stats,
                    wall_s,
                    host_ctx=host_ctx,
                    pipeline=pipeline,
                    classifier_mode=classifier_mode,
                    t007b_baseline=(
                        t007b_baseline.get(model)
                        if isinstance(t007b_baseline.get(model), dict)
                        else None
                    ),
                )
            )

    if pipeline == "corrector" and classifier_mode == "type_only":
        note = (
            "T-007d type-only classifier; op from diff; "
            "confirmed = >=2/3 corrector samples + classified"
        )
    elif pipeline == "corrector":
        note = (
            "T-007c corrector+classifier; confirmed = >=2/3 samples, "
            "classified, not style/no_error"
        )
    else:
        note = "T-007b LLM-only JSON-edit baseline"
    spike = SpikeReport(
        spike_id=SPIKE_ID,
        created_at=datetime.now(UTC).isoformat(),
        host=host_info(),
        results=legs,
        notes=note,
        system_memory={
            "available_mb_start": mem.available_mb,
            "swap_used_mb_start": mem.swap_used_mb,
        },
    )
    return write_report(spike, dir=report_dir)


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="S3 GEC eval on gold_gec.jsonl")
    parser.add_argument("--limit", type=int, default=None, help="Evaluate first N rows only")
    parser.add_argument(
        "--models",
        nargs="+",
        default=[DEFAULT_MODEL_PRIMARY, DEFAULT_MODEL_SECONDARY],
        help="Models to evaluate (one resident at a time)",
    )
    parser.add_argument(
        "--checkpoint",
        type=Path,
        default=DEFAULT_CHECKPOINT,
        help="Resumable checkpoint JSON path",
    )
    parser.add_argument("--no-resume", action="store_true", help="Ignore existing checkpoint")
    parser.add_argument(
        "--leg",
        choices=("primary", "secondary", "both"),
        default="both",
        help="Which model leg(s) to run",
    )
    parser.add_argument(
        "--pipeline",
        choices=("corrector", "json_edits"),
        default="corrector",
        help="T-007c corrector (default) or T-007b json_edits",
    )
    parser.add_argument(
        "--classifier",
        choices=("type_only", "legacy"),
        default="type_only",
        help="T-007d type-only classifier (default) or T-007c legacy",
    )
    parser.add_argument(
        "--reuse-corrector-checkpoint",
        type=Path,
        default=None,
        help="T-007c checkpoint base path (per-model suffix added); classifier-only rerun",
    )
    parser.add_argument(
        "--veto",
        action="store_true",
        help="Optional acceptable-English veto (extra LLM call per edit)",
    )
    parser.add_argument(
        "--recompute-t007d",
        type=Path,
        default=None,
        metavar="CHECKPOINT_BASE",
        help="Offline T-007e: rebuild report from T-007d checkpoint(s); no LLM",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    models: list[str]
    if args.leg == "primary":
        models = [DEFAULT_MODEL_PRIMARY]
    elif args.leg == "secondary":
        models = [DEFAULT_MODEL_SECONDARY]
    else:
        models = list(args.models)

    try:
        if args.recompute_t007d is not None:
            path = run_recompute_t007e(checkpoint_base=args.recompute_t007d, models=models)
            print(path)
            return 0
        ckpt = args.checkpoint
        if (
            args.reuse_corrector_checkpoint is not None
            and ckpt == DEFAULT_CHECKPOINT
        ):
            ckpt = DEFAULT_T007D_CHECKPOINT
        path = run_eval(
            models=models,
            limit=args.limit,
            checkpoint_path=ckpt,
            resume=not args.no_resume,
            llm_fn=None,
            fake_responses=None,
            pipeline=args.pipeline,
            classifier_mode=args.classifier,
            reuse_corrector_checkpoint=args.reuse_corrector_checkpoint,
            use_veto=args.veto,
        )
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
