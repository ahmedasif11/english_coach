# HANDOFF

> Concise context for a fresh Cursor session (target ≤50 lines). Rewrite at every session end (`coach-docs-handoff`). **Updated:** 2026-11-11

## Project in one paragraph
Offline, free, voice-first personal English coach. Core = a **Learner Model** (evidence → mastery states Needs practice/Improving/Mastered). Two experiences: **Conversation** (no live correction; background analysis; evidence-backed Review) and **Practice** (teach → practise → verify; mastery only from independent, spontaneous, spaced evidence). Local stack: Ollama LLM, local ASR/TTS, SQLite, FastAPI + Next.js (static export, D-11/ADR-014). Repo is under git; agents auto-commit per `git-workflow.mdc` (D-12). Reference HW: i5-11320H, 14 GB RAM, CPU only.

## Owner profile (D-02, accepted 2026-11-09)
Urdu L1 · neutral international English, General American reference · intermediate (≈B1) · goal: smooth, clear, confident speech incl. presenting to large audiences and choosing the right sentence. Presentation goal ↔ FR-021 (P4): revisit priority at T-012; MVP scope (D-03) unchanged.

## Where we are (Phase 0)
**Owner recordings done (2026-11-11):** S2 (40/40) and S5 (60/60), QA clean. **`[M]` verdicts:** S2 **conditional** (surfacing 87.5–90.6% ✓; false candidates 54–67% ✗); S5 **fail** (precision 0.49, recall 0.60 — defer phoneme P3). Reports: `S2-fidelity-owner-2026-11-11T11-50-47.948667+00-00.json`, `S5-pron-owner-2026-11-11T11-51-37.675617+00-00.json`. Details: `docs/research/p0-spike-report.md`.
**Still waiting for owner:** **T-008 S4** blind rating (`spikes/out/s4/RATE_ME.md` → `uv run python -m spikes.score_s4`). Never show `spikes/out/s4/key.json` before rating.
**T-011** finishing report + `config/models.yaml` after S4 (or owner accepts gap). **T-012** blocked until T-011 go/no-go.
Agent-done: S1, S3 (conditional pass), S6/S7, T-007g. No `backend/` yet.

## Read order for a new session (token-efficient)
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` current phase → 4. only the doc **sections** the task needs → 5. `DECISIONS.md` only if touching an ADR. Use `coach-researcher`/`coach-auditor` subagents for heavy reading.

## Source-of-truth hierarchy (never contradict)
DECISIONS.md > docs 01/04/05 > docs 07–10 > ROADMAP/TASKS/STATUS. Conflict ⇒ stop, ask owner, log.

## Key design choices
- LLM proposes, code disposes; Learner Model is the only writer of state (ADR-002/004). GEC = corrector rewrite → code diff → code op + LLM type, no LLM veto, ≥2/3 agreement for `confirmed`.
- Dual-pass ASR (ADR-003); divergence filter keeps inflection/function-word diffs, drops ASR-B spelling noise (doc 08 §3). Owner S2: surfacing OK, false-candidate rate high — tighten in P1.
- Sequential model loading, RAM ≤6.5 GB live (ADR-005); ADR-013 short stable prefix + pre-warm.
- Personal data only in `~/.local/share/english_coach/`, never in the repo.

## Workflow rules
D-10: code only by a Cursor model (delegate via `Task` with `composer-2.5-fast` if you are not one). Briefs must include validity checks up front; **review cached reports before re-delegating**. Tests must never write to `spikes/reports/` (autouse conftest fixture).

## Gotchas
- `export PATH="$HOME/.local/bin:$PATH" UV_PYTHON="$HOME/.local/bin/python3.12"`; CLIs run as `uv run python -m spikes.<name>` (S2/S5 need `--group speech --group pron`).
- `pron` uv group = CPU-only torch (pinned to the pytorch CPU index; never pull nvidia-*). Models in gitignored `spikes/out/models/` (~4.3 GB).
- Ollama is user-run; unload via API only (`keep_alive=0`), never restart it.
- `spikes/reports/invalid-test-fakes/` and `invalid-sine/` hold invalid reports; ignore them.
