# HANDOFF

> **Updated:** 2026-12-10 · **Phase:** P2 (T-070 next) + **PL** (T-055 open) · **P0 exit:** D-13

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only state writer. Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**P2 is in progress.** **T-069 done** (`b7c564a`): migration **009**, Learner P2 writes (`recompute` / `rebuild_mastery` / `mastery_map` / `evidence` / `due_probes` / `record_item_outcome` / `insert_detector_uses`) wired to `fold_mastery`. **T-068 done.** **T-034 done.** **T-055 not closed.** Learner audio still retained until T-076.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` brief **T-070** (validator) or **T-072** (after T-071) → 4. doc 10 §11.2 (guards) or §3.1 (fold + service).

## Decisions that matter now
- **P2:** approved. Code tasks: `composer-2.5` (D-10).
- **T-069 / ADR-002:** only `learner/` writes observations, mastery, practice outcomes, detector `correct_use`.
- **ADR-024:** accepted; implementation is T-076.
- **T-055:** PL exit is owner work; do not mark done.

## Gotchas
- HTTP routes for mastery/practice are still **T-075** / **T-078**; fold is DB-backed but not exposed over REST yet.
- New sessions still get `plan_stub` only until T-078 planner.
- `deploy/env`, `mobile/build/`, untracked eval reports, `TASKS.md` unrelated rows stay unstaged unless touched.

## Immediate next steps
1. **T-070** content validator G1–G5 (independent of T-069).
2. **T-071** eight grammar cards after T-070; **T-072** then needs T-071 + T-069 (done).
3. **T-055** owner: device Talk → Review, `bash scripts/compose_smoke` when Docker is up.