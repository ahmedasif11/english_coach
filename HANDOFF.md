# HANDOFF

> **Updated:** 2026-11-19 · **Phase:** P1 · **P0 exit:** D-13

## Project in one paragraph
Offline, free, voice-first English coach. **Learner Model** (evidence → mastery) is the only state writer. **Conversation** (no live correction) + **Practice** (P2). Stack: Ollama, local ASR/TTS, SQLite, FastAPI + Next.js static export (D-11/ADR-014). Personal data in `~/.local/share/english_coach/` only. HW: i5-11320H, 14 GB RAM, CPU.

## Where we are
**P0 done (D-13).** **T-013…T-031 + T-035 done.** Backend loop closed on fakes. UI through Settings. **T-031:** `scripts/bootstrap` then `scripts/run` (see README). Run does not download. Bootstrap was not re-run this session, and `./scripts/run --check` exited 1 because Ollama was not on `127.0.0.1:11434`. **Nothing has run on real Ollama or a real mic yet.**

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` P1 table **T-032** (no brief yet — write it) → 4. doc 11 §4, doc 12 §4, `backend/app/core/offline.py`.

## Decisions that matter now
- **D-10 (owner 2026-11-19):** a chat that is already a Cursor model implements in that chat. Do not start a `composer-*` Task subagent. Delegate only when the session is not a Cursor model.
- **T-031:** model SHA-256 is still not in `config/models.yaml`. Do not invent hashes.
- **T-030:** no API to change Kokoro voice or `audio_retention_days`. A later task needs a design before those become controls.
- **DECISIONS 2026-11-13 T-026:** token via HTML injection; static UI Host-checked; dev loop = `pnpm build` + FastAPI.
- **D-13:** filter false divergence before surfacing; no pronunciation stage 9 in P1.
- **ADR-013 / ADR-005:** shared `num_ctx`; live models in-process, only ASR-B in a subprocess.

## Gotchas
- `export PATH="$HOME/.local/bin:$PATH" UV_PYTHON="$HOME/.local/bin/python3.12"`; pytest under `timeout 180`, then `pgrep -af pytest`.
- Start path: `ollama serve` first (bootstrap pulls models and exits if Ollama is down), then `./scripts/bootstrap` (needs `pnpm`), then `./scripts/run`. `--check` does not start the server.
- Frontend: `cd frontend && pnpm install && pnpm build`. Token placeholder appears twice in each HTML file; `readToken()` caches the first good value.
- Tests: `frontend/src/test-setup.ts` calls Testing Library `cleanup()` (Vitest does not).
- `.gitignore` `audio/` ignores any directory with that name. `frontend/src/audio/` is un-ignored. Do not commit wav/opus.
- Talk uplink stays closed until playback queue is empty and server state is `listening`. Worklet must connect through a silent gain or Chromium will not capture.
- Review is a static page: `/review/?session=<id>&job=<id>`. A failed analyze job leaves the session `analyzing`; the UI stops only when `job` is in the URL and `GET /jobs/{id}` is `failed` or `cancelled`.
- Learner audio and the export zip must be fetched with `X-Coach-Token`. A play failure uses `window.alert`. Delete-all stays disabled until the field is exactly `DELETE`.

## Immediate next steps
1. **T-032** integration tests: write the brief, then implement with a Cursor model (`composer-2.5`) if this chat is not one.
2. **Owner smoke (recommended):** one real session with Ollama + Kokoro → first real findings, Review, and AC-1 p50. `./scripts/run`, then `http://127.0.0.1:8765/talk/`.
