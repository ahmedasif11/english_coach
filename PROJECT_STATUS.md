# PROJECT_STATUS

> Read this first in every new session (≈60 lines). Keep it current; keep it short. **Updated:** 2026-11-09

## Now
- **Phase:** Phase 0 — Feasibility & Foundation, started 2026-11-08. Decisions D-01, D-03…D-09 accepted (see DECISIONS.md).
- **Code written:** `spikes/` harness (T-004: timing, RSS sampler, report writer, Ollama client, `run_llm_latency`), `pyproject.toml`/`uv.lock`, `tests/spikes/` (37 pass, ruff clean; incl. ASR/TTS probes, `speech` uv group). `backend/` does not exist yet.
- **Model gate (D-10):** all code is written by a Cursor model (Composer family). T-004 was implemented by `composer-2.5` via subagent; this session's model only planned, reviewed and updated docs.
- **First measurement `[M]`:** `qwen3:1.7b` ≈ 31–33 tok/s, TTFT 0.04–0.17 s, Ollama RSS ≈ 1.9 GB (short prompts, n=2; smoke run, not a verdict).
- **T-002 done:** all 3 LLMs installed; bootstrap verified. `gemma3:4b` `[M]`: gen ≈15 tok/s, cold prefill ≈55–70 tok/s, runner RSS 3.5→5.4 GB as context grows to ~2k.
- **T-005 (S1) done:** ASR (faster-whisper/Moonshine/Parakeet) RTF ≤0.14 `[M]` on TTS-synth speech, Kokoro TTFA ≈1.2 s, Piper RTF 0.69, Vulkan gives no gain (iGPU dropped by Ollama). Component latencies fit D-04; full-loop p50 still to be measured (T-009/T-011).
- **T-009 (S6/S7) done:** 4b pipelined p50 ≈4.3–4.7 s (target ≤6 met with pipelining+pre-warm; D-04 gate ≤8 s not triggered), soak peak RSS 5.5 GB. T-007a gold set done (needs owner spot-check).
- **S3 (T-007) conditional pass:** 4b confirmed sentence P .98/R .85, edit P .835/R .71, category .85; 1.7b not usable for analysis.
- **2026-11-09:** D-02 profile received (Urdu L1, GA reference, intermediate). Gold GEC v0.1 (8 fixes) ⇒ S3 meets the 85/60 bar (P .871 / R .747). Kits for T-006/T-008/T-010 built by Composer, reviewed, committed (143 tests).
- **Next action (owner):** record S2 + S5 (`spikes/OWNER_RECORDING.md`, ≈30 min), rate S4 (`spikes/out/s4/RATE_ME.md`), spot-check 30 gold rows (`docs/research/gold-gec-owner-review.md`). Then agent: analyse ⇒ T-011 report + go/no-go ⇒ T-012.

## Completed (this session)
- Researched competitors, local ASR/TTS/LLM/pronunciation/GEC/voice-cloning feasibility, learning science, Cursor capabilities (docs 02, 03).
- Measured hardware: i5-11320H 4C/8T, 14 GiB RAM (≈5.7 free with IDE open), Iris Xe only, Python 3.14.4, Ollama 0.40.15 present (not running as service).
- Wrote documentation set v0.1 (docs 01–13), ROADMAP, DECISIONS, TASKS, HANDOFF.
- Created Cursor setup: 3 rules, 8 project skills, 2 read-only subagents, `scripts/docs_check.py`; initialised git (no commits yet).

## Document status (all Draft v0.1 until owner approves)
| Doc | State | Doc | State |
|---|---|---|---|
| 01 Vision | Draft | 08 AI/speech arch | Draft (P0 will refine) |
| 02 Market research | Draft | 09 Data model | Draft |
| 03 Local AI feasibility | Draft (estimates → P0 measures) | 10 LLD/API | Draft (P1 detailed, P2+ outline) |
| 04 Requirements | Draft | 11 Security/privacy | Draft |
| 05 Learning methodology | Draft | 12 Testing | Draft |
| 06 Product design | Draft | 13 Cursor workflow | Draft |
| 07 HLD | Draft | | |

## Top risks (details: docs 03, 08)
1. **Voice latency on CPU** (est. 5–8 s/turn) — S1 spike, go/no-go.
2. **ASR "repairs" learner errors** — dual-pass design; S2 spike.
3. **False grammar/pronunciation flags erode trust** — precision-first tiers, dispute button, gold-set gates.
4. **RAM ceiling (14 GB)** — sequential model loading; S7 soak.
5. **Content authoring effort** (concept cards need owner review) — start with 8 grammar concepts.

## Open owner questions
See DECISIONS.md §A (D-01…D-09). Minimum to unblock Phase 0: D-01, D-03, D-04, D-05 (+ D-02 profile inputs).

## Verification state of Cursor setup
- **Static (done, passing):** `python3 scripts/docs_check.py` → 0 errors (frontmatter, name==folder, ≤500 lines, one-level refs, links, ID cross-refs). Negative-tested: it catches bad skill names, broken links, undefined IDs.
- **Live discovery (NOT yet confirmed):** a fresh subagent started in the *same chat* did not see the `coach-*` skills, subagents, or the core rule — Cursor indexes these when a chat starts. **Owner action:** open a **new chat** in this project, then check Customize → Skills (expect 8 `coach-*`), type `/coach-`, and look for the rule in the context-ring breakdown. If they don't appear, tell the agent; fallback is `.agents/skills/` (also a supported location).
