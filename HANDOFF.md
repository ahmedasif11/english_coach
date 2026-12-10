# HANDOFF

> **Updated:** 2026-12-10 · **Phase:** P2 (T-069 / T-070 next) + **PL** (T-055 open) · **P0 exit:** D-13

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only state writer. Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**P2 is in progress.** **T-068 is done** (`624b0c0`): mastery fold pure function + `config/mastery.yaml` (D-09 thresholds, `practice:` adaptation). **T-067 done.** **T-034 done.** **T-055 not closed.** Learner audio still retained until T-076.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` brief **T-069** or **T-070** → 4. doc 10 §3.1 (fold; implemented) or §11.2 (guards).

## Decisions that matter now
- **P2:** approved. Code tasks: `composer-2.5` (D-10).
- **T-068 / D-09:** fold reads thresholds from `config/mastery.yaml`; no numbers retuned in code.
- **ADR-024:** accepted; implementation is T-076.
- **T-055:** PL exit is owner work; do not mark done.

## Gotchas
- Fold is not wired to DB yet — **T-069** calls `fold_mastery` from Learner service writes.
- New sessions still get `plan_stub` only (no `probes`) until T-078 planner populates targets.
- `deploy/env`, `mobile/build/`, untracked eval reports stay unstaged.

## Immediate next steps
1. **T-069** migration 009 + Learner P2 writes (depends on T-068 fold), **or** **T-070** content validator (independent).
2. **T-055** owner: device Talk → Review, `bash scripts/compose_smoke` when Docker is up.