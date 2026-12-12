# HANDOFF

> **Updated:** 2026-12-12 · **Phase:** P4 gate 2 approved · **Next:** brief T-095 · **P2** T-081 open · **PL** T-055 open

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only writer of observations, mastery, and profile memory (ADR-002). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-094 done (2026-12-12):** five scenarios under `content/scenarios/` (`reviewed_by_owner: false`). A conversation can start with `scenario_id` and `level` (`easier|default|harder`, stored as `plan_json.scenario_level`). The brief inserts `SCENARIO:` after `LEVEL:` and omits `TOPIC:`. Stage 11 may make one temperature-0 goal call under 570 s; a quote counts only as a case-sensitive substring of a learner `text_display` of ≥ 4 words. **29** pytest `[M]`; ruff clean. `GET /scenarios` is still T-097. **T-091** and **T-092** still wait for the T-081 trial.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` (T-095 row) → 4. ADR-028, doc 10 §12.4

## Decisions that matter now
- **`lemma_band.tsv` only** in the running app; bootstrap is the sole writer of `resources/cefrj/`.
- **No better-way stage.** S8 control show rate 0.20 `[M]` vs 0.10.
- **T-091 and T-092** wait for the T-081 two-week trial. `scenario_level` lives in `plan_json` (no new column). Unreviewed scenarios still start. Do not flip `reviewed_by_owner`.

## Gotchas
- Do not commit CSVs/tsv from the data dir; refuse writes inside the git repo.
- Do not flip `reviewed_by_owner`. Leave unstaged: `mobile/android/build.gradle.kts`, `Untitled`, stray `evals/reports/p1-eval-*`.
- Flutter SDK: `/home/ahmed-asif/develop/flutter/bin/flutter`.
- `propose_lexicon` still stops at 8 existing `proposed` rows for the user. Stage 8 may return 8 that the service stores only in part.

## Immediate next steps
1. Brief **T-095** (timed talk, markers, one retell). Do not start T-091 until the owner ends the two-week Practice trial.
2. **Owner (T-081):** read the eight cards; two weeks of Practice. The five scenarios are playable but do not count toward the P4 realism rating until you read them.
3. **T-055:** device Talk → Review over TLS; Compose smoke when Docker is up.
