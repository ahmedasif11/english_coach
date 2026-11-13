# HANDOFF

> **Updated:** 2026-11-13 · **Phase:** P1 · **P0 exit:** D-13

## Project in one paragraph
Offline, free, voice-first English coach. **Learner Model** (evidence → mastery) is the only state writer. **Conversation** (no live correction) + **Practice** (P2). Stack: Ollama, local ASR/TTS, SQLite, FastAPI + Next.js static export (D-11/ADR-014). Personal data in `~/.local/share/english_coach/` only. HW: i5-11320H, 14 GB RAM, CPU.

## Where we are
**P0 done (D-13).** **T-013…T-018 done:** FastAPI skeleton, storage 001, providers, ModelManager (+ ASR-B subprocess worker), job runner, and **REST P1** (`backend/app/api/`, T-018): `/api/health` (models + `jobs {queued, running}`), `GET/PUT /profile` (partial upsert; `level_estimate` read-only), `POST /sessions` → `{id, ws_url}`, `POST /sessions/{id}/end` (active → analyzing + `analyze_session` job; 409 if not active), `GET /sessions[/{id}]`, `GET /sessions/{id}/review` (404 `REVIEW_NOT_READY` + `status` until a review row exists), `GET /jobs/{id}`; `GET /export`, `DELETE /data`, `DELETE /sessions/{id}` return 501 (T-035). Middleware: loopback Host, Origin allow-list, `X-Coach-Token` (per-launch, `app.state.api_token`; health exempt). **T-019 done:** `backend/app/learner/` = single writer (`app.state.learner`): `add_observations` (all-or-nothing validation; `confirmed` needs `detail.confirmed_by`), `dispute` (409 if disputed/rejected), facts CRUD (tombstone delete); `content/concepts/index.yaml` 30-ID seed synced at startup; `/api/profile/facts` + `/api/observations/{id}/dispute`. **285** passed + 1 skipped, ×5 runs, ruff clean.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` P1 table + brief of the task you pick → 4. `backend/app/learner/service.py` (T-025 writes through it) → 5. doc 10 §3/§5 "As built" notes.

## Decisions that matter now
- **D-13:** filter false divergence before surfacing; no pronunciation stage 9 in P1.
- **D-10:** code tasks → Composer family.
- **ADR-002:** profile *facts* go through LearnerService → `/profile/facts` routes are in **T-019**, not T-018.
- **ADR-005:** live models in-process; only ASR-B in a subprocess; runner runs one job at a time.
- **Models:** qwen3:4b-instruct (one loaded entry for both LLM roles); Parakeet ASR-A; wav2vec2 ASR-B; Kokoro TTS.

## Gotchas
- `export PATH="$HOME/.local/bin:$PATH" UV_PYTHON="$HOME/.local/bin/python3.12"`; run pytest under `timeout 120`, then `pgrep -af pytest`.
- **Tests must build settings with `load_settings().model_copy(update=...)`**, never bare `Settings()` — that resolves to the real data dir. Until T-018, three tests did this and created `~/.local/share/english_coach/app.sqlite` (empty schema, 2026-11-13 09:43; safe to delete). A session-scoped guard in `backend/tests/conftest.py` now fails the suite if the real data dir changes.
- API tests: `TestClient(app, base_url="http://127.0.0.1:8765")` + header `X-Coach-Token: app.state.api_token`.
- From a worker thread, `JobRunner.enqueue` wakes the loop with `call_soon_threadsafe` (regression test proves the plain `Event.set()` hangs).
- Session end is two transactions (status update, then enqueue; rollback to `ended` on enqueue error). A crash in between leaves `analyzing` with no job — T-023 may add a startup sweep.
- Nothing moves sessions to `analyzed` yet (T-025 review builder).
- ModelManager holds `asyncio.Lock` during loads. Analysis budget 5000 MB: idle ASR-B evicted before LLM.
- `silero_vad.onnx` not in fetch script yet — before T-020.

## Immediate next steps
1. **T-023** analysis stages 1–3 (brief exists; thin — check it against T-018/T-019 detail level first).
2. **T-020** voice loop → **T-021** WebSocket (Host/Origin/token on upgrade).
3. **T-035** export/delete backend (before T-030 UI and T-034); export must skip tombstoned facts.
4. T-024 owns the ERRANT type → concept map; the seed may need a catch-all concept ID.
