# HANDOFF

> **Updated:** 2026-11-13 · **Phase:** P1 · **P0 exit:** D-13

## Project in one paragraph
Offline, free, voice-first English coach. **Learner Model** (evidence → mastery) is the only state writer. **Conversation** (no live correction) + **Practice** (P2). Stack: Ollama, local ASR/TTS, SQLite, FastAPI + Next.js static export (D-11/ADR-014). Personal data in `~/.local/share/english_coach/` only. HW: i5-11320H, 14 GB RAM, CPU.

## Where we are
**P0 done (D-13).** **T-013…T-023 done.** Latest: analysis stages 1–3 (`backend/app/analysis/`, `build_analyze_handler`). Stage 1 strips fillers (`um uh er ah hmm mm mhm`). Stage 2 acquires `asr_b` on the analysis profile, writes `turn.text_verbatim` (not `words_json`); 16 kHz mono WAV or raw `.pcm` only — `.opus` is skipped with `reduced_confidence`. Stage 3 ports the S2 filter and drops a kept candidate only when both span means are < `asr_conf_floor` **0.40 `[E]`**. Stages 4–8 and 10–11 are still `{}`. Stage 9 is absent. Session status stays `analyzing` (T-025 sets `analyzed`). **299** passed + 1 skipped, ruff clean.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` P1 table + the brief you pick → 4. doc 08 §2 (live loop) for T-020 → 5. doc 10 §6 when you reach WebSocket.

## Decisions that matter now
- **D-13:** filter false divergence before surfacing; no pronunciation stage 9 in P1. Owner-set false-candidate rate is still the S2 number (0.54–0.67); T-033 remeasures.
- **D-10:** code tasks → Composer family.
- **ADR-005:** live models in-process; only ASR-B in a subprocess; one job at a time. Analysis switches to the `analysis` profile for stage 2 and restores the previous profile.
- **Models:** qwen3:4b-instruct (one loaded entry for both LLM roles); Parakeet ASR-A; wav2vec2 ASR-B; Kokoro TTS.

## Gotchas
- `export PATH="$HOME/.local/bin:$PATH" UV_PYTHON="$HOME/.local/bin/python3.12"`; pytest under `timeout 180`, then `pgrep -af pytest`.
- Tests build settings with `load_settings().model_copy(update=...)`, never bare `Settings()`. Session-scoped guard in `backend/tests/conftest.py` fails the suite if the real data dir changes.
- API tests: `TestClient(app, base_url="http://127.0.0.1:8765")` + header `X-Coach-Token: app.state.api_token`.
- From a worker thread, `JobRunner.enqueue` must use `call_soon_threadsafe`.
- Session end is two transactions. A crash between them leaves `analyzing` with no job.
- Confidence gate does not drop a candidate when either side has no numeric conf (insertions/deletions with an empty side stay). Floor 0.40 is `[E]`, not a measured S2 result.
- `silero_vad.onnx` is not in the fetch script yet — before T-020.

## Immediate next steps
1. **T-020** voice loop. The brief is still the short template — expand it to T-023 detail before any code.
2. **T-021** WebSocket (Host/Origin/token on upgrade) after T-020.
3. **T-024** grammar stages 4–6 (unblocked; brief also short). **T-035** export/delete before T-030; export must skip tombstoned facts.
