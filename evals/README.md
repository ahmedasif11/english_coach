# Evaluation assets (P0)

## `gold_gec.jsonl`

Hand-labelled spoken-style learner sentences for GEC detector precision/recall and classifier accuracy (doc 08 §4, doc 12 §2).

**Schema (one JSON object per line):** `id`, `text`, `source`, `label` (`incorrect` | `correct` | `acceptable`), `edits[]` (`start`, `end`, `original`, `replacement`, `category`), `corrected`, optional `notes`.

**Provenance:** most rows `agent_synthetic_v0`; 30-row spot-check rows `owner_reviewed_v1` (2026-11-11, owner-approved AI-assisted external chatbot). Owner-recorded rows may replace or augment later.

**Categories:** `gec_taxonomy.json` (ERRANT-style ids). Every edit `category` must appear there.

**Validate / stats:**

```bash
uv run python -m spikes.gold_gec --stats
uv run pytest tests/spikes/test_gold_gec.py -q
```

## Adding owner rows

Append new lines with unique `id` (e.g. `owner_001`), set `source` to your provenance string, keep offsets exact. Re-run validator and tests.

## P1 regression harness (T-033)

```bash
uv run python -m evals.harness          # offline gates; or ./scripts/run_evals
./scripts/run_evals --live --limit 2  # optional smoke (not a gate)
uv run python -m evals.harness --role analysis_llm --provider ollama
uv run python -m evals.harness --role asr_a --provider parakeet
```
Per-provider replays one locked gate on the spike JSON only (no model calls). Pairs without a locked gate exit 1 with `no locked eval`.
