# HANDOFF

> **Updated:** 2026-12-10 · **Phase:** P2 (**T-077** next) + **PL** (T-055 open) · **P0 exit:** D-13

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only state writer. Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-076 done:** learner WAV under `tmp/audio/`; deleted at `analyze_session` job terminal, session delete, delete-all; TTL sweep + one-time legacy `audio/` purge; export is `data.json` only; `GET /audio/{id}` → `AUDIO_NOT_RETAINED`; review `audio: false`; web Review play removed. **T-075** practice API done. **T-055** not closed.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` brief **T-077** → 4. doc 08 §5 spoken practice.

## Decisions that matter now
- **P2:** approved. Code tasks: `composer-2.5` (D-10).
- **ADR-024:** implemented (T-076).
- **Cards:** mastery fold still ignores card-derived evidence until **T-081** owner review.

## Gotchas
- `reviewed_by_owner: false` on all eight grammar cards — do not flip in code.
- Practice spoken scoring is **T-077** next.
- Do not stage `mobile/`, `Untitled`, or `evals/reports/`.

## Immediate next steps
1. **T-077** — spoken practice attempts (ASR-B check; clip deleted in request).
2. **T-078** — OpenAPI/clients if not already covered by T-075 deltas.
3. **T-055** (owner): device Talk → Review; Compose smoke when Docker is up.