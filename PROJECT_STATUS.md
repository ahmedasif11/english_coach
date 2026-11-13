# PROJECT_STATUS

> Read this first in every new session (≈60 lines). Keep it current; keep it short. **Updated:** 2026-11-13

## Now
- **Phase:** **P1 — Talk & Review** (in progress). **P0 closed** 2026-11-11 (**D-13** conditional GO).
- **Code:** `backend/app` through **T-019**: learner service v1 (`learner/`: single writer for observations, disputes, profile facts; 30-concept P1 seed synced at startup; `/profile/facts` + dispute routes). REST P1 (`api/`: health, profile, sessions, review, jobs; Host/Origin/token checks; export/delete = 501 until T-035); ModelManager (`models_mgr/`) — `acquire`/`release`, live/analysis profiles, shared LLM entry, LRU eviction on `est_rss_mb`; ASR-B wav2vec2 in a spawn subprocess worker (`models_mgr/workers/`); **job runner** (`jobs/`) — SQLite queue, one job at a time, 3 attempts, crash recovery, cancel, `analyze_session` with stub stages + checkpoints. **285** passed + 1 skipped smoke `[M]`.
- **P0 evidence (locked):** S6/S7 p50 4.3–4.7 s pipelined `[M]` · S2 surfacing 0.875–0.906, false-candidate 0.54–0.67 (conditional) · S3 conf. edit P .880 / R .760 on `owner_reviewed_v1` · S4 **qwen3:4b-instruct** (AI-assisted) · S5 **fail** → no phoneme flags in MVP · peak RSS 5.5 GB.
- **Next (agent):** **T-023** analysis 1–3 (brief exists), then T-020/T-021; **T-035** export/delete backend. Silero VAD ONNX not yet fetched by bootstrap.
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
