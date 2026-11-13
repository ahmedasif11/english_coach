# PROJECT_STATUS

> Read this first in every new session (≈60 lines). Keep it current; keep it short. **Updated:** 2026-11-13

## Now
- **Phase:** **P1 — Talk & Review** (in progress). **P0 closed** 2026-11-11 (**D-13** conditional GO).
- **Code:** `backend/app` through **T-024**. Grammar stages 4–6 (`analysis/grammar.py`: corrector ×3 → diff → type classifier → confirm; findings with concept ids in the stage-6 checkpoint, no DB writes; not run on Ollama yet). Conversation engine (`conversation/`: code-built Brief in `session.brief_json`, template greeting + pre-warm at start, block-truncated history, chunked pipelined TTS, coach rows, `coach`/`audio`/`metrics` frames; not measured on real models yet). WebSocket `/ws/session/{id}` (`api/ws.py`: Host/Origin + subprotocol token before accept, one live socket per app, end frame → analysis progress; no coach reply yet). Voice loop (`voice/`: VAD/PTT turn policy, 16 kHz WAV + turn row before ASR-A, injected emit/reply). Analysis stages 1–3 (`analysis/`: filler strip, ASR-B verbatim into `turn.text_verbatim`, ported S2 divergence filter + confidence gate at `asr_conf_floor` 0.40 `[E]`; WAV/PCM 16 kHz only, opus skipped; stages 7–8/10–11 still stubs; no stage 9). Learner service v1 (`learner/`: single writer; 36-concept seed (6 grammar catch-alls, DECISIONS 2026-11-13); `/profile/facts` + dispute). REST P1 (`api/`: health, profile, sessions, review, jobs; Host/Origin/token; export/delete = 501 until T-035). ModelManager + ASR-B subprocess worker. Job runner (`analyze_session` checkpoints). **401** passed + 1 skipped `[M]`.
- **P0 evidence (locked):** S6/S7 p50 4.3–4.7 s pipelined `[M]` · S2 surfacing 0.875–0.906, false-candidate 0.54–0.67 (conditional) · S3 conf. edit P .880 / R .760 on `owner_reviewed_v1` · S4 **qwen3:4b-instruct** (AI-assisted) · S5 **fail** → no phoneme flags in MVP · peak RSS 5.5 GB.
- **Next (agent):** **T-025** analysis stages 7–8, 10–11 (persist findings as observations, Review); **T-035** export/delete; then T-026→T-028 UI. **Owner smoke** of the live loop (Ollama + Kokoro) gives the first real AC-1 p50 from `turn.latency_json`. Silero VAD ONNX is in `scripts/fetch_speech_models --only silero` but not fetched yet. Owner-set false-candidate rate not remeasured (T-033).
- **Open (owner):** none.

## Document status
| Doc | State | Doc | State |
|---|---|---|---|
| 01 Vision | Draft | 08 AI/speech arch | Draft — P1 gating notes |
| 02 Market research | Draft | 09 Data model | Draft |
| 03 Local AI feasibility | Draft — P0 `[M]` | 10 LLD/API | Draft — P1 implement from here |
| 04 Requirements | Draft | 11 Security/privacy | Draft |
| 05 Learning methodology | Draft | 12 Testing | Draft |
| 06 Product design | Draft | 13 Cursor workflow | Draft |
| 07 HLD | Draft | DECISIONS/TASKS/ROADMAP | Current |

## Top risks (details: docs 03, 08, D-13)
1. **Turn latency on real voice/prompts** — synthetic OK; AC-1 re-check in P1 (ADR-013 min first chunk).
2. **S2 false-candidate rate** — must gate before surfacing (T-023); ASR confidence gate untested.
3. **S4 weaker evidence** — AI-assisted ranks; monitor conversation quality in owner use.
4. **Analysis time** — ~8 s/sentence × 3 samples vs NFR-006 (idle/2-sample fallback).
## Verification
- `uv run pytest -q` and `uv run ruff check .` — before code commits.
- `python3 scripts/docs_check.py` — static doc/skill lint.
