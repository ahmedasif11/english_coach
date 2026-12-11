# HANDOFF

> **Updated:** 2026-12-11 · **Phase:** P4 gate 2 approved · **Doing:** T-089 · **P2** T-081 open · **PL** T-055 open

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only writer of observations, mastery, and profile memory (ADR-002). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-088 done (2026-12-11):** Alembic **010** (five P4 tables, `session.scenario_id`, `timed_talk` mode, lexicon activity/columns), `learner/vocab_schedule.py` (only `fsrs` importer), Learner lexicon/scenario/timed-talk/weekly methods, export + delete-all scoped per user. **12** pytest in `test_learner_lexicon.py` + single-writer scan `[M]`. No HTTP routes yet. **T-089** is next (bootstrap word lists). P2 (T-081) and PL (T-055) stay open.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` brief T-089 → 4. ADR-026, doc 08 §4.3

## Decisions that matter now
- **FSRS:** `fsrs` 6.x uses `Card` / `Rating` / `Scheduler` — wrapped as `VocabCard` / `VocabRating` in `vocab_schedule.py` (ADR-027).
- **No better-way stage.** S8 control show rate 0.20 `[M]` vs 0.10.
- **Lexicon Established** is not Mastered (D-09).
- **T-091 and T-092** wait for the T-081 two-week trial.

## Gotchas
- New `Card()` from fsrs has `due` and `state` but `stability` stays null until the first `review_card`.
- Do not flip `reviewed_by_owner`. Do not stage `mobile/android/build.gradle.kts`, `Untitled`, or stray `evals/reports/p1-eval-*` dumps.
- Flutter SDK: `/home/ahmed-asif/develop/flutter/bin/flutter`.

## Immediate next steps
1. **T-089** (`composer-2.5`): CEFR-J/Octanove bootstrap, `wordfreq`, lemmatizer (no runtime network).
2. **Owner (T-081):** read the eight cards; two weeks of Practice.
3. **T-055:** device Talk → Review over TLS; Compose smoke when Docker is up.