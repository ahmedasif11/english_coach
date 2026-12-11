# HANDOFF

> **Updated:** 2026-12-11 · **Phase:** P4 gate 2 approved · **Next:** T-090 (blocked) · **P2** T-081 open · **PL** T-055 open

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only writer of observations, mastery, and profile memory (ADR-002). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-089 done (2026-12-11):** `scripts/build_lemma_band.py` fetches CEFR-J + Octanove CSVs into `{data_dir}/resources/cefrj/`, builds `lemma_band.tsv` + `SHA256SUMS`; `scripts/bootstrap` calls it after `uv sync`. Main deps `wordfreq` and `simplemma` (no `backend/` imports yet). `content/ATTRIBUTION.md` added. **12** pytest in `test_lemma_band.py` `[M]`; live fetch **8690** lemmas. **T-090** next but still **blocked** until briefed.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` (T-090 when brief exists) → 4. ADR-026, doc 08 §4.3

## Decisions that matter now
- **`lemma_band.tsv` only** in the running app; bootstrap is the sole writer of `resources/cefrj/`.
- **No better-way stage.** S8 control show rate 0.20 `[M]` vs 0.10.
- **T-091 and T-092** wait for the T-081 two-week trial.

## Gotchas
- Do not commit CSVs/tsv from the data dir; refuse writes inside the git repo.
- Do not flip `reviewed_by_owner`. Leave unstaged: `mobile/android/build.gradle.kts`, `Untitled`, stray `evals/reports/p1-eval-*`.
- Flutter SDK: `/home/ahmed-asif/develop/flutter/bin/flutter`.

## Immediate next steps
1. Brief **T-090**, then stage 8 (`simplemma` / `wordfreq` only in analysis worker).
2. **Owner (T-081):** read the eight cards; two weeks of Practice.
3. **T-055:** device Talk → Review over TLS; Compose smoke when Docker is up.