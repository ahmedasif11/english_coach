---
name: coach-learning-design
description: Design and maintain the English Coach teaching methodology - concept cards, exercise sets, feedback ladder, error taxonomy mapping, mastery rules, conversation-coach and probe design, pronunciation/fluency/vocabulary pedagogy. Use when creating or changing learning content, mastery or feedback logic, planner rules, or coach prompts. Does not change system architecture or database schema.
---

# Coach Learning Design

Owns **how the coach teaches, evaluates, and decides mastery** (doc 05, `content/`, `config/mastery.yaml`). All logic must match doc 05 exactly.

## Read first
`docs/05-learning-methodology.md` (the relevant § only: §3 evidence, §5 ladder, §6 mastery, §7 practice flow, §13 card schema) → matching FR IDs in doc 04 → `.cursor/rules/learning-content.mdc` → [content QA checklist](references/content-qa-checklist.md).

## Workflow (pick the track)
**A. Concept card** — 1) pick concept ID (`domain.group.name`) + level + prerequisites; 2) draft per card schema: explain, forms, *contrast with neighbours*, ✓/✗ examples with `why`, common mistakes, L1 notes (use owner's L1 from profile; never assume), detector definition; 3) tie examples to owner goals/interests; 4) run QA checklist; 5) set `reviewed_by_owner: false` and ask the owner to review.
**B. Exercise set** — types by scaffold S3→S0; difficulty tags; seed items + generator spec; deterministic validity guards (doc 05 §7); include contrast items and personal-error items.
**C. Feedback/prompt wording** — ladder: prompt → hint → explicit; templates reference card facts only; LLM may paraphrase, never invent rules.
**D. Mastery/planner rule change** — requires a DECISIONS entry (D-09) *before* editing `config/mastery.yaml`; update doc 05 §6/§11; add/extend simulated-learner scenarios; show before/after effect on `rebuild_mastery` of simulated data.
**E. Taxonomy/detector mapping** — map ERRANT-style categories → concept IDs; define opportunity detector; note denominator availability.
**F. Conversation coach design** — brief fields, probe/stretch targets, challenge ladder rules (doc 05 §10); no teaching in conversation by default.

## Outputs
Content YAML/MD under `content/`, updated doc 05 sections, test scenarios for rule changes, list of items awaiting owner review.

## Quality checks
- Mastery can never be reached from S2/S3 evidence alone; numbers unchanged unless D-09 updated.
- Examples natural, level-appropriate, no leakage of answers; every ✗ has a ✓ fix and a one-line why.
- Pronunciation articulation tips are hand-written and conservative (no LLM-invented advice).
- Priority logic favours global errors and recurring patterns; Reviews always include positives.
- Evidence labels: cite research as `[S]`/`[B]` in doc 05 when adding pedagogy claims.

## Boundaries
No changes to module structure, DB schema, or APIs (→ `coach-architecture`). No code. Don't mark cards reviewed on the owner's behalf.
