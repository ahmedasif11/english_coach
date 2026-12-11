# S8 — Better-way naturalness rewrites

> **Status:** Spike measured 2026-12-11 (T-086). **FR-027 decision:** undecided — owner has not rated shown rewrites.  
> **Labels:** `[M]` measured on reference HW, `[E]` estimate / pass bar.

## Question

Can `qwen3:4b-instruct` (temperature 0, one call per sentence) plus a deterministic guard propose a **more natural** phrasing that **keeps meaning**, without grammar correction or new facts?

## Method

| Item | Detail |
|---|---|
| Item bank | `evals/s8_items.jsonl` — 40 agent-written unnatural B1 collocations (Urdu-L1 flavour, grammatical) + 20 natural controls |
| Model | `qwen3:4b-instruct`, `think:false`, JSON `{"rewrite": "..." \| "none"}` |
| Guard (`spikes/s8_guard.py`) | Content-word lemmas kept (stdlib `crude_lemma`); token edit distance ≤ `[E]` **8**; no grammar-only tweaks (`gec_diff`); no new numbers or proper names |
| Owner ratings | `spikes/out/s8/ratings.csv` — meaning kept (y/n), better/same/worse (blind to item category) |
| Aggregate report | `spikes/reports/S8-naturalness-2026-12-11T13-18-52.337991+00-00.json` |

## Pass bars `[E]` (owner judges later)

| Criterion | Bar |
|---|---|
| Shown rewrites | ≥ **85%** rated meaning kept **and** more natural (better) |
| Controls | ≤ **10%** of control items get a rewrite **shown** (after guard) |
| Latency input | Mean seconds per sentence `[M]` (feeds T-085 time budget) |

**Control show-rate bar:** measured **20%** `[M]` on 2026-12-11 — **misses** the ≤10% `[E]` gate (4 of 20 controls shown).

## Measured results `[M]` (2026-12-11, n=60)

| Metric | Value |
|---|---|
| Shown rewrite count (total) | **8** (4 unnatural, 4 control) |
| Control rewrite show rate | **0.20** (4 / 20) |
| Seconds per sentence — mean | **1.948** s |
| Seconds per sentence — p50 | **1.870** s |
| Seconds per sentence — p95 | **2.194** s |
| Guard rejects — `content_lemma_dropped` | **45** |
| Guard rejects — `corrector_like` | **4** |
| Guard rejects — `token_edit_distance` | **1** |
| Guard rejects — `unchanged` | **3** |

Dominant guard rejection is **`content_lemma_dropped`** (rough lemma retention is strict for paraphrases).

## Owner rating

**Not started.** FR-027 remains **undecided** until `spikes/out/s8/ratings.csv` is filled for the **8** shown rows and pass bars on meaning/naturalness are reviewed.

## Commands

```bash
uv run python spikes/s8_naturalness.py
uv run pytest tests/spikes/test_s8_guard.py tests/spikes/test_s8_naturalness.py -q
```

## Notes

- ADR-004: LLM proposes, code disposes (guard drops unsafe rewrites).
- JFLEG optional fetch stays under `spikes/out/` only (CC BY-NC-SA); not committed.
- T-086 remains open until owner ratings and pass-bar review.