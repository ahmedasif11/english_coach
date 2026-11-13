from __future__ import annotations

from dataclasses import dataclass, field

from backend.app.providers.base import Msg


def estimate_tokens(text: str) -> int:
    return len(text) // 4


@dataclass
class TurnRowView:
    idx: int
    speaker: str
    text_display: str | None


@dataclass
class ConversationHistory:
    system_text: str
    leading_assistant: str | None = None
    pairs: list[tuple[str, str]] = field(default_factory=list)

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
        for user, assistant in self.pairs:
            msgs.append(Msg(role="user", content=user))
            msgs.append(Msg(role="assistant", content=assistant))
        return msgs

    def append_pair(self, user: str, assistant: str) -> None:
        self.pairs.append((user, assistant))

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
        )
        return probe.truncate_if_needed(
            history_token_budget=history_token_budget,
            truncate_block_turns=truncate_block_turns,
        )


def rebuild_from_rows(turns: list[TurnRowView]) -> ConversationHistory:
    ordered = sorted(turns, key=lambda t: t.idx)
    leading: str | None = None
    pairs: list[tuple[str, str]] = []
    pending_user: str | None = None
    saw_learner = False

    for row in ordered:
        if not row.text_display:
            continue
        if row.speaker == "learner":
            saw_learner = True
            pending_user = row.text_display
        elif row.speaker == "coach":
            if pending_user is not None:
                pairs.append((pending_user, row.text_display))
                pending_user = None
            elif not saw_learner and leading is None:
                leading = row.text_display
            elif pending_user is None and pairs:
                pass
    return ConversationHistory(system_text="", leading_assistant=leading, pairs=pairs)
