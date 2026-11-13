# HANDOFF

> **Updated:** 2026-11-13 · **Phase:** P1 · **P0 exit:** D-13

## Project in one paragraph
Offline, free, voice-first English coach. **Learner Model** (evidence → mastery) is the only state writer. **Conversation** (no live correction) + **Practice** (P2). Stack: Ollama, local ASR/TTS, SQLite, FastAPI + Next.js static export (D-11/ADR-014). Personal data in `~/.local/share/english_coach/` only. HW: i5-11320H, 14 GB RAM, CPU.

## Where we are
**P0 done (D-13).** **T-013…T-023 done.** Latest: T-022 conversation engine (`backend/app/conversation/`, `voice/chunker.py`). The backend live path is now complete: speech → ASR-A → coach reply streamed as captions + TTS audio over the WebSocket. `ConversationEngine` plugs into `VoiceLoop` through `reply` + `on_start`/`on_close` hooks; `main.py` wires it. Start: Brief built once (stored in `session.brief_json`, reused byte-for-byte on reconnect), acquire `conversation_llm` + `tts_coach`, background pre-warm, template greeting on a fresh session (coach idx 0). Reply: coach row inserted before the LLM call, deltas → chunker (≥6 words) → TTS consumer → `audio` tag + binary under one lock → `coach_done` → `metrics`. Frame `turn` = coach idx. **368** passed + 1 skipped. Implemented by composer-2.5; review added a first-token timeout with one retry, catch-all TTS degrade, and an Ollama stats reset.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` P1 table + the brief for the next task → 4. doc 10 §6 as-built (T-021/T-022 frames), doc 08 §2 as-built → 5. `backend/app/conversation/engine.py`, `backend/app/voice/loop.py`.

## Decisions that matter now
- **D-13:** filter false divergence before surfacing; no pronunciation stage 9 in P1. T-033 remeasures the false-candidate rate on the owner set.
- **D-10:** code tasks → Composer family (T-020…T-022 by composer-2.5, reviewed here).
- **ADR-013:** pre-warm and turns must share `num_ctx` (else Ollama reloads and drops the cache); block truncation, never a sliding window. Rolling summary not built.
- **ADR-005:** live models in-process; only ASR-B in a subprocess. Neither VoiceLoop nor the engine calls `use_profile`; analysis holding the profile → ModelUnavailable → WS 1013.
- **Models:** qwen3:4b-instruct (one loaded entry for both LLM roles); Parakeet ASR-A; wav2vec2 ASR-B; Kokoro TTS (24 kHz); Silero VAD.

## Gotchas
- `export PATH="$HOME/.local/bin:$PATH" UV_PYTHON="$HOME/.local/bin/python3.12"`; pytest under `timeout 180`, then `pgrep -af pytest`.
- Tests build settings with `load_settings().model_copy(update=...)`, never bare `Settings()`. Session-scoped guard in `backend/tests/conftest.py` fails the suite if the real data dir changes.
- API tests: `TestClient(app, base_url="http://127.0.0.1:8765")` + header `X-Coach-Token: app.state.api_token`. VoiceLoopFactory is now `(session_id, emit, emit_audio)`.
- Conversation fakes: `ScriptedFakeLLM`, `HangingStreamLLM`, `FakeTTS(fail=…, runtime_fail=…)` in `providers/fakes.py`.
- The server returns to `listening` as soon as audio is sent; the client must hold capture until playback ends (T-028). `_CLOSE_TASK_WAIT_S` is 70 s, so `end` during a reply can wait that long in the worst case.
- Session end is two transactions. A crash between them leaves `analyzing` with no job.
- Hands-free VAD runs on the event loop per 20 ms frame; real Silero cost unmeasured. Silero not downloaded yet: `scripts/fetch_speech_models --only silero`.
- AudioStore still defaults to `.opus`; the voice loop passes `suffix="wav"` explicitly.

## Immediate next steps
1. **T-024** grammar stages 4–6: expand the brief first (doc 08 §4–4.1, S3 contract), then delegate to composer.
2. **T-035** export/delete before T-030; export must skip tombstoned facts.
3. **Owner smoke (optional now, required by T-034):** run the live loop with Ollama + Kokoro and read `tts_first_ms` p50 from `turn.latency_json` (AC-1 ≤ 6 s).
4. Known gap (T-021): during post-`end` analysis streaming the socket still holds the live slot (SESSION_BUSY instead of MODEL_UNAVAILABLE). Harmless in P1.
