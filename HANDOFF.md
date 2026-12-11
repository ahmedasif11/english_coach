# HANDOFF

> **Updated:** 2026-12-11 · **Phase:** P2 (**T-081** open) + **PL** (T-055 open) · **P4 gate 1 approved** · **T-084 done** · **T-087 done (S5b fail)** · **Next code:** none until gate 2

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only writer of observations, mastery, and profile memory (ADR-002). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**P4 gate 1 approved.** **T-084 done:** doc 05 §9.1–§9.5 (lexicon, five scenarios, timed talk, one retell, better ways, weekly summary). Lexicon events and structure markers are not §6 observations. Numbers are `[E]` (DECISIONS 2026-12-11; owner may veto). Doc 04: FR-029 → P4, FR-059 → P3, FR-036 and FR-061 → P5. **T-087 done:** S5b fail on ZIPA and POWSM (precision 0.34 and 0.30, careful false-alarm 0.77 `[M]`). P3 has no phoneme verdicts. **T-085** waits for spike S8 (T-086). **Gate 2** is still required after T-085. P2 (T-081) and PL (T-055) stay open. Eight cards still `reviewed_by_owner: false`.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` briefs **T-086** and **T-087**. Methodology: doc 05 §9.

## Decisions that matter now
- **P4 gate 1:** ACCEPTED. Code stays blocked until gate 2.
- **Lexicon Established** is not Mastered (D-09 unchanged). Owner keeps a candidate before it is scheduled.
- **P2:** T-081 is not done. Cards count for mastery only after the owner sets `reviewed_by_owner`.

## Gotchas
- Do not flip `reviewed_by_owner` in code. Do not render card `incorrect`, `fix`, or `keyed`.
- Do not stage `mobile/android/build.gradle.kts`, `Untitled`, or stray `evals/reports/p1-eval-*` dumps.
- Spike recordings for S5b stay in `~/.local/share/english_coach/recordings/s5/`.
- Flutter SDK: `/home/ahmed-asif/develop/flutter/bin/flutter`. Spikes and code: `composer-2.5` (D-10).

## Immediate next steps
1. **T-086:** live run done. Control show rate 0.20 `[M]` vs 0.10 bar. Latency mean 1.948 s, p50 1.870 s, p95 2.194 s `[M]` (n=60). Owner rates the 8 shown rows in `spikes/out/s8/ratings.csv`. **T-087 done** (S5b fail; P3 stays off phoneme verdicts).
2. **T-085** after T-086: P4 architecture. Then owner gate 2 before any code.
3. **Owner (T-081):** read the eight cards; two weeks of Practice. **T-055:** device Talk → Review; Compose smoke when Docker is up.
