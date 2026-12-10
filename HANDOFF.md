# HANDOFF

> **Updated:** 2026-12-10 · **Phase:** P2 (**T-080** next) + **PL** (T-055 open) · **P0 exit:** D-13

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only state writer. Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-079 done** (`046398b`, `655167d`): web `/today/`, `/practice/`, `/progress/`. Review **Practise this** is a link only when `practise` is set. Accept on plan status `open`; Skip on `open` or `accepted`. Teach shows `examples.correct` strings only. Frontend **86** Vitest + typecheck + build `[M]`. App was not running, so no browser pass. **T-055** not closed.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` brief **T-080** → 4. `mobile/` from T-054 and doc 10 §11.5.

## Decisions that matter now
- **P2:** approved. Code tasks: `composer-2.5` (D-10).
- **Planner:** no LLM. Item status values are `open | accepted | skipped | done | expired`.
- **Cards:** mastery fold still ignores card-derived evidence until **T-081** owner review. `reviewed_by_owner` stays false.

## Gotchas
- Do not flip `reviewed_by_owner` in code.
- Do not render card `incorrect`, `fix`, or `keyed` in the client.
- Do not stage `mobile/` (owner edits already there), `Untitled`, or `evals/reports/`.
- `GET /learner/metrics` words come from `metrics_json.fluency.words` (0 when that block is absent).

## Immediate next steps
1. **T-080** — Flutter Today, Practice, and Progress.
2. **T-081** — P2 exit evidence (no features) after T-080.
3. **T-055** (owner): device Talk → Review; Compose smoke when Docker is up.
