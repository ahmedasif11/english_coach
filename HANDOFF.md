# HANDOFF

> Concise context for a fresh Cursor session (target ≤50 lines). Rewrite at every session end (`coach-docs-handoff`). **Updated:** 2026-11-08

## Project in one paragraph
Offline, free, voice-first personal English coach. Core = a **Learner Model** (evidence → mastery states Needs practice/Improving/Mastered). Two experiences: **Conversation** (no live correction; background analysis; evidence-backed Review) and **Practice** (teach → practise → verify; mastery only from independent, spontaneous, spaced evidence). Local stack: Ollama LLM, local ASR/TTS, SQLite, FastAPI + Next.js (static export, D-11/ADR-014). Repo is under git; agents auto-commit per `git-workflow.mdc` (D-12). Reference HW: i5-11320H, 14 GB RAM, CPU only.

## Where we are
Planning v0.1 done; decisions accepted 2026-11-08 (D-02 inputs still owed). Phase 0: T-003 (rules, bootstrap) and T-004 (spike harness `spikes/`, 17 tests) done; T-002 done (3 LLMs installed, bootstrap verified); T-005 (S1) done: LLM, ASR, TTS legs measured (37 tests, `speech` uv group, `scripts/fetch_speech_models`, models in gitignored `spikes/out/`, ~1.6 GB). **No `backend/` code yet.**
**D-10:** code is written only by a Cursor model (Composer family). If your model is not one, do not code: ask the owner to switch or delegate via `Task` with `model: composer-2.5`.
**S1 `[M]`:** qwen3:4b-instruct gen 13–14 tok/s, cold prefill 50–65 tok/s (4.3 s @~250 tok, 42 s @~2k tok); qwen3:1.7b gen ≈31, prefill ≈120–135. ⇒ ADR-013 (short prompt, pre-warm, stable prefix).
**S1 speech `[M]` (Kokoro-synthesised clips, so WER optimistic):** ASR RTF 0.04–0.14 for faster-whisper base.en (RSS ~0.35 GB), Moonshine base (~0.04–0.05, ~0.4–0.57 GB), Parakeet 0.6B (~0.05–0.07, 1.1–1.4 GB) ⇒ ASR ≈0.5 s per 8 s utterance, not the bottleneck; WER 0–7% on clean TTS. TTS: Kokoro TTFA ≈1.1–1.2 s, RTF ≈0.34, RSS ≈0.64 GB; Piper RTF ≈0.69 (non-streaming, 2.4 s), RSS 31 MB. Vulkan (`OLLAMA_VULKAN=1`): no gain (Ollama drops the iGPU unless `OLLAMA_IGPU_ENABLE=1`); stay CPU. Remaining unknown: real human speech WER (T-006) and full-loop p50 (T-009/T-011).
**S6/S7 `[M]` (T-009c):** 4b first-audio p50 4.3–4.7 s pipelined (7.4 s sequential), 1.7b 3.1 s; 15-min soak p50 4.7/p95 9.5, peak RSS 5.5 GB, no swap-out. Needs: first-sentence TTS pipelining, pre-warm of next prefix, history budget ≥900 tok. Caveat: short 'Sure!' openers flatter it; D-04 gate not triggered.
**S3 `[M]` (conditional pass):** qwen3:4b-instruct corrector→diff→type-classifier: confirmed sentence P .98/R .85, edit P .835/R .71, category .85; 1.7b unusable (R .56). ≈8 s/sentence. Gold v0 is agent-written; owner spot-check of ~30 rows advised.

## Read order for a new session (token-efficient)
1. `PROJECT_STATUS.md` (60 lines) → 2. this file → 3. `TASKS.md` current phase → 4. only the doc **sections** the task needs (use `docs/README.md` map; grep headings) → 5. `DECISIONS.md` only if touching an ADR.
Do **not** load all docs. Use the `coach-researcher`/`coach-auditor` subagents for heavy reading/web research.

## Source-of-truth hierarchy (never contradict)
DECISIONS.md > docs 01/04/05 (product truth) > docs 07–10 (design) > ROADMAP/TASKS/STATUS. Conflict ⇒ stop, ask owner, log.

## Key design choices to remember
- LLM proposes, code disposes; Learner Model is the **only** writer of state (ADR-002/004).
- **Dual-pass ASR** because Whisper-class ASR repairs learner errors (ADR-003); precision-first confirmation (doc 05 §3.1).
- Mastery rules + numbers: doc 05 §6 (D-09 pending). Exercises (S2/S3) can never produce Mastered.
- Curated concept cards (owner-reviewed), not LLM-invented rules (ADR-007).
- Sequential model loading, RAM budget ≤6.5 GB live (ADR-005). Python 3.12 via uv (ADR-011).
- Personal data lives in `~/.local/share/english_coach/`, never in the repo; `.cursorignore` blocks it.

## Workflow rules
Task brief first (TASKS.md template) → right skill (`coach-*`) → one writer per file → verify (`coach-verify`) → docs sync + handoff (`coach-docs-handoff`). Plan Mode for non-trivial tasks. `/summarize` when context ring >70%. New chat per task.

## Gotchas
- uv at `~/.local/bin` (add to PATH); Python 3.12 via uv; system Python is 3.14.4 (don't use for ML). Ollama is user-run (`ollama serve`, log in `~/.local/state/english_coach/`); verify with `ollama list` before spikes.
- Token counts: Cursor exposes exact usage only in the UI context ring / CLI statusline; agents can only estimate (`scripts/docs_check.py --tokens` uses chars÷4, labelled estimate).
- Skills discovery in the Cursor UI is unverified until the owner opens Customize → Skills.

## Immediate next steps
1. Owner: provide D-02 profile inputs (L1, accent, goal, level) before T-006/T-010.
2. Agent-doable P0 work is DONE (S1, S3, S6/S7). Remaining P0 tasks all need the owner: T-006 (S2 recordings), T-008 (S4 blind test), T-010 (S5 pronunciation) — all blocked on D-02 profile (L1, accent, goal, level). Then T-011 (spike report + go/no-go) and T-012 (P1 plan). Token/model log: `docs/research/token-log.md`.
3. Run probes with `uv run --group speech python -m spikes.run_{asr,tts}_latency`.
- uv tip: `UV_PYTHON=$HOME/.local/bin/python3.12` avoids a managed-Python fetch.
