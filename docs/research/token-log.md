# Token & model usage log

> Cursor shows exact token usage only in its UI (context ring / usage dashboard). Agents cannot read it, so every number here is an **estimate `[E]`** (chars ÷ 4) unless the owner pastes the dashboard figure `[M]`. Update one row per delegated task.
> Policy: delegate code and bulk authoring to `composer-2.5-fast` (D-10-compliant, cheapest); the planning model only plans, reviews and edits docs; read doc *sections*, not whole docs; subagent final messages are capped at 10–12 lines.

| Date | Task | Who | Model | Reads/context | Output | Est. tokens | Notes |
|---|---|---|---|---|---|---|---|
| 2026-11-08 | T-005 S1 speech legs + redo | subagent | composer-2.5 | — | — | not recorded | first run needed a redo (sine-wave ASR invalid) |
| 2026-11-08 | T-009 full-loop bench + soak | subagent | composer-2.5-fast | brief + ~10 spike modules | 1 probe + tests + reports | ≈ 60k–100k `[E]`, ~35 min wall (mostly the 30-min soak) | first pass had 3 validity bugs ⇒ T-009b |
| 2026-11-08 | T-009b corrected re-run | subagent | composer-2.5-fast | brief + loop.py | fixes + reports | ≈ 40k–70k `[E]`, ~40 min wall | probe still sequential + resets too frequent ⇒ T-009c. lesson: put validity checks (one model resident, stable prefix, no repeated prompts) in the original brief |
| 2026-11-08 | T-007a gold GEC set | subagent | composer-2.5-fast | brief + 3 doc sections | 150-row JSONL + validator + 6 tests | ≈ 25k–40k `[E]`, short run (~4 min) | reviewer fixed 2 of 24 spot-checked labels (≈8% error rate ⇒ owner review advised) |
| 2026-11-08 | T-009c pipelined + pre-warm re-measure | subagent | composer-2.5-fast | brief + loop.py | fixes + reports | ≈ 50k–90k `[E]`, ~40 min wall | final loop numbers; reviewer found short-opener bias |
| 2026-11-09 | T-007b S3 eval (first pass) | subagent | composer-2.5-fast | brief + 5 spike modules | runner + metrics + 65 tests + report | ≈ 50k–80k `[E]`, ~30 min LLM wall | edit metrics invalid (whole-sentence edits) ⇒ T-007c |
| 2026-11-09 | T-007c S3 redo (diff-derived edits) | subagent | composer-2.5-fast | brief + gec modules | diff module + metrics + 72 tests + report | ≈ 60k–90k `[E]`, ~27 min LLM wall | classifier failed; reviewer diagnosed from cached checkpoint (cheap) ⇒ T-007d |
| 2026-11-09 | T-007d classifier fix (reuse cached corrector) | subagent | composer-2.5-fast | brief + gec modules | classifier + metrics + 74 tests + report | ≈ 40k–70k `[E]`, ~18 min LLM wall | bar FAIL; reviewer found guard substring bug ⇒ T-007e |
| 2026-11-09 | T-007e guard fix + sentence-exact metric (offline recompute) | subagent | composer-2.5-fast | short prompt | guard fix + new metric + 82 tests + report | ≈ 15k–30k `[E]`, 0 LLM wall | fast; but mislabelled encoding mismatches as genuine ⇒ T-007f |
| 2026-11-09 | T-007f insertion/deletion matching fix (offline) | subagent | composer-2.5-fast | short prompt | metric fix + 91 tests + report | ≈ 15k–30k `[E]`, 0 LLM wall | S3 series closed |
| 2026-11-09 | Gold v0.1 review + S3 recompute | main | planning model | gold file + 2 report reads | 8 label fixes, review sheet | ≈ 25k–40k `[E]`, 0 LLM wall | no delegation needed: existing `--recompute-t007d` CLI; bar now met |
| 2026-11-09 | T-008 S4 blind kit (+ gold test ranges, report-dir test fix, md parser) | subagent | composer-2.5-fast | brief with validity checks | generator + scorer + tests; 120 replies | ≈ 50k–90k `[E]`, ~11 min LLM wall | no redo; review found test pollution (13 fake S3 reports, now `invalid-test-fakes/`) and md tables not parsed |
| 2026-11-09 | T-006/T-010 recording kit + S2/S5 analysers | subagent | composer-2.5-fast | brief with validity checks | recorder, 2 analysers, 7 test files, ~3.1 GB downloads | ≈ 90k–150k `[E]`, ~95 min wall (mostly downloads) | no redo; review of cached report found the false-candidate cause was mis-explained (ASR-B spelling splits, not punctuation) ⇒ filter follow-up |
| 2026-11-08 | Planning/briefs (this session) | main | planning model | TASKS, HANDOFF, DECISIONS, 4 doc sections | 2 briefs + log | ≈ 20k in / 4k out `[E]` | targeted reads only |

**Owner check (30 s):** after each task, paste the per-chat usage from Cursor → Settings → Usage (or the context ring) next to the row; this turns `[E]` into `[M]`.

**Running estimate `[E]` (all subagents `composer-2.5-fast` except T-005 `composer-2.5`):** T-009 series ≈150–260k, T-007 series (a–f) ≈ 230–400k, planning/review in the main model ≈ 150–250k (long session, mostly small reads). Lesson: 6 of the ~11 delegated runs were re-dos; the cheapest fix each time was reviewing cached results/checkpoints in the main model before delegating. Put validity checks (one model resident, no repeated prompts, spans computed by code, metric sanity on a 5-row sample) into briefs up front.
