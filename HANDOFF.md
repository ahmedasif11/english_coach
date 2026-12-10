# HANDOFF

> **Updated:** 2026-12-10 · **Phase:** P2 (**T-081** next) + **PL** (T-055 open) · **P0 exit:** D-13

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only state writer. Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-080 done** (`7b67665`): Flutter Today, Practice, and Progress. Review **Practise this** only when `practise.concept_id` is set. Teach shows `examples.correct` only. Spoken practice is typed JSON. `flutter test` **19** passed `[M]`. No device run. **T-055** not closed.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` brief **T-081** → 4. ROADMAP P2 exit, doc 12 §1.1, doc 10 §11.6.

## Decisions that matter now
- **P2:** approved. Code tasks: `composer-2.5` (D-10). T-081 adds no features.
- **Planner:** no LLM. Item status values are `open | accepted | skipped | done | expired`.
- **Cards:** mastery fold still ignores card-derived evidence until the owner sets `reviewed_by_owner`. That flag stays false until the owner edits it.

## Gotchas
- Do not flip `reviewed_by_owner` in code.
- Do not render card `incorrect`, `fix`, or `keyed` in the client.
- Do not stage `mobile/android/build.gradle.kts` (owner compileSdk bump), `Untitled`, or `evals/reports/`.
- `GET /learner/metrics` words come from `metrics_json.fluency.words` (0 when that block is absent).
- Flutter SDK: `/home/ahmed-asif/develop/flutter/bin/flutter`.

## Immediate next steps
1. **T-081** — P2 exit evidence (AC-4/5/6). No features. Do not close unless every exit line has evidence.
2. **T-055** (owner): device Talk → Review; Compose smoke when Docker is up.
