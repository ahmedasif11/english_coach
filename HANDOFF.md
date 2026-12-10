# HANDOFF

> **Updated:** 2026-12-10 · **Phase:** P2 (**T-073** next) + **PL** (T-055 open) · **P0 exit:** D-13

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only state writer. Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-072 done:** `gmap_refine.py` + stage 6 refine; `correct_use.py` + stage 10 detector rows and nudge scaffold; idempotent GEC vs `card.correct_use`. Cards still `reviewed_by_owner: false`. **T-071** / **T-069** / **T-067** done. **T-034** done. **T-055** not closed.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` brief **T-073** → 4. doc 08 §4.2 stage 10b; doc 10 §11.5.

## Decisions that matter now
- **P2:** approved. Code tasks: `composer-2.5` (D-10).
- **T-072:** no rewrite of old observations; stage **10b** is **not** in T-072.
- **Cards:** mastery fold still ignores card-derived evidence until **T-081** owner review.
- **ADR-024:** accepted; implementation is **T-076**.

## Gotchas
- `reviewed_by_owner: false` on all eight grammar cards — do not flip in analysis tasks.
- Stage 10b / Review `practise` is **T-073** only.
- Do not stage `mobile/`, `Untitled`, or `evals/reports/`.

## Immediate next steps
1. **T-073** — stage 10b corrector guard + Review `practise` field; tests first.
2. **T-074** practice engine after T-073 (see TASKS order).
3. **T-055** (owner): device Talk → Review; Compose smoke when Docker is up.