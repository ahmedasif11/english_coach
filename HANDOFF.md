# HANDOFF

> **Updated:** 2026-12-11 · **Phase:** P4 gate 2 approved · **Next:** brief T-094 · **P2** T-081 open · **PL** T-055 open

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only writer of observations, mastery, and profile memory (ADR-002). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-090 done (2026-12-11):** stage 8 keeps `voc.v1` and adds ≤ 8 lexicon candidates (gaps first) plus `resources_missing`. Stage 10 calls `propose_lexicon`. Gap lemmas are the six existing phrases. `simplemma` / `wordfreq` stay inside `analysis/vocab.py`. Trailing punctuation is stripped before the lemma lookup. **35** pytest `[M]`; ruff clean. L1-insertion and extra circumlocution strings are not listed in the docs, so they are not captured. **T-091** and **T-092** still wait for the T-081 trial.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` (T-094 row) → 4. ADR-028, doc 10 §12.3

## Decisions that matter now
- **`lemma_band.tsv` only** in the running app; bootstrap is the sole writer of `resources/cefrj/`.
- **No better-way stage.** S8 control show rate 0.20 `[M]` vs 0.10.
- **T-091 and T-092** wait for the T-081 two-week trial. **T-094** can be briefed now.

## Gotchas
- Do not commit CSVs/tsv from the data dir; refuse writes inside the git repo.
- Do not flip `reviewed_by_owner`. Leave unstaged: `mobile/android/build.gradle.kts`, `Untitled`, stray `evals/reports/p1-eval-*`.
- Flutter SDK: `/home/ahmed-asif/develop/flutter/bin/flutter`.
- `propose_lexicon` still stops at 8 existing `proposed` rows for the user. Stage 8 may return 8 that the service stores only in part.

## Immediate next steps
1. Brief **T-094** (five scenarios). Do not start T-091 until the owner ends the two-week Practice trial.
2. **Owner (T-081):** read the eight cards; two weeks of Practice.
3. **T-055:** device Talk → Review over TLS; Compose smoke when Docker is up.
