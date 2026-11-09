# HANDOFF

> Concise context for a fresh Cursor session (target ≤50 lines). Rewrite at every session end (`coach-docs-handoff`). **Updated:** 2026-11-09

## Project in one paragraph
Offline, free, voice-first personal English coach. Core = a **Learner Model** (evidence → mastery states Needs practice/Improving/Mastered). Two experiences: **Conversation** (no live correction; background analysis; evidence-backed Review) and **Practice** (teach → practise → verify; mastery only from independent, spontaneous, spaced evidence). Local stack: Ollama LLM, local ASR/TTS, SQLite, FastAPI + Next.js (static export, D-11/ADR-014). Repo is under git; agents auto-commit per `git-workflow.mdc` (D-12). Reference HW: i5-11320H, 14 GB RAM, CPU only.

## Owner profile (D-02, accepted 2026-11-09)
Urdu L1 · neutral international English, General American reference · intermediate (≈B1) · goal: smooth, clear, confident speech incl. presenting to large audiences and choosing the right sentence. Presentation goal ↔ FR-021 (P4): revisit priority at T-012; MVP scope (D-03) unchanged.

## Where we are (Phase 0)
    13|Done by agents: S1 latency, S3 grammar (now **meets bar on gold v0.1**: 4b confirmed edit P .871 / R .747, cat .85), S6/S7 loop + soak (4b pipelined p50 ≈4.3–4.7 s). **No `backend/` code yet.**
**Waiting for the owner** (kits built, tested, committed):
- **T-006 S2** and **T-010 S5** recordings: `spikes/OWNER_RECORDING.md` (≈30 min). Audio stays in `~/.local/share/english_coach/recordings/`; owner reports are aggregate-only.
- **T-008 S4** blind rating: `spikes/out/s4/RATE_ME.md` (or `ratings.csv`), then `uv run python -m spikes.score_s4`. Never show the owner `spikes/out/s4/key.json` or the `S4-blind-gen` report before rating.
- Gold spot-check: `docs/research/gold-gec-owner-review.md` (30 rows). On "done": apply WRONG fixes, `uv run --group speech python -m spikes.run_gec_eval --recompute-t007d spikes/out/gec_eval_checkpoint-t007d.json --leg both`, mark gold `owner_reviewed_v1`.
Then: run `spikes.run_s2_fidelity --source owner` / `spikes.run_s5_pron --source owner` (groups `speech`+`pron`), decide ASR-A engine (S2), S4 model, S5 go/downgrade ⇒ **T-011** report + go/no-go ⇒ **T-012** P1 plan.
**Synthetic rehearsals (pipeline checks, not verdicts):** S2 — Whisper repaired "advices"/"informations", ASR-B (wav2vec2-base-960h) kept them; filtered A+B surfacing .97–1.00. S5 — planted recall .87, careful false alarm .03, precision .96.

    23|## Read order for a new session (token-efficient)
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` current phase → 4. only the doc **sections** the task needs → 5. `DECISIONS.md` only if touching an ADR. Use `coach-researcher`/`coach-auditor` subagents for heavy reading.

## Source-of-truth hierarchy (never contradict)
DECISIONS.md > docs 01/04/05 > docs 07–10 > ROADMAP/TASKS/STATUS. Conflict ⇒ stop, ask owner, log.

## Key design choices
- LLM proposes, code disposes; Learner Model is the only writer of state (ADR-002/004). GEC = corrector rewrite → code diff → code op + LLM type, no LLM veto, ≥2/3 agreement for `confirmed`.
- Dual-pass ASR (ADR-003); divergence filter keeps inflection/function-word diffs, drops ASR-B spelling noise (doc 08 §3).
- Sequential model loading, RAM ≤6.5 GB live (ADR-005); ADR-013 short stable prefix + pre-warm.
    33|- Personal data only in `~/.local/share/english_coach/`, never in the repo.

## Workflow rules
D-10: code only by a Cursor model (delegate via `Task` with `composer-2.5-fast` if you are not one). Briefs must include validity checks up front; **review cached reports before re-delegating** (6 of ~11 early runs were redos; this session: 0 redos, 2 small follow-ups caught by review). Tests must never write to `spikes/reports/` (autouse conftest fixture).

## Gotchas
- `export PATH="$HOME/.local/bin:$PATH" UV_PYTHON="$HOME/.local/bin/python3.12"`; CLIs run as `uv run python -m spikes.<name>`.
- `pron` uv group = CPU-only torch (pinned to the pytorch CPU index; never pull nvidia-*). Models in gitignored `spikes/out/models/` (~4.3 GB).
- Ollama is user-run; unload via API only (`keep_alive=0`), never restart it.
- `spikes/reports/invalid-test-fakes/` and `invalid-sine/` hold invalid reports; ignore them.
