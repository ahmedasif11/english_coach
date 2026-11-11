# HANDOFF

> **Updated:** 2026-11-11 · **Phase:** P1 · **P0 exit:** D-13

## Project in one paragraph
Offline, free, voice-first English coach. **Learner Model** (evidence → mastery) is the only state writer. **Conversation** (no live correction) + **Practice** (P2). Stack: Ollama, local ASR/TTS, SQLite, FastAPI + Next.js static export (D-11/ADR-014). Personal data in `~/.local/share/english_coach/` only. HW: i5-11320H, 14 GB RAM, CPU.

## Where we are
**P0 done (D-13):** conditional GO — S2/S3 conditional, S4/S6/S7 go, **S5 fail** (no phoneme flags in MVP). Spikes + `config/models.yaml` pinned. **P1 planned:** T-013…T-034 in `TASKS.md`. **T-013 done:** `backend/app/{main.py,core/}` — `create_app()` factory, YAML `Settings` (`config/app.yaml`, loopback-only host), `CoachError` → doc 10 envelope, `core/offline.py` socket guard, `GET /api/health`. Next T-014.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` (T-014 brief) → 4. doc 09 §2 + doc 10 §1 for storage → 5. `DECISIONS.md` D-13/ADR-015 only unless changing ADR.

## Decisions that matter now
- **D-13:** false divergence candidates **filtered before surfacing**; grammar from voice + dual-pass only; **no pronunciation stage 9** in P1.
- **D-10:** code tasks → Composer (`composer-2.5` / `composer-2.5-fast`).
- **Models:** conversation + analysis **qwen3:4b-instruct**; ASR-A Parakeet; ASR-B wav2vec2; TTS Kokoro.
- **Gold `gec_064`:** owner kept the correction (2026-11-11); row is `incorrect` again.

## Gotchas
- `export PATH="$HOME/.local/bin:$PATH" UV_PYTHON="$HOME/.local/bin/python3.12"`; spikes: `uv run python -m spikes.<name>`.
- Ollama user-run; unload via API `keep_alive=0` only.
- Tests must not write `spikes/reports/`; use autouse conftest. `backend/tests/conftest.py` points `ENGLISH_COACH_DATA_DIR` at `tmp_path` — keep it for storage tests.
- REST routes live under `/api` (doc 10 §5); server deps per ADR-015 (plain uvicorn; add WS extras in T-021).
- Source hierarchy: DECISIONS > docs 01/04/05 > 07–10 > trackers.

## Immediate next steps
1. **T-014** — migration 001 + storage (Composer; check FTS5 availability first).
2. **T-015** — provider Protocols + adapters (after T-014).
3. Keep S2 gating explicit in **T-023** (do not skip for speed).
