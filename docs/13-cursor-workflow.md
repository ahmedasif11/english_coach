# 13 — Cursor Workflow: Skills, Rules, Subagents & Token Efficiency

> **Status:** Draft v0.1 — awaiting owner approval (decision D-08). **Verified facts** come from Cursor docs fetched 2026-11-08; items marked `[V]` need confirming in your UI.
> **Summary:** Short always-on rule + 9 focused project skills (auto-discoverable) + 2 read-only subagents + task briefs + 3 small tracking files for session continuity. Exact token usage is only visible to *you* (context ring / CLI status line); agents can give labelled estimates.

## 1. What Cursor provides (researched)
| Capability | Facts | Use here |
|---|---|---|
| **Skills** | Folder with `SKILL.md` (`name`, `description`, optional `paths`, `disable-model-invocation`, `metadata`); locations `.cursor/skills/` or `.agents/skills/`; discovered at start, invoked automatically or via `/skill-name`; only name+description in context until opened; `references/ scripts/ assets/` loaded on demand | 9 `coach-*` project skills |
| **Rules** | `.cursor/rules/*.mdc` (`description`, `globs`, `alwaysApply`); types: always, intelligent, file-glob, manual; keep <500 lines (we use <50); `AGENTS.md` also supported | 1 always rule + 2 glob rules |
| **Subagents** | `.cursor/agents/*.md` (`name`, `description`, `model`, `readonly`, `is_background`); own context window; return only a final message; parallel OK; cost ≈ tokens×N; one-shot tasks better as skills | `coach-researcher`, `coach-auditor` (both read-only) |
| **Plan Mode** | Shift+Tab; asks questions, writes editable plan; saveable to workspace | M-size tasks |
| **Context visibility** | Context ring (Cursor ≥3.3) with breakdown (system, tools, rules, skills, MCP, subagents, summary, conversation); `/summarize`; CLI `statusLine` JSON (`used_percentage`, `total_input_tokens` — an *estimate*); `preCompact` hook shows exact numbers | Owner watches ring; `/summarize` >70% |
| **Hooks** | `.cursor/hooks.json` (`afterFileEdit`, `stop`, `preToolUse`…) | Optional later: doc-sync reminder on `stop`; protect `docs/` approved files |
| **Ignore** | `.cursorignore` + `.gitignore` keep data/models out of agent context | Configured |
| **Built-in skills reused** | `create-skill`, `create-rule`, `create-subagent` (used to author this setup), `review` / `review-bugbot` / `review-security`, `split-to-prs`, `statusline`, `goal`, `loop` | Referenced by `coach-verify`, phase-exit |
Not found: agent-readable exact token counter; documented Plan-Mode/skills interaction; numeric subagent cap.

## 2. Skill set (no duplicates of built-ins)
| Skill | Merges your idea # | Responsibility | Consults first | Must not |
|---|---|---|---|---|
| `coach-research` | 1, 4 | Competitor/tech/model/licence research with labelled evidence | docs 02/03, DECISIONS | change requirements/architecture; install models |
| `coach-requirements` | 2 | Vision, scope, FR/NFR, journeys, MVP, AC | DECISIONS, doc 04/01/06 | choose tech; code |
| `coach-learning-design` | 5 | Cards, exercises, feedback, mastery, coach design | doc 05, learning rule | change schema/architecture |
| `coach-architecture` | 3 | HLD/LLD/DB/API/AI pipelines/ADRs | requirements, DECISIONS, docs 07–10 | write code; change requirements |
| `coach-plan-tasks` | 6 | Task briefs, dependencies, ownership | ROADMAP, TASKS, requirements, design | design; code |
| `coach-implement` | 7 | Code per approved design + task brief | task brief, design docs | architecture changes (escalate via ACR) |
| `coach-verify` | 8 | Tests, evals, review, DoD gate (uses built-in `/review*`) | brief, docs 11/12 | redesign; weaken gates |
| `coach-docs-handoff` | 9, 10 | Doc sync, status, handoff, token estimates | git diff, trackers | alter approved decisions silently |
| `coach-commit` | D-12 | Auto-commit after each verified unit (code **or** decisions/docs); do not wait for the owner | git-workflow rule | force-push, rewrite history, personal data |
Combined deliberately: research+local-AI, docs+handoff (shared "continuity" job). Not created: separate skills per domain (grammar/pronunciation) — one `coach-learning-design` with tracks keeps the catalog small (~600 tokens est.).

