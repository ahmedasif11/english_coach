# HANDOFF

> **Updated:** 2026-12-12 · **Phase:** P4 gate 2 approved · **Next:** T-091 after the T-081 trial · **P2** T-081 open · **PL** T-055 open

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only writer of observations, mastery, and profile memory (ADR-002). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-095 done (2026-12-12):** a `timed_talk` session keeps one learner turn until `end_turn` or 60/90/120 s (default 90). Silence does not end it. Close text is "Thanks. I'll review that talk." No conversation LLM. Stage 8 adds point/reason/example markers; a retell stores `retell_delta` as this row minus the original. Three prompts under `content/timed_talk/` stay `reviewed_by_owner: false`. A digits-only token counts as an example; a capitalised name does not. **69** pytest `[M]`; ruff clean. The web screen is still T-097. **T-091** and **T-092** still wait for the T-081 trial.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` (T-091 row, still blocked) → 4. doc 10 §12.2

## Decisions that matter now
- **`lemma_band.tsv` only** in the running app; bootstrap is the sole writer of `resources/cefrj/`.
- **No better-way stage.** S8 control show rate 0.20 `[M]` vs 0.10.
- **T-091 and T-092** wait for the T-081 two-week trial. Do not flip `reviewed_by_owner`. Unreviewed scenarios and timed-talk prompts still start.

## Gotchas
- Do not commit CSVs/tsv from the data dir; refuse writes inside the git repo.
- Do not flip `reviewed_by_owner`. Leave unstaged: `mobile/android/build.gradle.kts`, `Untitled`, stray `evals/reports/p1-eval-*`.
- Flutter SDK: `/home/ahmed-asif/develop/flutter/bin/flutter`.
- `propose_lexicon` still stops at 8 existing `proposed` rows for the user. Stage 8 may return 8 that the service stores only in part.
- Timed talk must not use `TurnPolicy` (its `max_utterance_ms` is 30000). `speak_close` must not call `engine.start`.

## Immediate next steps
1. **Owner (T-081):** read the eight cards; two weeks of Practice. Scenarios and timed talks are playable; they do not count toward the P4 exit rating until you read them. T-091 starts only after you end that trial.
2. **T-055:** device Talk → Review over TLS; Compose smoke when Docker is up.
3. After the trial: brief and implement **T-091** (FSRS practice). Do not start it before then.
