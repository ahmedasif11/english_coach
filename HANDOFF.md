# HANDOFF

> **Updated:** 2026-11-11 · **Phase:** P1 · **P0 exit:** D-13

## Project in one paragraph
Offline, free, voice-first English coach. **Learner Model** (evidence → mastery) is the only state writer. **Conversation** (no live correction) + **Practice** (P2). Stack: Ollama, local ASR/TTS, SQLite, FastAPI + Next.js static export (D-11/ADR-014). Personal data in `~/.local/share/english_coach/` only. HW: i5-11320H, 14 GB RAM, CPU.

## Where we are
**P0 done (D-13).** **T-013…T-016 done:** FastAPI skeleton, storage 001, provider adapters, **ModelManager** (`backend/app/models_mgr/`) — profiles `live`/`analysis` from `config/models.yaml`, ref-counted `acquire`/`release`, shared Ollama LLM entry, LRU idle eviction vs `est_rss_mb` budgets, `health()`/`shutdown()`; lifespan sets `app.state.model_manager` without eager loads. **T-016b done:** `asr_b` → `AsrWorkerClient` (spawn subprocess, dict-only pipe IPC, offline guard before target import, timeout → `ProviderTimeout`, death → `ProviderUnavailable` + respawn on next call). **220** passed + 1 skipped smoke `[M]`.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` P1 table (T-017 row) + doc 08 §4 (jobs) → 4. `backend/app/storage/` → 5. `DECISIONS.md` ADR-005/008.

## Decisions that matter now
- **D-13:** filter false divergence before surfacing; no pronunciation stage 9 in P1.
- **D-10:** code tasks → Composer family.
- **ADR-005 (2026-11-11):** live models in-process; only ASR-B wav2vec2 moves to subprocess in T-016b.
- **Models:** qwen3:4b-instruct (one loaded entry for both LLM roles); Parakeet ASR-A; wav2vec2 ASR-B; Kokoro TTS.

## Gotchas
- `export PATH="$HOME/.local/bin:$PATH" UV_PYTHON="$HOME/.local/bin/python3.12"`.
- ModelManager holds `asyncio.Lock` during loads (blocks other acquires — OK in P1).
- Analysis budget 5000 MB: idle ASR-B must be evicted before loading LLM (1300+3860>5000) — covered in tests.
- `silero_vad.onnx` not in fetch script yet — before T-020.
- `app.state.db` still unwired; REST health for models is T-018.
- ASR-B test fake lives in `models_mgr/workers/fake_target.py` (spawn children must import it; not under `tests/`).
- Worker spawn cost logged as `startup_ms`; real torch startup not yet measured.

## Immediate next steps
1. **T-017** job runner — expand brief from doc 08 §4 first (SQLite queue, retry, resume, checkpoints).
2. **T-019** learner service v1 (unblocked).
3. Fetch Silero VAD in bootstrap before voice loop (T-020).
