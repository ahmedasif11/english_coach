# Evaluation assets (P0)

## `gold_gec.jsonl`

Hand-labelled spoken-style learner sentences for GEC detector precision/recall and classifier accuracy (doc 08 §4, doc 12 §2).

**Schema (one JSON object per line):** `id`, `text`, `source`, `label` (`incorrect` | `correct` | `acceptable`), `edits[]` (`start`, `end`, `original`, `replacement`, `category`), `corrected`, optional `notes`.

**Provenance:** `source: agent_synthetic_v0` — original agent-written text for v0; not copied from restricted corpora. Owner-recorded rows may replace or augment later.

**Categories:** `gec_taxonomy.json` (ERRANT-style ids). Every edit `category` must appear there.

**Validate / stats:**

```bash
uv run python -m spikes.gold_gec --stats
uv run pytest tests/spikes/test_gold_gec.py -q
```

## Adding owner rows

Append new lines with unique `id` (e.g. `owner_001`), set `source` to your provenance string, keep offsets exact. Re-run validator and tests.
