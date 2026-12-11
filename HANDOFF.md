# HANDOFF

> **Updated:** 2026-12-11 · **Phase:** P2 (**T-081** open) + **PL** (T-055 open) · **P4 gate 1 approved** · **T-100 done** · **Next code:** none until gate 2

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only writer of observations, mastery, and profile memory (ADR-002). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**P4 architecture is written (T-085).** ADR-026 (CEFR-J/Octanove at bootstrap, simplemma in the analysis worker only), ADR-027 (migration 010, per-user lexicon, FSRS behind `learner/vocab_schedule.py`), ADR-028 (scenarios, timed talk that silence does not end, weekly summary off the analysis job). **S8 fail:** control show rate 0.20 `[M]` vs 0.10; the owner delegated the eight ratings and the agent rubric scored 3/8 meaning-kept and better. **FR-027 is not built. T-093 is dropped.** **S5b fail** (T-087): P3 has no phoneme verdicts. Gate 2 is still required. P2 (T-081) and PL (T-055) stay open. **T-100 done:** web Practice records a spoken item (16 kHz WAV, 30 s) and posts the existing attempt. Flutter Practice is still typed.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `DECISIONS.md` ADR-026…028 and doc 10 §12. Methodology: doc 05 §9.

## Decisions that matter now
- **P4 gate 1:** ACCEPTED. **Gate 2** ("approve P4 for code") is not given. Do not start T-088.
- **No better-way stage.** A retry of FR-027 needs a new decision. S8 per-sentence time is mean 1.948 s `[M]`.
- **Lexicon Established** is not Mastered (D-09 unchanged). The owner keeps a candidate before it is scheduled.
- **P2:** T-081 is not done. Cards count for mastery only after the owner sets `reviewed_by_owner`.

## Gotchas
- Do not flip `reviewed_by_owner` in code. Do not render card `incorrect`, `fix`, or `keyed`.
- Practice mic capture must not call `float32ToPcm16Frames` (Talk's shared sample carry). Use `float32ToPcm16Samples`.
- The eight S8 judgments in `spikes/out/s8/ratings.csv` are agent judgments. The owner may replace them. Do not describe them as a blind owner rating.
- Do not stage `mobile/android/build.gradle.kts`, `Untitled`, or stray `evals/reports/p1-eval-*` dumps.
- Spike recordings for S5b stay in `~/.local/share/english_coach/recordings/s5/`.
- Flutter SDK: `/home/ahmed-asif/develop/flutter/bin/flutter`. Code after gate 2: `composer-2.5` (D-10).

## Immediate next steps
1. **Owner:** gate 2 if this architecture should be built. Veto ADR-026…028 or the S8 rating cells if you disagree.
2. After gate 2, first code is **T-088** (migration 010 + Learner lexicon writes), then **T-089** (word lists). **T-091/T-092** wait for the two-week P2 trial.
3. **Owner (T-081):** read the eight cards; two weeks of Practice. **T-055:** device Talk → Review; Compose smoke when Docker is up.
4. Flutter Practice is still a typed answer. A mic there would be a new task (the Talk `record` plugin already exists).
