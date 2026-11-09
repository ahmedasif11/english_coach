# Documentation Map

> **Purpose:** find the right doc/section fast without loading everything. Each doc begins with a Status/Summary block (≤8 lines) — read that first.
> **Hierarchy (never contradict):** `DECISIONS.md` > docs 01/04/05 > docs 07–10 > `ROADMAP.md`/`TASKS.md`/`PROJECT_STATUS.md`.

| Doc | Answers | Key sections |
|---|---|---|
| [01 Vision](01-vision.md) | Why, principles, objectives, non-goals | §2 principles, §4 success measures |
| [02 Market research](02-market-research.md) | Competitors, gaps, evidence | §1 landscape, §3 evidence, §4 opportunity |
| [03 Local AI feasibility](03-local-ai-feasibility.md) | What runs locally, models, budgets, spikes | §2 components, §3 RAM, §4 latency, §7 spikes |
| [04 Requirements](04-requirements.md) | FR/NFR/AC with phases | §2 FR tables, §3 NFR, §4 MVP acceptance |
| [05 Learning methodology](05-learning-methodology.md) | Teaching, evidence, mastery rules | §3 evidence, §5 ladder, §6 mastery, §7 practice flow, §13 card schema |
| [06 Product design](06-product-design.md) | Journeys, screens, MVP rationale, priorities | §2 journeys, §7 MVP, §8 priorities |
| [07 HLD](07-architecture-hld.md) | Components, flows, stack | §3 modules, §4 flows, §5 stack |
| [08 AI & speech architecture](08-ai-speech-architecture.md) | Voice loop, dual-pass ASR, analysis pipeline, pronunciation | §2, §3, §4, §6 |
| [09 Data model](09-data-model.md) | SQLite schema, files, rebuild | §2 DDL, §4 rebuild |
| [10 LLD & API](10-lld-api.md) | Layout, interfaces, REST/WS, mastery algorithm | §2, §3.1, §5, §6 |
| [11 Security & privacy](11-security-privacy.md) | Threats, controls, checklist | §1, §4 |
| [12 Testing](12-testing-strategy.md) | Test layers, gold sets, DoD | §1, §3, §4 |
| [13 Cursor workflow](13-cursor-workflow.md) | Skills, rules, subagents, token efficiency | §2, §4, §5 |
| `research/` | Dated research notes and spike reports | `p0-spike-report.md` (P0) |

**Root trackers:** [PROJECT_STATUS](../PROJECT_STATUS.md) · [HANDOFF](../HANDOFF.md) · [TASKS](../TASKS.md) · [ROADMAP](../ROADMAP.md) · [DECISIONS](../DECISIONS.md).
**Checks:** `python3 scripts/docs_check.py [--tokens]`.
