# HANDOFF

> **Updated:** 2026-12-13 · **Phase:** P4 code in, exit open · **Next:** T-099 · **P2** T-081 open · **PL** T-055 open

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only writer of observations, mastery, and profile memory (ADR-002). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-091…T-098 done (2026-12-13).** Due lexicon items are Today recommendations and a one-sentence practice (`736018d`). Conversation can nudge a kept lemma; a qualifying use updates status (`f34e86a`). `GET /api/v1/summary/week` copies stored facts; prose is the template (`f276c36`). Web (`9abdee5`, scenario handoff `96b60a6`) and Flutter (`8feb6e0`) have Words, Scenarios, Timed talk, Week, and the P4 Review fields. The owner started this before the T-081 trial ended, so AC-5 is mixed with lexicon practice. **T-099** is not run. No browser pass (port 8765 was down). Full pytest was not re-run in this session.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` (T-099) → 4. ROADMAP P4 exit criteria

## Decisions that matter now
- **Owner 2026-12-13:** build the remaining approved P4 tasks before the T-081 trial ends. T-081 and T-055 stay open.
- **No better-way stage.** S8 control show rate 0.20 `[M]` vs 0.10.
- Weekly summary does not call a model in production. The number check and an injectable hook exist.
- Do not flip `reviewed_by_owner`.

## Gotchas
- Do not commit CSVs/tsv from the data dir.
- Leave unstaged: `mobile/android/build.gradle.kts`, `Untitled`, stray `evals/reports/p1-eval-*`.
- Flutter SDK: `/home/ahmed-asif/develop/flutter/bin/flutter`.
- `propose_lexicon` still stops at 8 existing `proposed` rows for the user.
- Timed talk must not use `TurnPolicy`. Web timed talk ignores a `session` query param; a scenario talk must keep `?session=`.
- `lexicon_est_min` is 5 and `need.lexicon_due` is 0.6 in `config/app.yaml` `[E]`.

## Immediate next steps
1. **T-099 / owner:** use the new Words, Scenarios, Timed talk, and Week screens; the exit ratings are still yours.
2. **T-081:** card review. The two-week Practice trial now overlaps lexicon behaviour.
3. **T-055:** device Talk → Review over TLS; Compose smoke when Docker is up.
