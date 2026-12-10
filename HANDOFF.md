# HANDOFF

> **Updated:** 2026-12-10 · **Phase:** P2 approved (T-066 next) + **PL** (T-055 open) · **P0 exit:** D-13

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only state writer. Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**P2 is approved for code** (2026-12-10). Design is unchanged. Tasks are **T-066…T-081**; none are started. **T-034 is done.** **T-055 is not closed.** The running app still stores learner audio until T-076.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` brief **T-066** → 4. doc 08 §2.2 and doc 09 migration 008.

## Decisions that matter now
- **P2:** approved. Implementer for code is `composer-2.5` (D-10). This chat only planned.
- **ADR-024:** accepted. Code is T-076, not earlier.
- **ADR-023:** postponed. Do not add Gemini.
- **FR-029:** no design, no task.
- **T-055:** device Talk → Review over TLS, live `compose_smoke`, Play Store. Do not mark PL done.

## Gotchas
- Run **`python -m backend.migrate`** before using `topic_id` (migration 007). T-066 adds 008; T-069 adds 009 (all P2 tables, one migration).
- `deploy/env`, `mobile/build/`, and untracked eval reports stay unstaged.
- T-034 has no new measurement file.
- Review still plays stored audio until T-076.

## Immediate next steps
1. Switch to Composer and implement **T-066** (tests first). Do not start T-067 in the same turn.
2. **T-055** stays owner work. Run **`bash scripts/compose_smoke`** when Docker is up.
