# S8 — Better-way naturalness rewrites

> **Status:** Spike closed 2026-12-11 (T-086). **FR-027:** not shipped — S8 **fail** (ADR-028).  
> **Labels:** `[M]` measured on reference HW, `[E]` estimate / pass bar. Meaning ratings are agent judgments under owner delegation, not a blind owner rating.

## Question

Can `qwen3:4b-instruct` (temperature 0, one call per sentence) plus a deterministic guard propose a **more natural** phrasing that **keeps meaning**, without grammar correction or new facts?

## Method

| Item | Detail |
|---|---|
| Item bank | `evals/s8_items.jsonl` — 40 agent-written unnatural B1 collocations (Urdu-L1 flavour, grammatical) + 20 natural controls |
| Model | `qwen3:4b-instruct`, `think:false`, JSON `{"rewrite": "..." \| "none"}` |
| Guard (`spikes/s8_guard.py`) | Content-word lemmas kept (stdlib `crude_lemma`); token edit distance ≤ `[E]` **8**; no grammar-only tweaks (`gec_diff`); no new numbers or proper names |
| Shown-row ratings | `spikes/out/s8/ratings.csv` — meaning kept (y/n), better/same/worse. Planned as a blind owner rating. Closed as an agent judgment under owner delegation (see Verdict). |
| Aggregate report | `spikes/reports/S8-naturalness-2026-12-11T13-18-52.337991+00-00.json` |

## Pass bars `[E]`

| Criterion | Bar |
|---|---|
| Shown rewrites | ≥ **85%** rated meaning kept **and** more natural (better) |
| Controls | ≤ **10%** of control items get a rewrite **shown** (after guard) |
| Latency input | Mean seconds per sentence `[M]` (feeds T-085 time budget) |

**Control show-rate bar:** measured **20%** `[M]` on 2026-12-11 — **misses** the ≤10% `[E]` gate (4 of 20 controls shown).

**Meaning bar:** **3/8 = 0.375** rated meaning kept and more natural. That misses ≥ 85% `[E]`. The owner delegated these eight judgments on 2026-12-11 ("what you think is good according to the project"). They are agent judgments written in `spikes/out/s8/ratings.csv`, not a blind owner rating. Either miss is enough for a fail; the control rate is the measured one.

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

## Verdict

**Fail.** FR-027 is not built in P4 (ADR-028). Per-sentence time stays the budget input if a later decision retries the feature: mean **1.948 s**, p50 **1.870 s**, p95 **2.194 s** `[M]` (n=60).

## Owner rating

**Delegated.** The owner did not fill the sheet. On 2026-12-11 they told the agent to apply the project rubric. The eight shown rows in `spikes/out/s8/ratings.csv` carry that agent judgment (`meaning_kept_y_n`, `better_same_worse`). The owner may replace those cells.

## Commands

```bash
uv run python spikes/s8_naturalness.py
uv run pytest tests/spikes/test_s8_guard.py tests/spikes/test_s8_naturalness.py -q
```

## Notes

- ADR-004: LLM proposes, code disposes (guard drops unsafe rewrites).
- JFLEG optional fetch stays under `spikes/out/` only (CC BY-NC-SA); not committed.
- T-086 is closed as a fail. A later retry needs a new decision; this report is not a pass.