## 3. Rules
| Rule | Type | Purpose |
|---|---|---|
| `00-project-core.mdc` | Always (~35 lines) | Constraints, hierarchy, session-start protocol, skill map |
| `docs-source-of-truth.mdc` | Globs (`docs/**`, tracker files) | Header/ID/change-control conventions |
| `learning-content.mdc` | Globs (`content/**`, mastery config) | Card/exercise/mastery guardrails |
Stack rules (`backend-python.mdc`, `frontend-nextjs.mdc`) are created in P0 task T-003 *after* D-01 is approved — avoids encoding unapproved choices. `frontend-nextjs.mdc` replaced `frontend-react.mdc` with D-11. `git-workflow.mdc` (always on) holds the D-12 auto-commit and git safety rules.

## 4. Development workflow
```mermaid
flowchart LR
  A[Owner intent] --> B{Which stage?}
  B -->|new need/scope| R[coach-requirements]
  B -->|unknown tech/feasibility| S[coach-research → spike task]
  R --> D[coach-architecture]
  S --> D
  D --> P[coach-plan-tasks: task brief]
  P --> I[coach-implement]
  I --> V[coach-verify]
  V -->|fail| I
  V -->|pass| H[coach-docs-handoff → coach-commit]
  L[coach-learning-design] -.-> D
  L -.-> I
```
**Before any significant implementation** the task brief (TASKS.md template) must state: what; requirement IDs; doc sections; skill/workflow; files/components; verification. **Model gate (D-10):** application code/tests/scripts/config are written only by a Cursor model (Composer family, e.g. `composer-2.5`). A session that already is a Cursor model implements in that chat and does **not** start a `composer-*` Task subagent (owner 2026-11-19). A non-Cursor session stops coding and either asks the owner to switch or delegates via `Task` with an explicit `composer-*` model, then reviews and updates docs. **Single-writer rule:** one writer per file (the Cursor-model implementer for code; the main agent for docs); research/audit subagents are read-only; parallel tasks only on disjoint files per `coach-plan-tasks` ownership notes. **Escalation:** design gap ⇒ ACR ⇒ `coach-architecture`; conflicts with approved docs ⇒ ask owner.

## 5. Token & context efficiency
| Mechanism | Effect (estimates, chars÷4) |
|---|---|
| One short always rule (~500 tok) + skill catalog (~700 tok) | Always-loaded project context ≈ 1.2 k tok |
| Skills load body only when relevant (~1.2–2 k tok each) + references on demand | Pay per task, not per session |
| Session start = STATUS + HANDOFF + TASKS ≈ 2.5–3.5 k tok | vs. ~40 k tok if all docs were loaded |
| Each doc starts with Status/Summary block; stable headings | Read the summary or one § via grep/offset |
| Subagents for web/wide reading | Raw pages never enter main context |
| New chat per task; `/summarize` when ring >70% | Prevents long-context degradation/cost |
| `.cursorignore` for data/models/audio | Keeps noise out of search |
Measure: `python3 scripts/docs_check.py --tokens` prints per-file **estimates**. Exact: Cursor context ring (breakdown) and, if you configure it, the CLI status line (see built-in `statusline` skill). We never claim exact counts.
**Habits:** reference files/sections instead of pasting docs; keep trackers short; rewrite (not append) HANDOFF; archive stale research into `docs/research/`.

## 6. Verification of this setup
Static: `python3 scripts/docs_check.py` (frontmatter, name==folder, ≤500 lines, one-level references, links, IDs). **Live discovery `[V]`:** open *Customize → Skills* (or type `/coach-`) and confirm nine skills appear; open a new chat and ask "which skills are available?"; the always rule should show in the context ring breakdown. Skills present at conversation start are the ones indexed; a reload/new chat may be needed.

## 7. Maintenance
Update a skill when its owning doc/workflow changes (via `coach-docs-handoff` checklist); skills reference docs rather than copy them to avoid contradiction. Review skill set at each phase exit; delete unused skills.
