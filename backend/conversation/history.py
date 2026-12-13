from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from backend.core.config import NudgeSettings, RepeatFilterSettings
from backend.providers.base import Msg

_STOP_WORDS = frozenset(
    {
        "a",
        "an",
        "the",
        "and",
        "or",
        "but",
        "if",
        "in",
        "on",
        "at",
        "to",
        "for",
        "of",
        "with",
        "by",
        "from",
        "as",
        "is",
        "was",
        "are",
        "were",
        "be",
        "been",
        "being",
        "have",
        "has",
        "had",
        "do",
        "does",
        "did",
        "will",
        "would",
        "could",
        "should",
        "may",
        "might",
        "must",
        "shall",
        "can",
        "i",
        "you",
        "he",
        "she",
        "it",
        "we",
        "they",
        "me",
        "him",
        "her",
        "us",
        "them",
        "my",
        "your",
        "his",
        "its",
        "our",
        "their",
        "this",
        "that",
        "these",
        "those",
        "what",
        "which",
        "who",
        "whom",
        "whose",
        "where",
        "when",
        "why",
        "how",
        "all",
        "each",
        "every",
        "both",
        "few",
        "more",
        "most",
        "other",
        "some",
        "such",
        "no",
        "nor",
        "not",
        "only",
        "own",
        "same",
        "so",
        "than",
        "too",
        "very",
        "just",
        "about",
        "into",
        "through",
        "during",
        "before",
        "after",
        "above",
        "below",
        "up",
        "down",
        "out",
        "off",
        "over",
        "under",
        "again",
        "further",
        "then",
        "once",
        "here",
        "there",
        "any",
        "because",
        "until",
        "while",
        "although",
        "though",
        "even",
        "also",
        "still",
        "yet",
    }
)

_NUDGE_LEAD = "\n"
_SENT_BOUNDARY = re.compile(r'[.!?][\)\]"\'»]*(?:\s+|$)')


def estimate_tokens(text: str) -> int:
    return len(text) // 4


def format_nudge_line(topic: str) -> str:
    return (
        f"(Hidden: if it fits, ask about {topic}. "
        "If the learner is on another subject, stay with them.)"
    )


def format_lexicon_nudge_line(lemma: str) -> str:
    return (
        f'(Hidden: if it fits, give the learner a natural chance to use "{lemma}". '
        "If the learner is on another subject, stay with them.)"
    )


def _probe_topic_map(plan_json: dict[str, Any] | None) -> dict[str, str]:
    if not plan_json:
        return {}
    probes = plan_json.get("probes")
    if not isinstance(probes, list):
        return {}
    out: dict[str, str] = {}
    for item in probes:
        if not isinstance(item, dict):
            continue
        cid = item.get("concept_id")
        topic = item.get("topic")
        if isinstance(cid, str) and isinstance(topic, str) and topic:
            out[cid] = topic
    return out


def nudge_suffix_for_coach_idx(
    plan_json: dict[str, Any] | None,
    coach_idx: int,
) -> str:
    if not plan_json:
        return ""
    nudges = plan_json.get("nudges")
    if not isinstance(nudges, list):
        return ""
    topics = _probe_topic_map(plan_json)
    for entry in nudges:
        if not isinstance(entry, dict):
            continue
        if entry.get("coach_idx") != coach_idx:
            continue
        cid = entry.get("concept_id")
        if isinstance(cid, str) and cid in topics:
            return _NUDGE_LEAD + format_nudge_line(topics[cid])
        lemma = entry.get("lemma")
        if isinstance(lemma, str) and lemma and entry.get("lexicon_item_id") is not None:
            return _NUDGE_LEAD + format_lexicon_nudge_line(lemma)
    return ""


def learner_user_content(
    learner_text: str,
    *,
    following_coach_idx: int,
    plan_json: dict[str, Any] | None,
) -> str:
    return learner_text + nudge_suffix_for_coach_idx(plan_json, following_coach_idx)


def split_coach_sentences(text: str) -> list[str]:
    stripped = text.strip()
    if not stripped:
        return []
    out: list[str] = []
    start = 0
    for match in _SENT_BOUNDARY.finditer(stripped):
        end = match.end()
        piece = stripped[start:end].strip()
        if piece:
            out.append(piece)
        start = end
    tail = stripped[start:].strip()
    if tail:
        out.append(tail)
    return out


def _content_tokens(sentence: str) -> set[str]:
    tokens: list[str] = []
    for raw in sentence.lower().split():
        word = "".join(ch for ch in raw if ch.isalnum())
        if not word or word in _STOP_WORDS:
            continue
        tokens.append(word)
    return set(tokens)


def jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    inter = len(a & b)
    union = len(a | b)
    return inter / union if union else 0.0


def _is_question(sentence: str) -> bool:
    return sentence.strip().endswith("?")


def _word_count(sentence: str) -> int:
    return len(sentence.split())


