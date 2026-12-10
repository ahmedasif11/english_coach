# HANDOFF

> **Updated:** 2026-12-10 · **Phase:** P2 (T-067 next) + **PL** (T-055 open) · **P0 exit:** D-13

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only state writer. Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**P2 is in progress.** **T-066 is done** (migration 008, `text_live` clean + history/caption reads). **T-067** not started. **T-034 is done.** **T-055 is not closed.** The running app still stores learner audio until T-076.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` brief **T-067** → 4. doc 08 §2.2 (prompt, repeat filter, nudge).

## Decisions that matter now
- **P2:** approved. Implementer for code is `composer-2.5` (D-10).
- **ADR-025:** `text_live` for conversation only; analysis never reads it (static test in `test_text_live.py`).
- **ADR-024:** accepted. Code is T-076, not earlier.
- **ADR-023:** postponed. Do not add Gemini.
- **T-055:** device Talk → Review over TLS, live `compose_smoke`, Play Store. Do not mark PL done.

## Gotchas
- Run **`python -m backend.migrate`** to apply migration **008** (`text_live`) before exercising live captions on an existing DB.
- T-069 adds migration **009** (P2 tables).
- `deploy/env`, `mobile/build/`, and untracked eval reports stay unstaged.
- Review still plays stored audio until T-076.

## Immediate next steps
1. Implement **T-067** (tests first). Do not bundle T-068+ in the same task.
2. **T-055** stays owner work. Run **`bash scripts/compose_smoke`** when Docker is up.