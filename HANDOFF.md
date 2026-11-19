# HANDOFF

> **Updated:** 2026-11-19 · **Phase:** P1 · **P0 exit:** D-13

## Project in one paragraph
Offline, free, voice-first English coach. **Learner Model** (evidence → mastery) is the only state writer. **Conversation** (no live correction) + **Practice** (P2). Stack: Ollama, local ASR/TTS, SQLite, FastAPI + Next.js static export (D-11/ADR-014). Personal data in `~/.local/share/english_coach/` only. HW: i5-11320H, 14 GB RAM, CPU.

## Where we are
**P0 done (D-13).** **T-013…T-027 + T-035 done.** Backend loop closed on fakes. **T-027:** `/` is Setup/Health (offline badge, model roles, 3 s mic record/playback); `/onboarding/` PUTs L1 + goal (required) and optional accent, level, minutes, interests. 22 Vitest. **Nothing has run on real Ollama yet.** Intro conversation is T-028.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` P1 table T-028 row (no brief yet — write it) → 4. doc 06 §3 screen 4, doc 10 §6, `frontend/src/api/`, `backend/app/api/ws.py`.

## Decisions that matter now
- **D-10 (owner 2026-11-19):** a chat that is already a Cursor model implements in that chat. Do not start a `composer-*` Task subagent. Delegate only when the session is not a Cursor model.
- **DECISIONS 2026-11-13 T-026:** token via HTML injection; static UI Host-checked; dev loop = `pnpm build` + FastAPI.
- **D-13:** filter false divergence before surfacing; no pronunciation stage 9 in P1.
- **ADR-013 / ADR-005:** shared `num_ctx`; live models in-process, only ASR-B in a subprocess.

## Gotchas
- `export PATH="$HOME/.local/bin:$PATH" UV_PYTHON="$HOME/.local/bin/python3.12"`; pytest under `timeout 180`, then `pgrep -af pytest`.
- Frontend: `cd frontend && pnpm install && pnpm build`. Token placeholder appears twice in each HTML file; `readToken()` caches the first good value.
- Tests: `frontend/src/test-setup.ts` calls Testing Library `cleanup()` (Vitest does not).
- Server returns to `listening` as soon as audio is sent; client must hold capture until playback ends (T-028). Silero not fetched yet.
- A permanently failed job leaves the session `analyzing`; the UI must read `/jobs/{id}` (T-029).

## Immediate next steps
1. **T-028** Conversation live UI: AudioWorklet → WS, captions, PTT/hands-free, latency debug toggle. Write the brief, implement in this chat if it is a Cursor model.
2. **Owner smoke (recommended):** one real session with Ollama + Kokoro → first real findings and AC-1 p50.
