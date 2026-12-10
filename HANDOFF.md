# HANDOFF

> **Updated:** 2026-12-10 · **Phase:** P2 (**T-076** next) + **PL** (T-055 open) · **P0 exit:** D-13

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only state writer. Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-075 done:** `/api/v1/practice/*` creates JSON practice runs (`PracticeEngine`); multipart attempts → 422 `AUDIO_LATER`. Practice `session` rows end as `ended` with no analysis job. **T-074** engine + **T-073** review `practise` field done. **T-034** done. **T-055** not closed.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` brief **T-076** → 4. ADR-024 + doc 09 audio / retention.

## Decisions that matter now
- **P2:** approved. Code tasks: `composer-2.5` (D-10).
- **ADR-024:** accepted; implementation is **T-076** (temp audio, no review playback).
- **Cards:** mastery fold still ignores card-derived evidence until **T-081** owner review.

## Gotchas
- `reviewed_by_owner: false` on all eight grammar cards — do not flip in code.
- Spoken practice scoring is **T-077** (after T-076).
- Do not stage `mobile/`, `Untitled`, or `evals/reports/`.

## Immediate next steps
1. **T-076** — delete learner temp audio at job end; sweep archives; Review `audio: false`.
2. **T-077** — spoken practice attempts after T-076.
3. **T-055** (owner): device Talk → Review; Compose smoke when Docker is up.