@dataclass
class RepeatFilterState:
    prior_sentences: list[str] = field(default_factory=list)
    prior_questions: list[str] = field(default_factory=list)

    @classmethod
    def from_coach_texts(cls, texts: list[str]) -> RepeatFilterState:
        state = cls()
        for text in texts:
            for sentence in split_coach_sentences(text):
                state._register(sentence)
        return state

    @classmethod
    def from_history(cls, history: ConversationHistory) -> RepeatFilterState:
        texts: list[str] = []
        if history.leading_assistant:
            texts.append(history.leading_assistant)
        for _user, assistant in history.pairs:
            texts.append(assistant)
        return cls.from_coach_texts(texts)

    def _register(self, sentence: str) -> None:
        self.prior_sentences.append(sentence)
        if _is_question(sentence):
            self.prior_questions.append(sentence)

    def _should_keep(self, sentence: str, cfg: RepeatFilterSettings) -> bool:
        tokens = _content_tokens(sentence)
        if _is_question(sentence):
            for prior in self.prior_questions:
                if jaccard(tokens, _content_tokens(prior)) >= cfg.question_jaccard:
                    return False
            return True
        if _word_count(sentence) >= cfg.min_words:
            for prior in self.prior_sentences:
                if jaccard(tokens, _content_tokens(prior)) >= cfg.sentence_jaccard:
                    return False
        return True

    def filter_chunk(
        self,
        chunk: str,
        cfg: RepeatFilterSettings,
        *,
        reply_has_kept: bool = False,
    ) -> tuple[str, int]:
        sentences = split_coach_sentences(chunk)
        if not sentences:
            return chunk, 0
        decisions = [self._should_keep(s, cfg) for s in sentences]
        if not any(decisions):
            if len(sentences) == 1 and reply_has_kept:
                return "", 1
            return chunk, 0
        dropped = 0
        kept: list[str] = []
        for sentence, keep in zip(sentences, decisions, strict=True):
            if keep:
                kept.append(sentence)
                self._register(sentence)
            else:
                dropped += 1
        if not kept:
            return "", dropped
        return " ".join(kept), dropped


