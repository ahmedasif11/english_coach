# HANDOFF

> **Updated:** 2026-12-11 · **Phase:** P4 gate 2 approved · **Doing:** T-088 · **P2** T-081 open · **PL** T-055 open

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only writer of observations, mastery, and profile memory (ADR-002). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**Owner approved P4 for code (gate 2) on 2026-12-11.** ADR-026…028 are unchanged. **T-088** is the first code task: migration 010 and the Learner methods in doc 10 §12.1. FR-027 is not built (S8 fail). T-093 is dropped. S5b fail: P3 has no phoneme verdicts. P2 (T-081) and PL (T-055) stay open. T-100 and T-101 done: spoken practice records a 16 kHz WAV. No device or browser mic pass.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` brief T-088 → 4. doc 10 §12.1, doc 09 migration 010, ADR-027, doc 05 §9.1

## Decisions that matter now
- **P4 gate 2:** ACCEPTED 2026-12-11 ("approve P4 for code"). Implementer `composer-2.5` (D-10).
- **No better-way stage.** S8 control show rate 0.20 `[M]` vs 0.10.
- **Lexicon Established** is not Mastered (D-09). The owner keeps a candidate before it is scheduled.
- **T-091 and T-092** wait for the T-081 two-week trial.
- **P2:** cards count for mastery only after the owner sets `reviewed_by_owner`.

## Gotchas
- Do not flip `reviewed_by_owner`. Do not render card `incorrect`, `fix`, or `keyed`.
- Practice mic capture uses `float32ToPcm16Samples`, not `float32ToPcm16Frames`.
- The eight S8 judgments in `spikes/out/s8/ratings.csv` are agent judgments. The owner may replace them.
- Do not stage `mobile/android/build.gradle.kts`, `Untitled`, or stray `evals/reports/p1-eval-*` dumps.
- Spike recordings for S5b stay in `~/.local/share/english_coach/recordings/s5/`.
- Flutter SDK: `/home/ahmed-asif/develop/flutter/bin/flutter`.
- T-088 does not add HTTP routes, stage 8, practice items, or planner due items.

## Immediate next steps
1. **T-088** (`composer-2.5`): migration 010 + Learner methods in doc 10 §12.1. Then **T-089** (word lists).
2. **Owner (T-081):** read the eight cards; two weeks of Practice.
3. **T-055:** device Talk → Review over TLS; Compose smoke when Docker is up.
