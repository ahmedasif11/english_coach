"""Stage 8: basic vocabulary metrics (deterministic, voc.v1)."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.analysis.divergence import normalize
from backend.analysis.gec_diff import token_spans
from backend.analysis.markers import join_learner_text_display, match_structure_markers
from backend.learner import mastery as mastery_mod
from backend.learner.evidence import learner_level_for_user
from backend.storage.models import Session as SessionRow
from backend.storage.models import Turn

_REPO_ROOT = Path(__file__).resolve().parents[2]
_FUNCTION_WORDS_PATH = _REPO_ROOT / "content" / "lexicon" / "function_words.txt"

_GAP_PHRASES: tuple[str, ...] = (
    "how do you say",
    "how to say",
    "what do you call",
    "what's the word",
    "what is the word",
    "i don't know the word",
    "i forgot the word",
)

_ALPHA_RE = re.compile(r"^[a-z]+$")

_STOPWORDS: tuple[str, ...] = (
    "a", "about", "above", "after", "again", "against", "all", "am", "an", "and", "any", "are",
    "as", "at", "be", "because", "been", "before", "being", "below", "between", "both", "but",
    "by", "can", "could", "did", "do", "does", "doing", "done", "down", "during", "each", "few",
    "for", "from", "further", "had", "has", "have", "having", "he", "her", "here", "hers",
    "herself", "him", "himself", "his", "how", "i", "if", "in", "into", "is", "it", "its",
    "itself", "just", "me", "more", "most", "my", "myself", "no", "nor", "not", "now", "of",
    "off", "on", "once", "only", "or", "other", "our", "ours", "ourselves", "out", "over",
    "own", "same", "she", "should", "so", "some", "such", "than", "that", "the", "their",
    "them", "themselves", "then", "there", "these", "they", "this", "those", "through", "to",
    "too", "under", "until", "up", "very", "was", "we", "were", "what", "when", "where",
    "which", "while", "who", "whom", "why", "with", "would", "you", "your", "yours",
    "yourself", "yourselves", "will", "shall", "might", "must", "may", "also", "still",
    "already", "even", "well", "really", "don't", "didn't", "won't", "wouldn't", "can't",
    "couldn't", "isn't", "aren't", "wasn't", "weren't", "haven't", "hasn't", "hadn't",
    "doesn't",
)
STOPWORDS: frozenset[str] = frozenset(_STOPWORDS)


def _session_tokens_from_db(
    session_factory: sessionmaker[Session],
    session_id: int,
) -> set[str]:
    tokens: set[str] = set()
    with session_factory() as db:
        turns = db.scalars(
            select(Turn)
            .where(Turn.session_id == session_id, Turn.speaker == "learner")
            .order_by(Turn.idx)
        ).all()
        for t in turns:
            norm = normalize(t.text_display or "")
            for tok in norm.split():
                if tok:
                    tokens.add(tok)
    return tokens


def _earlier_analyzed_sessions(
    session_factory: sessionmaker[Session],
    session_id: int,
) -> list[int]:
    with session_factory() as db:
        current = db.get(SessionRow, session_id)
        if current is None or not current.started_at:
            return []
        rows = db.scalars(
            select(SessionRow)
            .where(
                SessionRow.status == "analyzed",
                SessionRow.id != session_id,
                SessionRow.started_at < current.started_at,
            )
            .order_by(SessionRow.started_at.desc())
        ).all()
        return [int(r.id) for r in rows]


def _gap_matches(text: str) -> str | None:
    low = (text or "").lower()
    for phrase in _GAP_PHRASES:
        if phrase in low:
            return phrase
    return None


def load_function_words(path: Path | None = None) -> frozenset[str]:
    file_path = path or _FUNCTION_WORDS_PATH
    tokens: set[str] = set()
    text = file_path.read_text(encoding="utf-8")
    for line in text.splitlines():
        raw = line.strip()
        if not raw or raw.startswith("#"):
            continue
        tokens.add(raw.lower())
    return frozenset(tokens)


def load_lemma_band_map(data_dir: Path) -> tuple[dict[str, str] | None, bool]:
    """Return (lemma→band map or None, resources_missing)."""
    path = data_dir / "resources" / "cefrj" / "lemma_band.tsv"
    if not path.is_file():
        return None, True
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return None, True
    lines = [ln for ln in raw.splitlines() if ln.strip()]
    if len(lines) < 2:
        return None, True
    if not lines[0].lower().startswith("lemma"):
        return None, True
    out: dict[str, str] = {}
    for line in lines[1:]:
        parts = line.split("\t", 1)
        if len(parts) != 2:
            continue
        lemma, band = parts[0].strip().lower(), parts[1].strip().upper()
        if lemma and band:
            out[lemma] = band
    if not out:
        return None, True
    return out, False


def _is_surface_char(ch: str) -> bool:
    return ch.isalpha() or ch in "-'"


def _strip_content_token(token: str) -> str | None:
    if not token:
        return None
    start = 0
    end = len(token)
    while start < end and not _is_surface_char(token[start]):
        start += 1
    while end > start and not _is_surface_char(token[end - 1]):
        end -= 1
    if start >= end:
        return None
    stripped = token[start:end]
    if not any(ch.isalpha() for ch in stripped):
        return None
    return stripped


def _verbatim_content_lemmas(text: str, lemmatize: Callable[[str], str]) -> set[str]:
    out: set[str] = set()
    for tok, _, _ in token_spans(text):
        stripped = _strip_content_token(tok)
        if stripped is None:
            continue
        out.add(lemmatize(stripped.lower()))
    return out


def _span_overlaps_confirmed(
    tok_start: int,
    tok_end: int,
    confirmed_spans: list[tuple[int, int, int]],
    turn_id: int,
) -> bool:
    for tid, f_start, f_end in confirmed_spans:
        if tid != turn_id:
            continue
        if tok_start < f_end and f_start < tok_end:
            return True
    return False


def _is_sentence_initial(token_index: int, token_texts: list[str]) -> bool:
    if token_index == 0:
        return True
    prev = token_texts[token_index - 1]
    return bool(prev) and prev[-1] in ".!?"


def _looks_like_name(token: str, token_index: int, token_texts: list[str]) -> bool:
    if not token or not token[0].isupper():
        return False
    return not _is_sentence_initial(token_index, token_texts)


def _coach_lemmas_immediately_before(
    session_turns: list[dict[str, Any]],
    learner_idx: int,
    lemmatize: Callable[[str], str],
) -> frozenset[str]:
    if learner_idx <= 0:
        return frozenset()
    prev = session_turns[learner_idx - 1]
    if prev.get("speaker") != "coach":
        return frozenset()
    text = str(prev.get("text_display") or "")
    lemmas: set[str] = set()
    for tok, _, _ in token_spans(text):
        stripped = _strip_content_token(tok)
        if stripped is None:
            continue
        lemmas.add(lemmatize(stripped.lower()))
    return frozenset(lemmas)


def _above_level_for_token(
    *,
    lemma: str,
    lemma_band_map: dict[str, str],
    self_level_norm: str,
    zipf: Callable[[str], float],
) -> tuple[bool, str | None, float | None]:
    self_idx = mastery_mod._level_index(self_level_norm)
    if self_idx is None:
        return False, None, None
    band = lemma_band_map.get(lemma)
    if band is not None:
        band_idx = mastery_mod._level_index(band)
        if band_idx is not None and band_idx > self_idx:
            return True, band, None
        return False, None, None
    score = zipf(lemma)
    if score < 4.0:
        return True, None, score
    return False, None, None


def select_lexicon_candidates(
    *,
    session_turns: list[dict[str, Any]],
    confirmed_spans: list[tuple[int, int, int]],
    function_words: frozenset[str],
    lemma_band_map: dict[str, str] | None,
    self_level_norm: str | None,
    lemmatize: Callable[[str], str],
    zipf: Callable[[str], float],
    resources_missing: bool,
    max_candidates: int = 8,
) -> tuple[list[dict[str, Any]], bool]:
    candidates: list[dict[str, Any]] = []
    seen: set[str] = set()

    learner_rows = [t for t in session_turns if t.get("speaker") == "learner"]
    for row in learner_rows:
        if len(candidates) >= max_candidates:
            break
        turn_id = int(row["turn_id"])
        phrase = _gap_matches(str(row.get("text_display") or ""))
        if phrase and phrase not in seen:
            seen.add(phrase)
            candidates.append(
                {
                    "lemma": phrase,
                    "source": "gap",
                    "turn_id": turn_id,
                    "cefr_band": None,
                    "zipf": None,
                },
            )

    allow_above = (
        not resources_missing
        and lemma_band_map is not None
        and self_level_norm is not None
        and mastery_mod._level_index(self_level_norm) is not None
    )
    if not allow_above:
        return candidates[:max_candidates], resources_missing

    turn_pos_by_id = {int(t["turn_id"]): i for i, t in enumerate(session_turns)}
    for row in learner_rows:
        if len(candidates) >= max_candidates:
            break
        turn_id = int(row["turn_id"])
        display = str(row.get("text_display") or "")
        verbatim = row.get("text_verbatim")
        if not verbatim:
            continue
        verbatim_text = str(verbatim)
        verbatim_lemmas = _verbatim_content_lemmas(verbatim_text, lemmatize)
        disp_spans = token_spans(display)
        token_texts = [t[0] for t in disp_spans]
        learner_pos = turn_pos_by_id.get(turn_id, 0)
        blocked = _coach_lemmas_immediately_before(session_turns, learner_pos, lemmatize)
        for i, (tok, start, end) in enumerate(disp_spans):
            if len(candidates) >= max_candidates:
                break
            stripped = _strip_content_token(tok)
            if stripped is None:
                continue
            low = stripped.lower()
            lemma = lemmatize(low)
            if low in function_words or lemma in function_words:
                continue
            if _looks_like_name(stripped, i, token_texts):
                continue
            if lemma not in verbatim_lemmas:
                continue
            if _span_overlaps_confirmed(start, end, confirmed_spans, turn_id):
                continue
            if lemma in blocked:
                continue
            if lemma in seen:
                continue
            ok, cefr_band, zipf_score = _above_level_for_token(
                lemma=lemma,
                lemma_band_map=lemma_band_map,
                self_level_norm=self_level_norm,
                zipf=zipf,
            )
            if not ok:
                continue
            seen.add(lemma)
            candidates.append(
                {
                    "lemma": lemma,
                    "source": "above_level",
                    "turn_id": turn_id,
                    "cefr_band": cefr_band,
                    "zipf": zipf_score,
                },
            )

    return candidates[:max_candidates], resources_missing


def run_vocab_stage(
    stage1: dict[str, Any],
    *,
    session_factory: sessionmaker[Session],
    session_id: int,
    new_words_max: int,
    stage6: dict[str, Any] | None = None,
    data_dir: Path | None = None,
) -> dict[str, Any]:
    turns = list(stage1.get("turns") or [])
    all_tokens: list[str] = []
    turn_texts: dict[int, str] = {}
    with session_factory() as db:
        db_turns = db.scalars(
            select(Turn).where(Turn.session_id == session_id, Turn.speaker == "learner")
        ).all()
        turn_texts = {int(t.id): t.text_display or "" for t in db_turns}
    for row in turns:
        tokens = list(row.get("tokens") or [])
        all_tokens.extend(tokens)

    distinct = len(set(all_tokens))
    earlier_ids = _earlier_analyzed_sessions(session_factory, session_id)
    first_session = not earlier_ids

    seen_prior: set[str] = set()
    for sid in earlier_ids:
        seen_prior.update(_session_tokens_from_db(session_factory, sid))

    new_words: list[dict[str, Any]] = []
    seen_new: set[str] = set()
    for row in turns:
        turn_id = int(row["turn_id"])
        for tok in row.get("tokens") or []:
            if len(new_words) >= new_words_max:
                break
            if not _ALPHA_RE.match(tok) or len(tok) < 4:
                continue
            if tok in STOPWORDS:
                continue
            if tok in seen_prior or tok in seen_new:
                continue
            seen_new.add(tok)
            new_words.append({"word": tok, "turn_id": turn_id})
        if len(new_words) >= new_words_max:
            break

    word_count = len(all_tokens)
    counts = Counter(
        t for t in all_tokens if t not in STOPWORDS and len(t) >= 3
    )
    threshold = max(5, int(0.03 * word_count)) if word_count else 5
    overused = [
        {"word": w, "count": c}
        for w, c in counts.most_common()
        if c >= threshold
    ][:5]

    gaps: list[dict[str, Any]] = []
    for row in turns:
        turn_id = int(row["turn_id"])
        text = turn_texts.get(turn_id, "")
        phrase = _gap_matches(text)
        if phrase:
            gaps.append({"turn_id": turn_id, "phrase": phrase})

    stage6 = stage6 or {}
    confirmed_spans: list[tuple[int, int, int]] = []
    for f in stage6.get("findings") or []:
        if f.get("tier") != "confirmed":
            continue
        confirmed_spans.append((int(f["turn_id"]), int(f["start"]), int(f["end"])))

    session_turns: list[dict[str, Any]] = []
    selection_level_raw: str | None = None
    with session_factory() as db:
        sess = db.get(SessionRow, session_id)
        user_id = int(sess.user_id) if sess is not None and sess.user_id is not None else None
        if user_id is not None:
            selection_level_raw = learner_level_for_user(db, user_id)
        db_turns = db.scalars(
            select(Turn).where(Turn.session_id == session_id).order_by(Turn.idx),
        ).all()
        for t in db_turns:
            session_turns.append(
                {
                    "turn_id": int(t.id),
                    "idx": int(t.idx),
                    "speaker": t.speaker,
                    "text_display": t.text_display or "",
                    "text_verbatim": t.text_verbatim or "",
                },
            )

    resolved_data_dir = data_dir
    if resolved_data_dir is None:
        from backend.core.config import load_settings

        resolved_data_dir = load_settings().data_dir

    function_words = load_function_words()
    lemma_band_map, resources_missing = load_lemma_band_map(resolved_data_dir)
    self_level_norm = mastery_mod._normalize_level(selection_level_raw)
    if self_level_norm is None:
        # Selection-only default when profile has no level (doc 08 stage 8).
        self_level_norm = "B1"

    def _lemmatize(token: str) -> str:
        from simplemma import lemmatize

        return lemmatize(token, lang="en")

    def _zipf(lemma: str) -> float:
        from wordfreq import zipf_frequency

        return float(zipf_frequency(lemma, "en"))

    candidates, resources_missing = select_lexicon_candidates(
        session_turns=session_turns,
        confirmed_spans=confirmed_spans,
        function_words=function_words,
        lemma_band_map=lemma_band_map,
        self_level_norm=self_level_norm,
        lemmatize=_lemmatize,
        zipf=_zipf,
        resources_missing=resources_missing,
    )

    out: dict[str, Any] = {
        "distinct_words": distinct,
        "new_words": new_words,
        "first_session": first_session,
        "overused": overused,
        "gaps": gaps,
        "version": "voc.v1",
        "candidates": candidates,
        "resources_missing": resources_missing,
    }
    session_mode: str | None = None
    with session_factory() as db:
        sess = db.get(SessionRow, session_id)
        if sess is not None:
            session_mode = sess.mode
    if session_mode == "timed_talk":
        joined = join_learner_text_display(session_turns)
        out["markers"] = match_structure_markers(joined)
    return out


def vocab_new_word_count(vocab_checkpoint: dict[str, Any]) -> int:
    nw = vocab_checkpoint.get("new_words")
    if isinstance(nw, list):
        return len(nw)
    return 0


_WORD_TOKEN_RE = re.compile(r"[A-Za-z']+")


def text_contains_lemma_token(text: str, lemma: str) -> bool:
    """Whole-token casefold match of a stored lexicon lemma (T-092)."""
    if not text or not lemma:
        return False
    target = lemma.strip().casefold()
    if not target:
        return False
    if " " in target:
        return target in text.casefold()
    return any(match.group().casefold() == target for match in _WORD_TOKEN_RE.finditer(text))


def both_asr_contain_lemma(display: str, verbatim: str, lemma: str) -> bool:
    return text_contains_lemma_token(display, lemma) and text_contains_lemma_token(
        verbatim,
        lemma,
    )


def first_lemma_token_span(text: str, lemma: str) -> tuple[int, int] | None:
    if not text or not lemma:
        return None
    target = lemma.strip().casefold()
    if not target or " " in target:
        return None
    for match in _WORD_TOKEN_RE.finditer(text):
        if match.group().casefold() == target:
            return match.start(), match.end()
    return None


def token_span_overlaps_confirmed_finding(
    *,
    turn_id: int,
    span_start: int,
    span_end: int,
    findings: list[dict[str, Any]],
) -> bool:
    for finding in findings:
        if finding.get("tier") != "confirmed":
            continue
        if int(finding.get("turn_id") or -1) != turn_id:
            continue
        f_start = int(finding.get("start") or 0)
        f_end = int(finding.get("end") or 0)
        if span_start < f_end and span_end > f_start:
            return True
    return False
