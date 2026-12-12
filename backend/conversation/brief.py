from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml
from pydantic import BaseModel

from backend.conversation.scenarios import ScenarioPack, scenario_brief_line
from backend.conversation.topics import TopicPack

_REPO_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_PROMPT_PATH = _REPO_ROOT / "content" / "prompts" / "coach_conversation.yaml"


class CoachConversationPrompt(BaseModel):
    version: str
    role: str
    style: str
    greeting: str
    greeting_no_name: str


@dataclass(frozen=True)
class ProfileSnapshot:
    display_name: str | None
    interests: list[str]
    goals: list[str]
    level_estimate: str | None
    self_level: str | None


@dataclass(frozen=True)
class FactSnapshot:
    id: int
    key: str
    value: str
    pinned: bool


@dataclass(frozen=True)
class Brief:
    version: str
    text: str
    est_tokens: int


def load_coach_prompt(path: Path | None = None) -> CoachConversationPrompt:
    cfg_path = path or _DEFAULT_PROMPT_PATH
    with cfg_path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    return CoachConversationPrompt.model_validate(data)


def _level_label(profile: ProfileSnapshot) -> str:
    if profile.level_estimate:
        return profile.level_estimate
    if profile.self_level:
        return profile.self_level
    return "intermediate"


def _join_nonempty(parts: list[str]) -> str:
    return "; ".join(p for p in parts if p)


def _topic_line(topic: TopicPack | None) -> str | None:
    if topic is None:
        return None
    return f"TOPIC: {topic.title}. {topic.steer}"


def build_brief(
    profile: ProfileSnapshot,
    facts: list[FactSnapshot],
    plan: dict[str, str | None],
    prompt: CoachConversationPrompt,
    *,
    topic: TopicPack | None = None,
    scenario: ScenarioPack | None = None,
    scenario_level: str | None = None,
    brief_token_cap: int = 500,
) -> Brief:
    lines: list[str] = []
    lines.append(f"ROLE: {prompt.role.strip()}")
    lines.append(f"STYLE: {prompt.style.strip()}")
    lines.append(f"LEVEL: {_level_label(profile)}")
    if scenario is not None:
        lines.append(scenario_brief_line(scenario, scenario_level))
    else:
        topic_line = _topic_line(topic)
        if topic_line:
            lines.append(topic_line)

    learner_parts: list[str] = []
    if profile.display_name:
        learner_parts.append(profile.display_name)
    if profile.interests:
        learner_parts.append(f"interests: {', '.join(profile.interests)}")
    if profile.goals:
        learner_parts.append(f"goals: {', '.join(profile.goals)}")
    if learner_parts:
        lines.append(f"LEARNER: {_join_nonempty(learner_parts)}")

    fact_lines = [f"{f.key}: {f.value}" for f in facts if f.key and f.value]
    if fact_lines:
        lines.append("FACTS:")
        lines.extend(fact_lines)

    steer = plan.get("steer")
    if steer:
        lines.append(f"PLAN (hidden): {steer}")

    text = "\n".join(lines)
    est = len(text) // 4
    if est <= brief_token_cap:
        return Brief(version=prompt.version, text=text, est_tokens=est)

    trimmed_facts = list(facts)
    interests = list(profile.interests)
    goals = list(profile.goals)
    while est > brief_token_cap and trimmed_facts:
        trimmed_facts.pop()
        lines = _rebuild_lines(
            profile,
            trimmed_facts,
            plan,
            prompt,
            topic=topic,
            scenario=scenario,
            scenario_level=scenario_level,
            interests=interests,
            goals=goals,
        )
        text = "\n".join(lines)
        est = len(text) // 4

    while est > brief_token_cap and interests:
        interests.pop()
        lines = _rebuild_lines(
            profile,
            trimmed_facts,
            plan,
            prompt,
            topic=topic,
            scenario=scenario,
            scenario_level=scenario_level,
            interests=interests,
            goals=goals,
        )
        text = "\n".join(lines)
        est = len(text) // 4

    while est > brief_token_cap and goals:
        goals.pop()
        lines = _rebuild_lines(
            profile,
            trimmed_facts,
            plan,
            prompt,
            topic=topic,
            scenario=scenario,
            scenario_level=scenario_level,
            interests=interests,
            goals=goals,
        )
        text = "\n".join(lines)
        est = len(text) // 4

    return Brief(version=prompt.version, text=text, est_tokens=est)


def _rebuild_lines(
    profile: ProfileSnapshot,
    facts: list[FactSnapshot],
    plan: dict[str, str | None],
    prompt: CoachConversationPrompt,
    *,
    topic: TopicPack | None,
    scenario: ScenarioPack | None = None,
    scenario_level: str | None = None,
    interests: list[str],
    goals: list[str],
) -> list[str]:
    sub = ProfileSnapshot(
        display_name=profile.display_name,
        interests=interests,
        goals=goals,
        level_estimate=profile.level_estimate,
        self_level=profile.self_level,
    )
    lines: list[str] = []
    lines.append(f"ROLE: {prompt.role.strip()}")
    lines.append(f"STYLE: {prompt.style.strip()}")
    lines.append(f"LEVEL: {_level_label(sub)}")
    if scenario is not None:
        lines.append(scenario_brief_line(scenario, scenario_level))
    else:
        topic_line = _topic_line(topic)
        if topic_line:
            lines.append(topic_line)
    learner_parts: list[str] = []
    if sub.display_name:
        learner_parts.append(sub.display_name)
    if sub.interests:
        learner_parts.append(f"interests: {', '.join(sub.interests)}")
    if sub.goals:
        learner_parts.append(f"goals: {', '.join(sub.goals)}")
    if learner_parts:
        lines.append(f"LEARNER: {_join_nonempty(learner_parts)}")
    fact_lines = [f"{f.key}: {f.value}" for f in facts if f.key and f.value]
    if fact_lines:
        lines.append("FACTS:")
        lines.extend(fact_lines)
    steer = plan.get("steer")
    if steer:
        lines.append(f"PLAN (hidden): {steer}")
    return lines
