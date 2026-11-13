# HANDOFF

> **Updated:** 2026-11-13 · **Phase:** P1 · **P0 exit:** D-13

## Project in one paragraph
Offline, free, voice-first English coach. **Learner Model** (evidence → mastery) is the only state writer. **Conversation** (no live correction) + **Practice** (P2). Stack: Ollama, local ASR/TTS, SQLite, FastAPI + Next.js static export (D-11/ADR-014). Personal data in `~/.local/share/english_coach/` only. HW: i5-11320H, 14 GB RAM, CPU.

## Where we are
**P0 done (D-13).** **T-013…T-021 and T-023 done.** Latest: T-021 WebSocket (`backend/app/api/ws.py`). It checks Host/Origin and the subprotocol token (`coach.v1` + `coach.token.<t>`) before accept. Only one live socket per app. `app.state.voice_loop_factory(session_id, emit)` builds the loop with `reply=None`. `WsSender` serialises JSON and binary sends under one lock; T-022 sends `audio` tag + PCM through it. `end` frame → `loop.close()` → shared `end_session_and_enqueue` (rest.py) → `analysis` frames. **340** passed + 1 skipped. Before that: T-020 voice loop (`backend/app/voice/`). `VoiceLoop` does not know about the transport. Inputs are `on_audio/on_ptt/on_mode/on_text`; outputs go through an injected `emit` (doc 10 §6 `state`/`asr`/`error`) and an injected `reply(LearnerTurn)`, which is a no-op until T-022. A learner turn writes the 16 kHz WAV (`audio/<sid>/<idx>.wav`, data-dir-relative) and the `turn` row **before** ASR-A, then fills in `text_display`/`words_json`. ASR failure keeps the row and the audio and skips reply. Reply has no timeout; `close()` cancels a stuck turn before it releases the handles. `VADProvider.reset()` exists because the manager shares one VAD entry.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` P1 table + T-021 brief (pattern for T-022) → 4. doc 10 §6 + as-built (WS frames), doc 08 §2, ADR-013 → 5. `backend/app/voice/loop.py`, `backend/app/api/ws.py`.

## Decisions that matter now
- **D-13:** filter false divergence before surfacing; no pronunciation stage 9 in P1. T-033 remeasures the false-candidate rate on the owner set.
- **D-10:** code tasks → Composer family (T-020 and T-021 were implemented by composer-2.5 and reviewed here).
- **ADR-005:** live models in-process; only ASR-B in a subprocess. VoiceLoop never calls `use_profile`. If analysis holds the profile, `start()` raises ModelUnavailable; the WS sends it as an error frame and closes with 1013.
- **Models:** qwen3:4b-instruct (one loaded entry for both LLM roles); Parakeet ASR-A; wav2vec2 ASR-B; Kokoro TTS; Silero VAD.

## Gotchas
- `export PATH="$HOME/.local/bin:$PATH" UV_PYTHON="$HOME/.local/bin/python3.12"`; pytest under `timeout 180`, then `pgrep -af pytest`.
- Tests build settings with `load_settings().model_copy(update=...)`, never bare `Settings()`. Session-scoped guard in `backend/tests/conftest.py` fails the suite if the real data dir changes.
- API tests: `TestClient(app, base_url="http://127.0.0.1:8765")` + header `X-Coach-Token: app.state.api_token`.
- From a worker thread, `JobRunner.enqueue` must use `call_soon_threadsafe`.
- Session end is two transactions. A crash between them leaves `analyzing` with no job.
- VoiceLoop drops frames and PTT presses whenever its state isn't `listening` (barge-in is off). The enqueue step sets `transcribing` synchronously.
- Hands-free VAD runs on the event loop for every 20 ms frame. Real Silero cost hasn't been measured yet; move it to a thread if the owner smoke test shows it's slow.
- Silero model is not downloaded yet: `scripts/fetch_speech_models --only silero` (sanctioned network step).
- AudioStore still defaults to `.opus`; the voice loop passes `suffix="wav"` explicitly.

## Immediate next steps
1. **T-022** conversation engine as the `reply` (coach rows, LLM stream, chunker, TTS, `coach`/`audio`/`metrics` frames). Expand its brief to T-020/T-021 detail first; it plugs into `voice_loop_factory` and `WsSender`.
2. Known gap (T-021): during post-`end` analysis streaming the socket still holds the live slot. A new live socket gets SESSION_BUSY rather than MODEL_UNAVAILABLE. Harmless in P1, because analysis blocks live models anyway.
3. **T-024** grammar stages 4–6 (unblocked; brief short). **T-035** export/delete before T-030; export must skip tombstoned facts.
