# HANDOFF

> **Updated:** 2026-12-16 · **Phase:** P4 code in, exit open · **Next:** T-099 · **P2** T-081 open · **PL** T-055 open · **T-105 done**

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only writer of observations, mastery, and profile memory (ADR-002). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-105 done:** signed-in Talk on `local-offline` issues the 60 s WS ticket (bearer required; 401 without). The local WebSocket tries the ticket first, then the launch token. Flutter and web end the session if ticket fetch fails after create, so a retry is not 409. Tests `[M]`: 25 auth/smoke pytest, ruff, frontend **104** Vitest, `flutter test` **34**. Restart the API and hot-restart Flutter before a device pass. **T-104** Studio UI still has no live browser/device pass. **T-099** is not run.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` (T-105, T-099) → 4. DECISIONS 2026-12-16 T-105 log line

## Decisions that matter now
- **T-105:** local WS ticket for password accounts; Google and `/api/me` stay 404 on `local-offline`.
- **T-104 identity:** Studio dark (`#16130F` ground, amber `#E8A33D` accent); Reed maps idle/listening/thinking/speaking.
- **Owner 2026-12-13 (log):** product is multi-user; `local-offline` stays single-user local model runner; shared services follow signed-in `user_id`.
- **D-19:** email + password accounts; Google button unwired on login.
- Do not flip `reviewed_by_owner`.

## Gotchas
- Restart `DOCKER_CONTEXT=default ./scripts/run` so T-105 is loaded.
- Flutter must hot-restart (or rebuild) to get `endSession` + ticket path.
- A leftover `active` session still 409s until History End or `POST /sessions/{id}/end`.
- Flutter SDK: `/home/ahmed-asif/develop/flutter/bin/flutter`.

## Immediate next steps
1. Hot-restart Flutter and start Talk once (API must be the T-105 process).
2. **T-099 / owner:** Words, Scenarios, Timed talk, Week exit ratings.
3. **T-081** card review. **T-055** device Talk over TLS.
