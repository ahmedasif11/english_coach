# HANDOFF

> **Updated:** 2026-11-13 · **Phase:** P1 · **P0 exit:** D-13

## Project in one paragraph
Offline, free, voice-first English coach. **Learner Model** (evidence → mastery) is the only state writer. **Conversation** (no live correction) + **Practice** (P2). Stack: Ollama, local ASR/TTS, SQLite, FastAPI + Next.js static export (D-11/ADR-014). Personal data in `~/.local/share/english_coach/` only. HW: i5-11320H, 14 GB RAM, CPU.

## Where we are
**P0 done (D-13).** **T-013…T-024 done.** Latest: T-024 grammar stages 4–6 (`backend/app/analysis/grammar.py` + ported `gec_diff.py`). Per learner sentence (filler-stripped `text_display`, 3–60 words): 3 corrector samples (temps 0/0.5/0.5, seeds 42–44, conversation `num_ctx` 4096) → code diff → style/spelling-variant drop → pair voting → one type-classifier call per edit → stage 6 confirm (≥2/3 votes, valid type, allow-list, ASR span conf ≥0.7 `[E]`; typed turns exempt; ASR-B-skipped turns need known conf). Stage-6 checkpoint holds findings with `tier`, `category_id`, `concept_id`, `confirmed_by`/`demoted_by`, `confidence = votes/3` `[E]`, `span_conf`, `divergence_support`, offsets into `text_display`. **No DB writes**: T-025 persists them. `gec` = ok / partial / skipped. **401** passed + 1 skipped. Implemented by composer-2.5; review fixed span-conf indexing, divergence mapping, partial-failure loss and M-edit offsets. **Never run on real Ollama yet.**

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` P1 table + T-024 brief (shape of the stage-6 findings) → 4. doc 08 §4 as-built, doc 05 §3.1, doc 09 `observation` → 5. `backend/app/analysis/grammar.py` (`run_grammar_stage6`), `backend/app/learner/service.py` (`add_observations`), `backend/app/jobs/analyze.py`.

## Decisions that matter now
- **DECISIONS 2026-11-13:** coarse category → concept map (`content/concepts/grammar_map.yaml`) with 6 catch-all concepts; US/UK spelling = style; analysis shares `num_ctx` with live; Ollama down → grammar skipped, job continues. Divergence-only errors (ASR-A repaired, only ASR-B shows) are **not** findings yet — open gap for T-025/T-033.
- **D-13:** filter false divergence before surfacing; no pronunciation stage 9 in P1.
- **D-10:** code tasks → Composer family (T-020…T-024 by composer-2.5, reviewed here).
- **ADR-013:** pre-warm and turns share `num_ctx`; block truncation, never a sliding window.
- **ADR-005:** live models in-process; only ASR-B in a subprocess. Analysis holding the profile → live start gets ModelUnavailable → WS 1013.

## Gotchas
- `export PATH="$HOME/.local/bin:$PATH" UV_PYTHON="$HOME/.local/bin/python3.12"`; pytest under `timeout 180`, then `pgrep -af pytest`.
- Tests build settings with `load_settings().model_copy(update=...)`, never bare `Settings()`. Session-scoped guard in `backend/tests/conftest.py` fails the suite if the real data dir changes.
- `AnalyzeDeps` now needs `gec_prompts`, `grammar_map`, `grammar`, `grammar_runtime` (see `test_job_runner.py` helper). `load_grammar_runtime(grammar_seeds=…)` raises ConfigError if temps/seeds lengths differ or `num_ctx` is missing.
- Stage 4 checkpoints once at the end; a crash re-runs the whole stage. Progress moves per sentence.
- NFR-006 risk: S3 measured ≈8.3 s/sentence for 3 samples `[M]`, plus classifier calls → a 10-min session may exceed 10 min. Measure in T-033.
- Unit test for the backend diff is `test_analysis_gec_diff.py` (name `test_gec_diff` is taken by `tests/spikes/`).
- Server returns to `listening` as soon as audio is sent; the client must hold capture until playback ends (T-028).
- Silero not downloaded yet: `scripts/fetch_speech_models --only silero`.

## Immediate next steps
1. **T-025** stages 7–8, 10–11: expand the brief first (fluency metrics, vocab basic, persist stage-6 findings through `learner.add_observations` with `detail.confirmed_by`, recurrence promotion, Review builder), then delegate to composer.
2. **T-035** export/delete before T-030; export must skip tombstoned facts.
3. **Owner smoke (optional now):** one real session with Ollama running, to see the first real grammar findings and analysis time in the job payload (`stages.4.result.totals.llm_ms`).
