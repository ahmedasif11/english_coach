# HANDOFF

> **Updated:** 2026-12-15 · **Phase:** P4 code in, exit open · **Next:** T-099 · **P2** T-081 open · **PL** T-055 open · **T-104 done** (`6cfb447`)

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only writer of observations, mastery, and profile memory (ADR-002). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-104 done** (`6cfb447`): Studio dark console + Reed voice instrument on web and Flutter. Presentation/chrome only — no API, route, WS, or teaching-copy change. Console bar is Today · Talk · Review. Flutter now renders `TalkSession.serverState` and has a History screen (NFR-014). Frontend **102** Vitest + typecheck + build `[M]`; `flutter test` **33** `[M]`. No live browser or device pass. **T-103** (`502bce2`) and **T-102** stay done. **T-099** is not run.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` (T-104, T-099) → 4. DECISIONS section C 2026-12-13 multi-user log line

## Decisions that matter now
- **T-104 identity:** Studio dark (`#16130F` ground, amber `#E8A33D` accent); Reed maps idle/listening/thinking/speaking; Google button stays a no-op.
- **Owner 2026-12-13 (log):** product is multi-user; `local-offline` stays single-user local model runner; shared services follow signed-in `user_id` (T-103).
- **D-19:** email + password accounts; Google button unwired on login.
- Do not flip `reviewed_by_owner`.

## Gotchas
- Restart `./scripts/run` so migration 011 runs if the DB predates T-102.
- Rebuild static web (`cd frontend && pnpm build`) so FastAPI serves the Studio `frontend/out`.
- Flutter SDK: `/home/ahmed-asif/develop/flutter/bin/flutter`.
- Review focus items have no confidence field — do not invent chips.
- Unrelated uncommitted files may still exist: `mobile/android` cleartext/compileSdk, `evals/reports/*`.

## Immediate next steps
1. Say **run** for a live browser + Android pass of Studio.
2. **T-099 / owner:** Words, Scenarios, Timed talk, Week exit ratings.
3. **T-081** card review. **T-055** device Talk over TLS.
