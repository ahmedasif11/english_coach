# HANDOFF

> **Updated:** 2026-12-10 · **Phase:** P2 (**T-074** next) + **PL** (T-055 open) · **P0 exit:** D-13

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only state writer. Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-073 done:** stage 10b inside stage 11. Each Review focus point has `practise: {concept_id, observation_id}` when a card file exists, else null. `personal_item` is true only after one temperature-0 corrector call on `corrected_text` returns zero edits. Past 540 s on `job.started_at` skips the calls (curated items only). **T-072** / **T-071** / **T-069** / **T-067** done. **T-034** done. **T-055** not closed.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` brief **T-074** → 4. doc 10 §11.1–11.3; doc 05 §5 and §7.

## Decisions that matter now
- **P2:** approved. Code tasks: `composer-2.5` (D-10).
- **T-073:** `personal_item` is the guard bit; `practise` null means no card, not a failed guard. No observation rewrite. `audio: false` is still T-076.
- **Cards:** mastery fold still ignores card-derived evidence until **T-081** owner review.
- **ADR-024:** accepted; implementation is **T-076**.

## Gotchas
- `reviewed_by_owner: false` on all eight grammar cards — do not flip in the practice engine.
- A text-only practice run ends **Needs more** (T-074). The engine must not write observation rows itself.
- Do not stage `mobile/`, `Untitled`, or `evals/reports/`.

## Immediate next steps
1. **T-074** — practice stage machine, items, and evaluator; tests first. No HTTP.
2. **T-075** practice HTTP after T-074.
3. **T-055** (owner): device Talk → Review; Compose smoke when Docker is up.
