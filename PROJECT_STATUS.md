# PROJECT_STATUS

> Read this first in every new session (≈60 lines). Keep it current; keep it short. **Updated:** 2026-11-20

## Now
- **Phase:** **P1 — Talk & Review** (in progress). **P0 closed** 2026-11-11 (**D-13** conditional GO).
- **UI:** T-026 scaffold, **T-027** Setup/Health (`/`) and Onboarding (`/onboarding/`), **T-028** Conversation (`/talk/`), **T-029** History (`/history/`) + Review (`/review/?session=&job=`), and **T-030** Settings (`/settings/`: facts, export, session delete, typed delete-all; voice, retention, and correction are read-only). Practise stays disabled. Next.js 15.5.29 static export, 71 Vitest `[M]`. `cd frontend && pnpm install && pnpm build`, then `http://127.0.0.1:8765/`. Session 12 (2026-11-19, 16.6 min, real mic) is `analyzed`. Coach first-audio p50 **4.4 s** `[M]` (33 turns, nearest-rank; 2 replies at 7.0 s and 7.3 s). Network was not disabled, so AC-1 is not closed. A dispute and an export download are still not measured.
- **Code:** `backend/app` through **T-025** + **T-035** (data ownership: `GET /export` zip, `DELETE /sessions/{id}`, `DELETE /data` wipe + VACUUM, `audio_retention_days` sweep). Analysis stages 7–11 (`analysis/{fluency,vocab,persist,review}.py`: fluency + basic vocab into `session.metrics_json`; findings → observations via Learner service + recurrence promotion; Review `review.v1` with top-3 focus, own audio via `GET /api/audio/{turn_id}`, positives, LLM summary checked in code with template fallback; session → `analyzed`; not run on real models yet). Grammar stages 4–6 (`analysis/grammar.py`: corrector ×3 → diff → type classifier → confirm; findings with concept ids in the stage-6 checkpoint, no DB writes; not run on Ollama yet). Conversation engine (`conversation/`: code-built Brief in `session.brief_json`, template greeting + pre-warm at start, block-truncated history, chunked pipelined TTS, coach rows, `coach`/`audio`/`metrics` frames; not measured on real models yet). WebSocket `/ws/session/{id}` (`api/ws.py`: Host/Origin + subprotocol token before accept, one live socket per app, end frame → analysis progress; no coach reply yet). Voice loop (`voice/`: VAD/PTT turn policy, 16 kHz WAV + turn row before ASR-A, injected emit/reply). Analysis stages 1–3 (`analysis/`: filler strip, ASR-B verbatim into `turn.text_verbatim`, ported S2 divergence filter + confidence gate at `asr_conf_floor` 0.40 `[E]`; WAV/PCM 16 kHz only, opus skipped; no stage 9). Learner service v1 (`learner/`: single writer; 36-concept seed (6 grammar catch-alls, DECISIONS 2026-11-13); `/profile/facts` + dispute). REST P1 (`api/`: health, profile, sessions, review, jobs, audio, export/delete; Host/Origin/token). ModelManager + ASR-B subprocess worker. Job runner (`analyze_session` checkpoints). Eval harness `scripts/run_evals` (T-033) gates locked S2/S3 numbers only. **467** passed + 1 skipped `[M]`.
- **P0 evidence (locked):** S6/S7 p50 4.3–4.7 s pipelined `[M]` · S2 surfacing 0.875–0.906, false-candidate 0.54–0.67 (conditional) · S3 conf. edit P .880 / R .760 on `owner_reviewed_v1` · S4 **qwen3:4b-instruct** (AI-assisted) · S5 **fail** → no phoneme flags in MVP · peak RSS 5.5 GB.
- **Start:** **T-031** `./scripts/run` (preflight: `uv`, loopback Ollama, `frontend/out/index.html`; then `uv run --group speech`). `websockets` 17.4 is required or Talk’s upgrade 404s (`closed (1006)`). `./scripts/bootstrap` fetches Kokoro, Parakeet, Silero, and wav2vec2 ASR-B into `spikes/out/models/` and runs `pnpm build`. The app reads `~/.local/share/english_coach/models/` (this machine: symlinks; Silero fetched 2026-11-19). README at repo root. SHA-256 of model files still absent. A loopback Talk open on 2026-11-19 reached `listening` and a template greeting (tts_first 645 ms, total 2198 ms `[M]`). Session 12 ran on the real mic after T-036. Analysis job 4 finished in 1.3 s `[M]`. Grammar was skipped (`llm_unavailable`: 9 calls, all invalid, 4 ms) so focus points and learner observations are 0 and the summary is the template. ASR-B was unavailable on all 32 learner turns (reduced precision). Pauses/min is 0 because word timestamps are missing, not because speech was gapless.
- **Tests:** **T-032** in-process offline guards. **T-033** `scripts/run_evals` gates locked S3 confirmed-edit precision (0.8795 ≥ 0.85) and S2 filtered surfacing (0.875/0.875/0.906 ≥ 0.70) `[M]` 2026-11-11; false-candidate rate printed only; no new model run. **T-036** implementer run: **473** passed, **1** failed (`test_real_wav2vec2_worker_smoke` — wav2vec2 path under the pytest temp data dir; not a hangover assertion) `[M]` 2026-11-19. A network-namespace / `docker --network none` E2E (doc 12) is still not built. ASR confidence floor 0.40 `[E]` still unmeasured.
- **Next (agent):** **T-034** is not passed. Session 12 gives a latency sample only. Before another exit check: why analysis `acquire("asr_b")` failed and why the analysis LLM returned no valid sample (9 instant failures, then stop). Then one session with grammar findings, one dispute, and one export. Changing coach voice or retention days still needs a design (no API). Hands-free hangover stays **2000 ms** `[E]` (T-036); the mic stays closed while the coach speaks (D-04).
- **Open (owner, optional):** skim `content/review/categories.yaml` (14 one-line "why" texts shown in Review; agent-written) and veto DECISIONS 2026-11-13 T-025 / T-026 planning if you disagree.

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
- `uv run pytest -q` and `uv run ruff check .` — before code commits; in `frontend/`: `pnpm typecheck && pnpm test && pnpm build`.
- `python3 scripts/docs_check.py` — static doc/skill lint.
