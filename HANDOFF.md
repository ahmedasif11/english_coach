# HANDOFF

> **Updated:** 2026-12-10 · **Phase:** P2 (**T-075** next) + **PL** (T-055 open) · **P0 exit:** D-13

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only state writer. Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-074 done:** `PracticeEngine` runs diagnose → teach → noticing (skipped when no own errors) → controlled → guided → transfer → verdict. Text items scored in `evaluator.py`; outcomes via `LearnerService.record_item_outcome` only; `recompute` at verdict. Spoken items use `pass_spoken_item` until **T-077**. **T-073** / **T-072** / **T-071** / **T-069** done. **T-034** done. **T-055** not closed.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` brief **T-075** → 4. doc 10 §11.5 practice routes.

## Decisions that matter now
- **P2:** approved. Code tasks: `composer-2.5` (D-10).
- **T-074:** verdict never `mastered`; text-only runs → `needs_more`. Adaptation reads `config/mastery.yaml` `practice:`.
- **Cards:** mastery fold still ignores card-derived evidence until **T-081** owner review.
- **ADR-024:** accepted; implementation is **T-076**.

## Gotchas
- `reviewed_by_owner: false` on all eight grammar cards — do not flip in code.
- Practice HTTP is not wired yet — call `PracticeEngine` directly (T-075).
- Do not stage `mobile/`, `Untitled`, or `evals/reports/`.

## Immediate next steps
1. **T-075** — practice HTTP routes + session mode `practice` + OpenAPI/clients.
2. **T-077** — spoken scoring (ASR-B) after T-075/T-076 as planned.
3. **T-055** (owner): device Talk → Review; Compose smoke when Docker is up.