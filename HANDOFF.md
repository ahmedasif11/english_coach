# HANDOFF

> **Updated:** 2026-11-20 · **Phase:** P1 · **P0 exit:** D-13

## Project in one paragraph
Offline, free, voice-first English coach. **Learner Model** (evidence → mastery) is the only state writer. **Conversation** (no live correction) + **Practice** (P2). Stack: Ollama, local ASR/TTS, SQLite, FastAPI + Next.js static export (D-11/ADR-014). Personal data in `~/.local/share/english_coach/` only. HW: i5-11320H, 14 GB RAM, CPU.

## Where we are
**P0 done (D-13).** **T-013…T-033 + T-035 + T-036 done.** Backend loop closed on fakes. UI through Settings. **T-036** (`ec4f913`): one hands-free silence timer, **2000 ms** `[E]`. **T-033:** `scripts/run_evals` checks locked reports only — GEC confirmed-edit precision 0.8795 and S2 surfacing 0.875/0.875/0.906 `[M]` 2026-11-11. False-candidate rate is printed, not gated. Implementer suite 2026-11-19: **473** passed, **1** failed (`test_real_wav2vec2_worker_smoke`, pytest temp model path) `[M]`. A network-namespace E2E is still not built. Session 12 (2026-11-19, 16.6 min, real mic) is analyzed. Coach first-audio p50 4.4 s `[M]` (33 turns, nearest-rank; two replies over 6 s). Network was not disabled. Job 4 skips are explained: grammar posted `keep_alive: managed` (Ollama HTTP 400, 9 calls, 4 ms `[M]`); ASR-B worker failed with `transformers/torch not installed` because `scripts/run` used `--group speech` only. Code now uses app.yaml `30m` and `--group speech --group pron`. Not re-measured on a real session. 0 focus points, 0 observations. Pauses/min is 0 because word times are missing.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` P1 table **T-034** → 4. doc 04 §4 (AC-1, AC-2, AC-3, AC-7), doc 12 §3.

## Decisions that matter now
- **D-10 (owner 2026-11-19):** a chat that is already a Cursor model implements in that chat. Do not start a `composer-*` Task subagent. Delegate only when the session is not a Cursor model.
- **T-031:** model SHA-256 is still not in `config/models.yaml`. Do not invent hashes.
- **T-030:** no API to change Kokoro voice or `audio_retention_days`. A later task needs a design before those become controls.
- **T-032:** in-process guard only. Doc 12's `docker --network none` run is still open.
- **T-033:** gates replay locked spike JSON. `--live` uses the S3 spike scorer, not `analysis/grammar.py`. Confidence floor 0.40 `[E]` is still unmeasured (no word confidences in the S2 report; owner wavs stay out of git).
- **T-036 (owner may veto):** hands-free end-of-speech is 2000 ms `[E]` on the segment tracker only. Sherpa `min_silence_duration` is 0.1 s. No barge-in.
- **D-13:** filter false divergence before surfacing; no pronunciation stage 9 in P1.
- **ADR-013 / ADR-005:** shared `num_ctx`; live models in-process, only ASR-B in a subprocess.

## Gotchas
- `export PATH="$HOME/.local/bin:$PATH" UV_PYTHON="$HOME/.local/bin/python3.12"`; pytest under `timeout 180`, then `pgrep -af pytest`.
- Start path: `ollama serve` first, then `./scripts/bootstrap` (needs `pnpm`; also `uv sync --group speech --group pron`), then `./scripts/run`. `--check` does not start the server. Restart `./scripts/run` after the pron-group change or the old process still has no torch. Reload `/talk/` after a restart; the page token is per launch. A missing `websockets` install makes Uvicorn return 404 on `/ws/session/` and the page shows `closed (1006)`. `models.yaml` `keep_alive: managed` is not an Ollama duration; analysis uses `config/app.yaml` `conversation.keep_alive` (`30m`).
- Speech files are read from `~/.local/share/english_coach/models/`. Bootstrap still writes `spikes/out/models/`. On this machine those four dirs are symlinks (kokoro, parakeet, silero, wav2vec2 ASR-B). Silero was absent until fetched 2026-11-19.
- Frontend: `cd frontend && pnpm install && pnpm build`. Token placeholder appears twice in each HTML file; `readToken()` caches the first good value.
- Tests: `frontend/src/test-setup.ts` calls Testing Library `cleanup()` (Vitest does not). Conftest fails the suite if `~/.local/share/english_coach/` changes.
- `.gitignore` `audio/` ignores any directory with that name. `frontend/src/audio/` is un-ignored. Do not commit wav/opus.
- Talk uplink stays closed until playback queue is empty and server state is `listening`. A hands-free pause of about 2 s ends the turn; while the coach speaks you cannot talk over it (D-04). Hold to talk if you need a longer pause. Restart `./scripts/run` after T-036 or the old timer is still in memory. Worklet must connect through a silent gain or Chromium will not capture.
- Review is a static page: `/review/?session=<id>&job=<id>`. A failed analyze job leaves the session `analyzing` unless `job` is in the URL.
- Learner audio and the export zip must be fetched with `X-Coach-Token`. Delete-all stays disabled until the field is exactly `DELETE`.

## Immediate next steps
1. Restart `./scripts/run` only after `uv sync --group speech --group pron`. The process that is already listening does not have torch.
2. **T-034** still needs a session with grammar findings, one dispute, one export, and the offline (network disabled) run. Do not treat the 4.4 s p50 as an AC-1 pass. Do not invent those.
