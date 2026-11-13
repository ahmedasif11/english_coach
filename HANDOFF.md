# HANDOFF

> **Updated:** 2026-11-13 · **Phase:** P1 · **P0 exit:** D-13

## Project in one paragraph
Offline, free, voice-first English coach. **Learner Model** (evidence → mastery) is the only state writer. **Conversation** (no live correction) + **Practice** (P2). Stack: Ollama, local ASR/TTS, SQLite, FastAPI + Next.js static export (D-11/ADR-014). Personal data in `~/.local/share/english_coach/` only. HW: i5-11320H, 14 GB RAM, CPU.

## Where we are
**P0 done (D-13).** **T-013…T-017 done:** FastAPI skeleton, storage 001, provider adapters, **ModelManager** (`models_mgr/`, profiles `live`/`analysis`, ref-counted acquire/release, LRU eviction on `est_rss_mb`), ASR-B subprocess worker (T-016b), and **job runner** (`backend/app/jobs/`, T-017): `JobRunner` over the existing `job` table — `enqueue/get/cancel/register/start/stop`, one job at a time, max 3 attempts (non-retryable `CoachError` fails at once), crash recovery (`running` → `queued`, or `failed` "interrupted" at 3 attempts), cancel between stages, `JobContext.checkpoint/progress/is_cancelled/is_stopping`. `analyze_session` runs stub stages 1–8, 10, 11 (no 9, D-13). Lifespan now opens the DB (`app.state.db` = sessionmaker) and starts/stops the runner. **236** passed + 1 skipped smoke `[M]`.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` P1 table + brief of the task you pick → 4. `backend/app/jobs/` (T-018/T-023) → 5. doc 10 §5 (REST).

## Decisions that matter now
- **D-13:** filter false divergence before surfacing; no pronunciation stage 9 in P1.
- **D-10:** code tasks → Composer family.
- **ADR-005:** live models in-process; only ASR-B wav2vec2 in a subprocess; runner runs one job at a time.
- **Models:** qwen3:4b-instruct (one loaded entry for both LLM roles); Parakeet ASR-A; wav2vec2 ASR-B; Kokoro TTS.

## Gotchas
- `export PATH="$HOME/.local/bin:$PATH" UV_PYTHON="$HOME/.local/bin/python3.12"`.
- Run pytest under `timeout 120`; T-017 first shipped with a lost-wakeup hang (fixed in 77c6e40, regression tests added). Check `pgrep -af pytest` for orphans.
- `analyze_session` stage keys are numeric strings `"1"…"11"`; T-023 may rename to descriptive names — safe now, no real checkpoints exist yet.
- `JobRunner.enqueue/get/cancel` are sync DB calls: call them from sync FastAPI endpoints (threadpool) or wrap in `asyncio.to_thread` in T-018.
- ModelManager holds `asyncio.Lock` during loads (blocks other acquires — OK in P1).
- Analysis budget 5000 MB: idle ASR-B must be evicted before loading LLM (1300+3860>5000).
- `silero_vad.onnx` not in fetch script yet — before T-020.
- ASR-B test fake lives in `models_mgr/workers/fake_target.py` (spawn children must import it).

## Immediate next steps
1. **T-018** REST P1 — write brief from doc 10 §5 (health incl. model + job status, profile, sessions, `GET /jobs/{id}`, enqueue `analyze_session` on session end).
2. **T-019** learner service v1 (unblocked).
3. **T-023** analysis stages 1–3 (unblocked; brief exists).
4. Fetch Silero VAD in bootstrap before voice loop (T-020).