def probe_targets(plan_json: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not plan_json:
        return []
    probes = plan_json.get("probes")
    if not isinstance(probes, list):
        return []
    out: list[dict[str, Any]] = []
    for item in probes[:2]:
        if isinstance(item, dict) and isinstance(item.get("concept_id"), str):
            out.append(item)
    return out


def lexicon_stretch_targets(plan_json: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not plan_json:
        return []
    raw = plan_json.get("lexicon_stretch")
    if not isinstance(raw, list):
        return []
    out: list[dict[str, Any]] = []
    for item in raw[:2]:
        if not isinstance(item, dict):
            continue
        lemma = item.get("lemma")
        item_id = item.get("lexicon_item_id")
        if isinstance(lemma, str) and lemma and item_id is not None:
            out.append({"lexicon_item_id": int(item_id), "lemma": lemma})
    return out


def _nudge_counts(plan_json: dict[str, Any]) -> tuple[dict[str, int], dict[int, int]]:
    concept_counts: dict[str, int] = {}
    lexicon_counts: dict[int, int] = {}
    nudges = plan_json.get("nudges")
    if not isinstance(nudges, list):
        return concept_counts, lexicon_counts
    for entry in nudges:
        if not isinstance(entry, dict):
            continue
        cid = entry.get("concept_id")
        if isinstance(cid, str):
            concept_counts[cid] = concept_counts.get(cid, 0) + 1
        raw_id = entry.get("lexicon_item_id")
        if raw_id is not None:
            lexicon_counts[int(raw_id)] = lexicon_counts.get(int(raw_id), 0) + 1
    return concept_counts, lexicon_counts


def pick_nudge_target(
    plan_json: dict[str, Any],
    *,
    cfg: NudgeSettings,
) -> dict[str, Any] | None:
    concept_counts, lexicon_counts = _nudge_counts(plan_json)
    probes = probe_targets(plan_json)
    if probes:
        eligible = [
            t
            for t in probes
            if concept_counts.get(str(t["concept_id"]), 0) < cfg.max_per_target
        ]
        if eligible:
            return eligible[0]
    stretches = lexicon_stretch_targets(plan_json)
    if stretches:
        eligible_lex = [
            t
            for t in stretches
            if lexicon_counts.get(int(t["lexicon_item_id"]), 0) < cfg.max_per_target
        ]
        if eligible_lex:
            return eligible_lex[0]
    return None


def count_learner_turns(turns: list[TurnRowView]) -> int:
    return sum(1 for t in turns if t.speaker == "learner" and learner_text_for_history(t))


def initial_turns_since_nudge(plan_json: dict[str, Any] | None, turns: list[TurnRowView]) -> int:
    if not plan_json:
        return count_learner_turns(turns)
    nudges = plan_json.get("nudges")
    if not isinstance(nudges, list) or not nudges:
        return count_learner_turns(turns)
    coach_idxs = [
        int(n["coach_idx"])
        for n in nudges
        if isinstance(n, dict) and isinstance(n.get("coach_idx"), int)
    ]
    if not coach_idxs:
        return count_learner_turns(turns)
    last_coach = max(coach_idxs)
    count = 0
    for row in sorted(turns, key=lambda t: t.idx):
        if row.speaker == "learner" and row.idx > last_coach and learner_text_for_history(row):
            count += 1
    return count


def maybe_nudge_for_turn(
    plan_json: dict[str, Any] | None,
    *,
    learner_turn_number: int,
    learner_words: int,
    turns_since_nudge: int,
    cfg: NudgeSettings,
) -> dict[str, Any] | None:
    if not plan_json:
        return None
    if not probe_targets(plan_json) and not lexicon_stretch_targets(plan_json):
        return None
    if learner_turn_number < cfg.min_learner_turn:
        return None
    if turns_since_nudge < cfg.turns_since_last:
        return None
    if learner_words < cfg.min_learner_words:
        return None
    return pick_nudge_target(plan_json, cfg=cfg)


@dataclass
class TurnRowView:
    idx: int
    speaker: str
    text_display: str | None
    text_live: str | None = None


def learner_text_for_history(row: TurnRowView) -> str | None:
    if row.speaker != "learner":
        return row.text_display
    if row.text_live is not None:
        return row.text_live
    return row.text_display


@dataclass
class ConversationHistory:
    system_text: str
    leading_assistant: str | None = None
    pairs: list[tuple[str, str]] = field(default_factory=list)
    coach_idx_by_pair: list[int] = field(default_factory=list)
    plan_json: dict[str, Any] | None = None

    def token_count(self) -> int:
        total = estimate_tokens(self.system_text)
        if self.leading_assistant:
            total += estimate_tokens(self.leading_assistant)
        for user, assistant in self.pairs:
            total += estimate_tokens(user) + estimate_tokens(assistant)
        return total

    def to_messages(self) -> list[Msg]:
        msgs: list[Msg] = [Msg(role="system", content=self.system_text)]
        if self.leading_assistant:
            msgs.append(Msg(role="assistant", content=self.leading_assistant))
        for i, (user, assistant) in enumerate(self.pairs):
            coach_idx = (
                self.coach_idx_by_pair[i]
                if i < len(self.coach_idx_by_pair)
                else -1
            )
            content = learner_user_content(
                user,
                following_coach_idx=coach_idx,
                plan_json=self.plan_json,
            )
            msgs.append(Msg(role="user", content=content))
            msgs.append(Msg(role="assistant", content=assistant))
        return msgs

    def append_pair(
        self,
        user: str,
        assistant: str,
        *,
        coach_idx: int | None = None,
    ) -> None:
        self.pairs.append((user, assistant))
        if coach_idx is not None:
            self.coach_idx_by_pair.append(coach_idx)

    def truncate_if_needed(
        self,
        *,
        history_token_budget: int,
        truncate_block_turns: int,
    ) -> bool:
        reset = False
        while self.token_count() > history_token_budget and self.pairs:
            drop = min(truncate_block_turns, len(self.pairs))
            self.pairs = self.pairs[drop:]
            if len(self.coach_idx_by_pair) >= drop:
                self.coach_idx_by_pair = self.coach_idx_by_pair[drop:]
            reset = True
        return reset

    def would_reset_on_next(
        self,
        *,
        history_token_budget: int,
        truncate_block_turns: int,
    ) -> bool:
        probe = ConversationHistory(
            system_text=self.system_text,
            leading_assistant=self.leading_assistant,
            pairs=list(self.pairs),
            coach_idx_by_pair=list(self.coach_idx_by_pair),
            plan_json=self.plan_json,
        )
        return probe.truncate_if_needed(
            history_token_budget=history_token_budget,
            truncate_block_turns=truncate_block_turns,
        )


def rebuild_from_rows(
    turns: list[TurnRowView],
    plan_json: dict[str, Any] | None = None,
) -> ConversationHistory:
    ordered = sorted(turns, key=lambda t: t.idx)
    leading: str | None = None
    pairs: list[tuple[str, str]] = []
    coach_idxs: list[int] = []
    pending_user: str | None = None
    saw_learner = False

    for row in ordered:
        text = learner_text_for_history(row) if row.speaker == "learner" else row.text_display
        if not text:
            continue
        if row.speaker == "learner":
            saw_learner = True
            pending_user = text
        elif row.speaker == "coach":
            if pending_user is not None:
                pairs.append((pending_user, text))
                coach_idxs.append(row.idx)
                pending_user = None
            elif not saw_learner and leading is None:
                leading = text
            elif pending_user is None and pairs:
                pass
    return ConversationHistory(
        system_text="",
        leading_assistant=leading,
        pairs=pairs,
        coach_idx_by_pair=coach_idxs,
        plan_json=plan_json,
    )