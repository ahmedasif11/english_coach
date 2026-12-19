"""Item content guards G1–G5, practice queues, and personal error-spot items (doc 10 §11.2)."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.core.errors import NotFound
from backend.storage.models import Observation, Review

STAGE_10B_GUARD_PROMPT_VERSION = "stage_10b.v1"

GuardId = Literal["G1", "G2", "G3", "G4", "G5"]

_CONTRACTIONS: dict[str, str] = {
    "i'm": "i am",
    "you're": "you are",
    "he's": "he is",
    "she's": "she is",
    "it's": "it is",
    "we're": "we are",
    "they're": "they are",
    "i've": "i have",
    "you've": "you have",
    "we've": "we have",
    "they've": "they have",
    "i'd": "i would",
    "you'd": "you would",
    "he'd": "he would",
    "she'd": "she would",
    "we'd": "we would",
    "they'd": "they would",
    "i'll": "i will",
    "you'll": "you will",
    "he'll": "he will",
    "she'll": "she will",
    "we'll": "we will",
    "they'll": "they will",
    "don't": "do not",
    "doesn't": "does not",
    "didn't": "did not",
    "can't": "cannot",
    "won't": "will not",
    "isn't": "is not",
    "aren't": "are not",
    "wasn't": "was not",
    "weren't": "were not",
    "haven't": "have not",
    "hasn't": "has not",
    "hadn't": "had not",
    "wouldn't": "would not",
    "shouldn't": "should not",
    "couldn't": "could not",
    "let's": "let us",
}

_TYPE_SCAFFOLD: dict[str, str] = {
    "choose": "S3",
    "error_spot": "S3",
    "fill": "S2",
    "transform": "S2",
    "speak_guided": "S2",
    "speak_free": "S1",
}


@dataclass(frozen=True, slots=True)
class ItemValidationIssue:
    item_id: str
    guard: GuardId
    message: str


def normalize_item_text(text: str) -> str:
    """Lowercase, strip punctuation, expand contractions (doc 10 §11.3)."""
    lowered = text.lower()
    cleaned = re.sub(r"[^\w\s']", " ", lowered)
    tokens = cleaned.split()
    out: list[str] = []
    for tok in tokens:
        if tok in _CONTRACTIONS:
            out.extend(_CONTRACTIONS[tok].split())
            continue
        out.append(tok)
    return " ".join(out)


def _card_version_str(card: dict[str, Any]) -> str:
    return str(card.get("card_version", ""))


def _parse_guard_json(raw: Any) -> dict[str, Any] | None:
    if raw is None:
        return None
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return None
        return parsed if isinstance(parsed, dict) else None
    return None


def _error_categories(card: dict[str, Any]) -> set[str]:
    detector = card.get("detector") or {}
    cats = detector.get("error_categories") or []
    return {str(c) for c in cats}


def _difficulty_range(card: dict[str, Any]) -> tuple[int, int] | None:
    dr = card.get("difficulty_range")
    if not isinstance(dr, (list, tuple)) or len(dr) != 2:
        return None
    try:
        return int(dr[0]), int(dr[1])
    except (TypeError, ValueError):
        return None


def _keyed_choose_answers(item: dict[str, Any]) -> list[str]:
    options = item.get("options") or []
    return [str(o["text"]) for o in options if isinstance(o, dict) and o.get("keyed")]


def _answer_strings_for_leakage(item: dict[str, Any]) -> list[str]:
    item_type = str(item.get("type", ""))
    if item_type == "choose":
        return _keyed_choose_answers(item)
    if item_type in ("fill", "transform"):
        accepted = item.get("accepted_answers") or []
        return [str(a) for a in accepted]
    if item_type == "error_spot":
        cs = item.get("correct_sentence")
        return [str(cs)] if cs is not None else []
    if item_type in ("speak_guided", "speak_free"):
        cs = item.get("correct_sentence")
        return [str(cs)] if cs is not None else []
    return []


def _check_g1(item: dict[str, Any]) -> ItemValidationIssue | None:
    item_id = str(item.get("id", "?"))
    item_type = str(item.get("type", ""))
    if item_type == "choose":
        options = item.get("options") or []
        keyed = [o for o in options if isinstance(o, dict) and o.get("keyed")]
        if len(keyed) != 1:
            return ItemValidationIssue(
                item_id,
                "G1",
                f"choose item must have exactly one keyed option, found {len(keyed)}",
            )
        return None
    if item_type in ("fill", "transform"):
        accepted = [str(a) for a in (item.get("accepted_answers") or [])]
        distractors = [str(d) for d in (item.get("distractors") or [])]
        norm_d = {normalize_item_text(d) for d in distractors}
        for ans in accepted:
            if normalize_item_text(ans) in norm_d:
                return ItemValidationIssue(
                    item_id,
                    "G1",
                    "accepted answer matches a distractor after normalisation",
                )
        return None
    return None


def _check_g2(item: dict[str, Any], card: dict[str, Any]) -> ItemValidationIssue | None:
    item_id = str(item.get("id", "?"))
    guard = _parse_guard_json(item.get("guard_json"))
    expected_cv = _card_version_str(card)
    if guard is None:
        return ItemValidationIssue(item_id, "G2", "missing or invalid guard_json")
    if str(guard.get("card_version", "")) != expected_cv:
        return ItemValidationIssue(item_id, "G2", "guard_json card_version does not match card")
    if guard.get("edit_count") != 0:
        return ItemValidationIssue(item_id, "G2", "guard_json edit_count must be 0")
    if not guard.get("model"):
        return ItemValidationIssue(item_id, "G2", "guard_json must name model")
    if not guard.get("prompt_version"):
        return ItemValidationIssue(item_id, "G2", "guard_json must name prompt_version")
    return None


def _check_g3(item: dict[str, Any], card: dict[str, Any]) -> ItemValidationIssue | None:
    item_id = str(item.get("id", "?"))
    incorrect = item.get("incorrect_sentence")
    if incorrect is None or (isinstance(incorrect, str) and not incorrect.strip()):
        return None
    category = item.get("error_category")
    if not category:
        return ItemValidationIssue(
            item_id,
            "G3",
            "incorrect_sentence present but error_category missing",
        )
    allowed = _error_categories(card)
    if str(category) not in allowed:
        return ItemValidationIssue(
            item_id,
            "G3",
            f"error_category {category!r} not in card detector.error_categories",
        )
    return None


def _check_g4(item: dict[str, Any]) -> ItemValidationIssue | None:
    item_id = str(item.get("id", "?"))
    prompt = normalize_item_text(str(item.get("prompt") or ""))
    instructions = normalize_item_text(str(item.get("instructions") or ""))
    hint = normalize_item_text(str(item.get("hint") or ""))
    for answer in _answer_strings_for_leakage(item):
        norm_ans = normalize_item_text(answer)
        if not norm_ans:
            continue
        for field_name, field_text in (
            ("prompt", prompt),
            ("instructions", instructions),
            ("hint", hint),
        ):
            if norm_ans in field_text:
                return ItemValidationIssue(
                    item_id,
                    "G4",
                    f"answer leaks into {field_name} after normalisation",
                )
    return None


def _check_g5(item: dict[str, Any], card: dict[str, Any]) -> ItemValidationIssue | None:
    item_id = str(item.get("id", "?"))
    item_type = str(item.get("type", ""))
    scaffold = str(item.get("scaffold", ""))
    expected_scaffold = _TYPE_SCAFFOLD.get(item_type)
    if expected_scaffold is None:
        return ItemValidationIssue(item_id, "G5", f"unknown item type {item_type!r}")
    if scaffold != expected_scaffold:
        return ItemValidationIssue(
            item_id,
            "G5",
            f"type {item_type} requires scaffold {expected_scaffold}, got {scaffold}",
        )
    dr = _difficulty_range(card)
    if dr is None:
        return ItemValidationIssue(item_id, "G5", "card difficulty_range missing or invalid")
    lo, hi = dr
    try:
        diff = int(item.get("difficulty"))
    except (TypeError, ValueError):
        return ItemValidationIssue(item_id, "G5", "item difficulty must be an int")
    if diff < lo or diff > hi:
        return ItemValidationIssue(
            item_id,
            "G5",
            f"difficulty {diff} outside card range [{lo}, {hi}]",
        )
    return None


def validate_item_guards(item: dict[str, Any], card: dict[str, Any]) -> list[ItemValidationIssue]:
    """Return all guard failures for one seed item (empty ⇒ servable)."""
    issues: list[ItemValidationIssue] = []
    for check in (_check_g1,):
        issue = check(item)
        if issue:
            issues.append(issue)
    issue = _check_g2(item, card)
    if issue:
        issues.append(issue)
    issue = _check_g3(item, card)
    if issue:
        issues.append(issue)
    issue = _check_g4(item)
    if issue:
        issues.append(issue)
    issue = _check_g5(item, card)
    if issue:
        issues.append(issue)
    return issues


def is_item_servable(item: dict[str, Any], card: dict[str, Any]) -> bool:
    return len(validate_item_guards(item, card)) == 0


def validate_card_seed_items(card: dict[str, Any]) -> list[ItemValidationIssue]:
    exercises = card.get("exercises") or {}
    items = exercises.get("seed_items") or []
    all_issues: list[ItemValidationIssue] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        all_issues.extend(validate_item_guards(item, card))
    return all_issues


ItemSource = Literal["curated", "personal_error", "generated"]


@dataclass(frozen=True, slots=True)
class PracticeQueueItem:
    item_id: int
    seed_id: str
    item_type: str
    scaffold: str
    source: ItemSource
    payload: dict[str, Any]


def stable_item_id(seed_id: str) -> int:
    digest = hashlib.sha256(seed_id.encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big") % 2_000_000_000 + 1


def load_concept_card(concept_id: str) -> dict[str, Any] | None:
    from backend.analysis.correct_use import load_p2_card

    return load_p2_card(concept_id)


def filter_servable_items(
    card: dict[str, Any],
    items: list[dict[str, Any]],
    *,
    log_dropped: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    servable: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        issues = validate_item_guards(item, card)
        if issues:
            if log_dropped is not None:
                log_dropped.append(
                    {
                        "seed_id": str(item.get("id", "?")),
                        "guard": issues[0].guard,
                        "message": issues[0].message,
                    },
                )
            continue
        servable.append(item)
    return servable


def _queue_item_from_seed(
    item: dict[str, Any],
    *,
    source: ItemSource,
) -> PracticeQueueItem:
    seed_id = str(item["id"])
    return PracticeQueueItem(
        item_id=stable_item_id(seed_id),
        seed_id=seed_id,
        item_type=str(item.get("type", "")),
        scaffold=str(item.get("scaffold", "")),
        source=source,
        payload=item,
    )


def _parse_observation_detail(raw: str | None) -> dict[str, Any]:
    if not raw or not raw.strip():
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def observation_category_id(obs: Observation) -> str | None:
    cat = _parse_observation_detail(obs.detail_json).get("category_id")
    return str(cat) if isinstance(cat, str) and cat.strip() else None


def observation_equivalent_stage_10b(obs: Observation, card: dict[str, Any]) -> bool:
    """Confirmed error with quote, correction, and detector category (no Review flag)."""
    if str(obs.status or "") != "confirmed":
        return False
    if str(obs.kind or "") != "error":
        return False
    if not (obs.original_text or "").strip() or not (obs.corrected_text or "").strip():
        return False
    cat = observation_category_id(obs)
    return bool(cat and cat in _error_categories(card))


def personal_item_passed_stage_10b(
    obs: Observation,
    card: dict[str, Any],
    flags: dict[int, bool],
    *,
    allow_equivalent: bool,
) -> bool:
    obs_id = int(obs.id)
    if obs_id in flags:
        return flags[obs_id]
    if allow_equivalent:
        return observation_equivalent_stage_10b(obs, card)
    return False


def collect_review_personal_item_flags(db: Session, user_id: int) -> dict[int, bool]:
    """Map observation_id → stage-10b personal_item from persisted Review focus rows."""
    flags: dict[int, bool] = {}
    rows = db.scalars(select(Review).where(Review.user_id == user_id)).all()
    for review in rows:
        if not review.content_json:
            continue
        try:
            content = json.loads(review.content_json)
        except json.JSONDecodeError:
            continue
        if not isinstance(content, dict):
            continue
        for fp in content.get("focus") or []:
            if not isinstance(fp, dict) or "personal_item" not in fp:
                continue
            obs_id: int | None = None
            practise = fp.get("practise")
            if isinstance(practise, dict) and practise.get("observation_id") is not None:
                obs_id = int(practise["observation_id"])
            else:
                examples = fp.get("examples") or []
                if examples and isinstance(examples[0], dict):
                    raw_oid = examples[0].get("observation_id")
                    if raw_oid is not None:
                        obs_id = int(raw_oid)
            if obs_id is not None:
                flags[obs_id] = bool(fp["personal_item"])
    return flags


def personal_error_spot_seed_from_observation(
    obs: Observation,
    card: dict[str, Any],
) -> dict[str, Any] | None:
    category = observation_category_id(obs)
    if not category or category not in _error_categories(card):
        return None
    incorrect = (obs.original_text or "").strip()
    correct = (obs.corrected_text or "").strip()
    if not incorrect or not correct:
        return None
    ladder = card.get("ladder") if isinstance(card.get("ladder"), dict) else {}
    prompts = ladder.get("prompt") if isinstance(ladder.get("prompt"), dict) else {}
    prompt = str(
        prompts.get("error_spot") or "Find the word or phrase that does not fit the grammar rule.",
    )
    dr = _difficulty_range(card) or (1, 3)
    difficulty = (dr[0] + dr[1]) // 2
    model_name = (obs.model_name or "").strip() or "stage_10b"
    return {
        "id": f"personal:{obs.id}",
        "type": "error_spot",
        "scaffold": "S3",
        "difficulty": difficulty,
        "prompt": prompt,
        "instructions": "Type the full corrected sentence.",
        "incorrect_sentence": incorrect,
        "correct_sentence": correct,
        "error_category": category,
        "guard_json": {
            "edit_count": 0,
            "model": model_name,
            "prompt_version": STAGE_10B_GUARD_PROMPT_VERSION,
            "card_version": _card_version_str(card),
            "source": "stage_10b",
        },
    }


def resolve_personal_error_spot_items(
    session_factory: sessionmaker[Session],
    user_id: int,
    *,
    concept_id: str,
    card: dict[str, Any],
    source_observation_id: int | None = None,
) -> list[dict[str, Any]]:
    """Build personal error-spot seeds for build_controlled_queue (FR-056, D-25)."""
    with session_factory() as db:
        flags = collect_review_personal_item_flags(db, user_id)
        ordered_ids: list[int] = []
        seen: set[int] = set()

        def _append_obs(obs: Observation, *, allow_equivalent: bool) -> None:
            oid = int(obs.id)
            if oid in seen:
                return
            if int(obs.user_id) != user_id:
                raise NotFound(f"observation not found: {oid}")
            if str(obs.concept_id or "") != concept_id:
                return
            if not personal_item_passed_stage_10b(
                obs,
                card,
                flags,
                allow_equivalent=allow_equivalent,
            ):
                return
            seen.add(oid)
            ordered_ids.append(oid)

        if source_observation_id is not None:
            source = db.get(Observation, int(source_observation_id))
            if source is None or int(source.user_id) != user_id:
                raise NotFound(f"observation not found: {source_observation_id}")
            _append_obs(source, allow_equivalent=True)

        recent = db.scalars(
            select(Observation)
            .where(
                Observation.user_id == user_id,
                Observation.concept_id == concept_id,
                Observation.status == "confirmed",
                Observation.kind == "error",
            )
            .order_by(Observation.ts.desc(), Observation.id.desc())
            .limit(20),
        ).all()
        for obs in recent:
            if source_observation_id is not None and int(obs.id) == int(source_observation_id):
                continue
            _append_obs(obs, allow_equivalent=False)

        out: list[dict[str, Any]] = []
        for oid in ordered_ids:
            obs = db.get(Observation, oid)
            if obs is None:
                continue
            seed = personal_error_spot_seed_from_observation(obs, card)
            if seed is not None and is_item_servable(seed, card):
                out.append(seed)
        return out


def _contrast_seed_items(concept_id: str, card: dict[str, Any]) -> list[dict[str, Any]]:
    contrasts = card.get("contrasts") or []
    picked: list[dict[str, Any]] = []
    for cid in contrasts[:2]:
        other = load_concept_card(str(cid))
        if other is None:
            continue
        seeds = (other.get("exercises") or {}).get("seed_items") or []
        for raw in seeds:
            if not isinstance(raw, dict):
                continue
            if str(raw.get("type")) not in ("choose", "error_spot"):
                continue
            if is_item_servable(raw, other):
                tagged = dict(raw)
                tagged["id"] = f"contrast:{cid}:{raw.get('id')}"
                picked.append(tagged)
                break
        if len(picked) >= 2:
            break
    return picked[:2]


def _source_for_raw(
    raw: dict[str, Any],
    *,
    personal: list[dict[str, Any]],
    generated: list[dict[str, Any]],
) -> ItemSource:
    if raw in personal:
        return "personal_error"
    if raw in generated:
        return "generated"
    return "curated"


def build_controlled_queue(
    card: dict[str, Any],
    *,
    personal_items: list[dict[str, Any]] | None = None,
    generated_items: list[dict[str, Any]] | None = None,
    target_count: int = 8,
    log_dropped: list[dict[str, Any]] | None = None,
) -> list[PracticeQueueItem]:
    """Personal first, generated, then curated seeds (D-25, ADR-034)."""
    personal = filter_servable_items(
        card,
        list(personal_items or []),
        log_dropped=log_dropped,
    )
    generated = list(generated_items or [])
    seeds = (card.get("exercises") or {}).get("seed_items") or []
    servable = filter_servable_items(card, list(seeds), log_dropped=log_dropped)
    controlled_types = ("choose", "error_spot", "fill", "transform")
    gen_controlled = filter_servable_items(
        card,
        [i for i in generated if str(i.get("type")) in controlled_types],
        log_dropped=log_dropped,
    )

    s3: list[dict[str, Any]] = []
    s2: list[dict[str, Any]] = []
    for item in servable:
        t = str(item.get("type", ""))
        if t in ("choose", "error_spot"):
            s3.append(item)
        elif t in ("fill", "transform"):
            s2.append(item)

    gen_s3 = [i for i in gen_controlled if str(i.get("type")) in ("choose", "error_spot")]
    gen_s2 = [i for i in gen_controlled if str(i.get("type")) in ("fill", "transform")]

    contrast_filtered = _contrast_seed_items(str(card.get("id", "")), card)

    ordered: list[dict[str, Any]] = []
    ordered.extend(p for p in personal if str(p.get("type")) == "error_spot")
    ordered.extend(p for p in personal if str(p.get("type")) != "error_spot")
    for item in gen_s3:
        if item not in ordered:
            ordered.append(item)
    ordered.extend(contrast_filtered)
    for item in s3:
        if item not in ordered:
            ordered.append(item)
    for item in gen_s2:
        if item not in ordered:
            ordered.append(item)
    for item in s2:
        if item not in ordered:
            ordered.append(item)

    if len(contrast_filtered) < 2:
        for item in s3:
            if len(contrast_filtered) >= 2:
                break
            head_len = len(personal) + len(gen_s3) + 2
            if item not in contrast_filtered and item not in ordered[:head_len]:
                contrast_filtered.append(item)

    trimmed = ordered[:target_count]
    out: list[PracticeQueueItem] = []
    for raw in trimmed:
        out.append(
            _queue_item_from_seed(
                raw,
                source=_source_for_raw(raw, personal=personal, generated=gen_controlled),
            ),
        )
    return out


def build_guided_queue(
    card: dict[str, Any],
    *,
    generated_items: list[dict[str, Any]] | None = None,
) -> list[PracticeQueueItem]:
    generated = [
        i
        for i in (generated_items or [])
        if str(i.get("type")) == "speak_guided" and is_item_servable(i, card)
    ]
    seeds = (card.get("exercises") or {}).get("seed_items") or []
    servable = filter_servable_items(card, list(seeds))
    guided_seeds = [i for i in servable if str(i.get("type")) == "speak_guided"]
    merged: list[dict[str, Any]] = []
    merged.extend(generated[:2])
    for item in guided_seeds:
        if len(merged) >= 2:
            break
        if item not in merged:
            merged.append(item)
    return [
        _queue_item_from_seed(
            i,
            source=_source_for_raw(i, personal=[], generated=generated),
        )
        for i in merged[:2]
    ]


def build_transfer_queue(
    card: dict[str, Any],
    *,
    generated_items: list[dict[str, Any]] | None = None,
) -> list[PracticeQueueItem]:
    generated = [
        i
        for i in (generated_items or [])
        if str(i.get("type")) == "speak_free" and is_item_servable(i, card)
    ]
    seeds = (card.get("exercises") or {}).get("seed_items") or []
    servable = filter_servable_items(card, list(seeds))
    free_seeds = [i for i in servable if str(i.get("type")) == "speak_free"]
    if generated:
        raw = generated[0]
        source: ItemSource = "generated"
    elif free_seeds:
        raw = free_seeds[0]
        source = "curated"
    else:
        return []
    return [_queue_item_from_seed(raw, source=source)]


def pick_extra_s3_items(card: dict[str, Any], count: int = 2) -> list[PracticeQueueItem]:
    seeds = (card.get("exercises") or {}).get("seed_items") or []
    servable = filter_servable_items(card, list(seeds))
    s3 = [i for i in servable if str(i.get("type")) in ("choose", "error_spot")]
    return [_queue_item_from_seed(i, source="curated") for i in s3[:count]]


def build_lexicon_queue_item(lemma: str, *, item_id: int = 1) -> PracticeQueueItem:
    return PracticeQueueItem(
        item_id=item_id,
        seed_id=f"lexicon:{lemma}",
        item_type="lexicon",
        scaffold="S0",
        source="curated",
        payload={"type": "lexicon", "lemma": lemma, "spoken": True},
    )