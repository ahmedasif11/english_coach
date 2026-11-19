# HANDOFF

> **Updated:** 2026-11-19 · **Phase:** P1 · **P0 exit:** D-13

## Project in one paragraph
Offline, free, voice-first English coach. **Learner Model** (evidence → mastery) is the only state writer. **Conversation** (no live correction) + **Practice** (P2). Stack: Ollama, local ASR/TTS, SQLite, FastAPI + Next.js static export (D-11/ADR-014). Personal data in `~/.local/share/english_coach/` only. HW: i5-11320H, 14 GB RAM, CPU.

## Where we are
**P0 done (D-13).** **T-013…T-032 + T-035 done.** Backend loop closed on fakes. UI through Settings. **T-032:** `backend/tests/integration/` — lifespan blocks non-loopback sockets, a `0.0.0.0` host refuses to load, `run()` is asked to bind loopback, and `git ls-files` has no personal-data or model-weight paths. **457** passed + 1 skipped `[M]`. A network-namespace E2E is still not built. **Nothing has run on real Ollama or a real mic yet.**

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` P1 table **T-033** (no brief yet — write it) → 4. doc 12 §1–2, doc 08 §9, `evals/` if present.

## Decisions that matter now
- **D-10 (owner 2026-11-19):** a chat that is already a Cursor model implements in that chat. Do not start a `composer-*` Task subagent. Delegate only when the session is not a Cursor model.
- **T-031:** model SHA-256 is still not in `config/models.yaml`. Do not invent hashes.
- **T-030:** no API to change Kokoro voice or `audio_retention_days`. A later task needs a design before those become controls.
- **T-032:** in-process guard only. Doc 12's `docker --network none` run is still open.
- **D-13:** filter false divergence before surfacing; no pronunciation stage 9 in P1.
- **ADR-013 / ADR-005:** shared `num_ctx`; live models in-process, only ASR-B in a subprocess.

## Gotchas
- `export PATH="$HOME/.local/bin:$PATH" UV_PYTHON="$HOME/.local/bin/python3.12"`; pytest under `timeout 180`, then `pgrep -af pytest`.
- Start path: `ollama serve` first, then `./scripts/bootstrap` (needs `pnpm`), then `./scripts/run`. `--check` does not start the server.
- Frontend: `cd frontend && pnpm install && pnpm build`. Token placeholder appears twice in each HTML file; `readToken()` caches the first good value.
- Tests: `frontend/src/test-setup.ts` calls Testing Library `cleanup()` (Vitest does not). Conftest fails the suite if `~/.local/share/english_coach/` changes.
- `.gitignore` `audio/` ignores any directory with that name. `frontend/src/audio/` is un-ignored. Do not commit wav/opus.
- Talk uplink stays closed until playback queue is empty and server state is `listening`. Worklet must connect through a silent gain or Chromium will not capture.
- Review is a static page: `/review/?session=<id>&job=<id>`. A failed analyze job leaves the session `analyzing` unless `job` is in the URL.
- Learner audio and the export zip must be fetched with `X-Coach-Token`. Delete-all stays disabled until the field is exactly `DELETE`.

## Immediate next steps
1. **T-033** eval harness: write the brief, then implement with a Cursor model (`composer-2.5`) if this chat is not one.
2. **Owner smoke (recommended):** one real session with Ollama + Kokoro. `./scripts/run`, then `http://127.0.0.1:8765/talk/`.
