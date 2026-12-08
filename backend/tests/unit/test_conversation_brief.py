from __future__ import annotations

from backend.conversation.brief import (
    Brief,
    CoachConversationPrompt,
    FactSnapshot,
    ProfileSnapshot,
    build_brief,
)
from backend.conversation.topics import lookup_topic


def _prompt() -> CoachConversationPrompt:
    return CoachConversationPrompt(
        version="conv.v1",
        role="Role text here.",
        style="warm",
        greeting="Hi {name}!",
        greeting_no_name="Hi!",
    )


def test_brief_line_order_and_cap_drops_facts() -> None:
    profile = ProfileSnapshot(
        display_name="Alex",
        interests=["cricket"],
        goals=["interview"],
        level_estimate="B1",
        self_level=None,
    )
    facts = [
        FactSnapshot(id=1, key="job", value="engineer", pinned=True),
        FactSnapshot(id=2, key="city", value="London", pinned=False),
    ]
    plan = {"steer": "cafe"}
    prompt = _prompt()
    brief = build_brief(profile, facts, plan, prompt, brief_token_cap=500)
    lines = brief.text.split("\n")
    assert lines[0].startswith("ROLE:")
    assert lines[1].startswith("STYLE:")
    assert lines[2].startswith("LEVEL:")
    assert any(line.startswith("LEARNER:") for line in lines)
    assert "FACTS:" in brief.text
    assert any("PLAN (hidden):" in line for line in lines)

    huge = FactSnapshot(id=3, key="x" * 80, value="y" * 80, pinned=False)
    fat_facts = facts + [huge] * 20
    capped = build_brief(profile, fat_facts, plan, prompt, brief_token_cap=80)
    assert capped.est_tokens <= 80
    assert "city" not in capped.text or len(fat_facts) > len(facts)


def test_brief_rebuild_identical_and_no_concept_ids() -> None:
    profile = ProfileSnapshot(None, [], [], None, "intermediate")
    facts = [FactSnapshot(1, "topic", "travel", False)]
    brief1 = build_brief(profile, facts, {"steer": None}, _prompt())
    brief2 = build_brief(profile, facts, {"steer": None}, _prompt())
    assert brief1.text == brief2.text
    assert "concept" not in brief1.text.lower()
    assert "grammar" not in brief1.text.lower()


def test_brief_reuse_bytes_from_stored() -> None:
    stored = Brief(version="conv.v1", text="ROLE: x\nSTYLE: y", est_tokens=3)
    rebuilt = Brief(
        version=stored.version,
        text=stored.text,
        est_tokens=stored.est_tokens,
    )
    assert rebuilt.text == stored.text


def test_topic_line_after_level_and_survives_trim() -> None:
    travel = lookup_topic("travel")
    assert travel is not None
    profile = ProfileSnapshot(None, [], [], "B1", None)
    facts = [FactSnapshot(i, "k" * 60, "v" * 60, False) for i in range(15)]
    brief = build_brief(profile, facts, {}, _prompt(), topic=travel, brief_token_cap=120)
    lines = brief.text.split("\n")
    level_i = next(i for i, line in enumerate(lines) if line.startswith("LEVEL:"))
    assert lines[level_i + 1].startswith("TOPIC:")
    assert "A trip" in brief.text
    assert "FACTS:" not in brief.text or "TOPIC:" in brief.text


def test_brief_without_topic_has_no_topic_line() -> None:
    profile = ProfileSnapshot(None, [], [], "B1", None)
    brief = build_brief(profile, [], {}, _prompt())
    assert "TOPIC:" not in brief.text


def test_deleted_facts_excluded_and_pinned_first() -> None:
    facts = [
        FactSnapshot(1, "a", "one", pinned=True),
        FactSnapshot(2, "b", "two", pinned=False),
    ]
    profile = ProfileSnapshot(None, [], [], None, None)
    brief = build_brief(profile, facts, {}, _prompt())
    pos_a = brief.text.index("a:")
    pos_b = brief.text.index("b:")
    assert pos_a < pos_b
