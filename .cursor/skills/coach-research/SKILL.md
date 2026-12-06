---
name: coach-research
description: Research competitors, learning science, and local-AI options (Ollama LLMs, ASR, TTS, pronunciation, GEC, voice cloning) for the English Coach project with sourced, labelled evidence, licence and hardware-feasibility checks. Use when evaluating a product, model, library, benchmark, or licence, or when docs 02/03 need updating. Does not change requirements or architecture.
---

# Coach Research

Produces **sourced, labelled findings** that other skills consume. Never decides scope or architecture.

## Read first
`docs/02-market-research.md` and `docs/03-local-ai-feasibility.md` (only the relevant section), existing notes in `docs/research/`, constraints in `DECISIONS.md` (free/local/offline for `local-offline`; `hosted` per D-14). Reference hardware: i5-11320H, 14 GB RAM, CPU-only.

## Workflow
1. **State the question** and *which decision it informs* (D-/ADR-/FR- id). If none, stop — don't research for its own sake.
2. **Check existing notes** in `docs/research/` and docs 02/03; avoid redoing work.
3. **Delegate broad searching** to the `coach-researcher` subagent (keeps web noise out of main context). Give it the question, constraints, and the required output format.
4. **Verify key claims** against primary sources (repo README/LICENSE, model card, paper) — at least 2 independent sources for anything that drives a decision.
5. **Label every claim**: `[S]` sourced · `[M]` measured on reference HW · `[E]` estimate · `[V]` still to verify · `[A]` own assessment. Vendor marketing = `[V]` unless independently confirmed.
6. **Local-AI checklist** for each candidate model/tool: licence (and attribution/NC limits) · disk/RAM · CPU speed on *similar* hardware · offline-capable · quality evidence for *learner/non-native English* · maintenance status (retired/unmaintained?) · Python 3.12 compatibility · safe format (safetensors/ONNX/GGUF, no untrusted pickle) · fit in the RAM budget (doc 03 §3).
7. **Benchmarks**: never claim speed from other machines as measured. If a number matters, create a spike task (see [benchmark protocol](references/benchmark-protocol.md)).
8. **Write up** with the [research note template](references/research-note-template.md) into `docs/research/<topic>.md`; fold only a *summary table + implication* into doc 02/03.
9. **Hand off**: list decision implications and propose (not make) DECISIONS entries.

## Outputs
`docs/research/<topic>.md` (note) · updated summary rows in docs 02/03 · list of proposed decisions/spikes.

## Quality checks
- Every table row has an evidence label and a source or "spike needed".
- Dates recorded (tools change fast); today's year used in searches.
- Free/local/offline fit stated explicitly; paid/cloud options only for `hosted` tasks, with price and data terms.
- Conflicting sources are reported, not averaged away.

## Boundaries
Do not edit requirements, architecture, or code. Do not install/download models without an approved task (TASKS/D-05). Never recommend paid APIs as a fallback for `local-offline`.
