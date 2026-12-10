# HANDOFF

> **Updated:** 2026-12-10 · **Phase:** P2 (**T-078** next) + **PL** (T-055 open) · **P0 exit:** D-13

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only state writer. Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-077 done** (`0ca883b`): multipart practice attempts score the clip with the card detector on ASR-B verbatim; `confirmed` only when ASR-A and ASR-B agree on the span; the clip is deleted before the response returns. ASR-B down → "spoken check unavailable" and a typed answer (S1 / `speak_free` writes no observation). ASR-B is pre-acquired when the run enters `guided`. **37** practice pytest `[M]`. **T-076** temp audio and **T-075** practice API stay done. **T-055** not closed.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` brief **T-078** → 4. doc 10 §4 and §11.5 plan/learner rows.

## Decisions that matter now
- **P2:** approved. Code tasks: `composer-2.5` (D-10).
- **ADR-024:** job audio (T-076) and practice clips (T-077).
- **Cards:** mastery fold still ignores card-derived evidence until **T-081** owner review.
- Non-`past_simple` spoken form check compares detector span tokens to `correct_sentence` (doc 08 §5 as-built). Stricter per-card rules need an owner call before changing them.

## Gotchas
- `reviewed_by_owner: false` on all eight grammar cards — do not flip in code.
- Do not load the analysis LLM beside ASR-B on a practice attempt (doc 08 §5 steps 2–3 are out of scope).
- Do not stage `mobile/`, `Untitled`, or `evals/reports/`.

## Immediate next steps
1. **T-078** — planner and progress API (no LLM; simulated learner).
2. **T-079** — web Today / Practice / Progress (after T-078).
3. **T-055** (owner): device Talk → Review; Compose smoke when Docker is up.
