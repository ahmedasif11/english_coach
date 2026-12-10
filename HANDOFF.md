# HANDOFF

> **Updated:** 2026-12-10 · **Phase:** P2 (**T-079** next) + **PL** (T-055 open) · **P0 exit:** D-13

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only state writer. Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-078 done** (`d02bfdf`, `2384c28`): deterministic planner and `/api/v1` progress reads. `GET /plan/today` returns at most three items, each with one templated reason. Accept, skip, analysis done, and practice end/verdict mark the plan stale; rebuild keeps `done` / `skipped` / `accepted` and stays inside the remaining minute budget. **11** planner pytest + **2** OpenAPI tests `[M]`. Real-use half of AC-5 is still T-081. **T-055** not closed.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` brief **T-079** → 4. doc 07 §10 demo path and doc 10 §11.5 (routes are live).

## Decisions that matter now
- **P2:** approved. Code tasks: `composer-2.5` (D-10).
- **Planner:** no LLM. Numbers live in `config/app.yaml` `planner:` (`[E]`).
- **Cards:** mastery fold still ignores card-derived evidence until **T-081** owner review. The simulated-learner test flips `reviewed_by_owner` only on its DB row.

## Gotchas
- `reviewed_by_owner: false` on all eight grammar cards — do not flip in code.
- Do not load the analysis LLM beside ASR-B on a practice attempt.
- Do not stage `mobile/`, `Untitled`, or `evals/reports/`.
- `GET /learner/metrics` words come from `metrics_json.fluency.words` (0 when that block is absent).

## Immediate next steps
1. **T-079** — web Today / Practice / Progress; enable Review "Practise this".
2. **T-080** — the same three screens in Flutter.
3. **T-055** (owner): device Talk → Review; Compose smoke when Docker is up.
