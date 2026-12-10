# HANDOFF

> **Updated:** 2026-12-10 · **Phase:** P2 (T-068 / T-070 next) + **PL** (T-055 open) · **P0 exit:** D-13

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only state writer. Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**P2 is in progress.** **T-067 is done** (conv.v2, repeat filter, probe nudges). **T-066 done.** **T-034 done.** **T-055 not closed.** Learner audio still retained until T-076.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` brief **T-068** or **T-070** → 4. doc 10 §3.1 (fold) or §11.2 (guards).

## Decisions that matter now
- **P2:** approved. Code tasks: `composer-2.5` (D-10).
- **ADR-025 / T-067:** repeat filter thresholds and nudge gates live in `config/app.yaml`; `plan_json.probes` (≤2) feeds nudges; `plan_json.nudges[]` records `{concept_id, coach_idx, due}` for byte-stable history.
- **ADR-024:** accepted; implementation is T-076.
- **T-055:** PL exit is owner work; do not mark done.

## Gotchas
- New sessions still get `plan_stub` only (no `probes`) until T-078 planner populates targets — **no nudge without probes**.
- Coach **captions** emit with TTS chunks, not on raw LLM deltas (T-067).
- `deploy/env`, `mobile/build/`, untracked eval reports stay unstaged.

## Immediate next steps
1. **T-068** mastery fold (tests first, pure function) **or** **T-070** content validator — one at a time, either order.
2. **T-055** owner: device Talk → Review, `bash scripts/compose_smoke` when Docker is up.