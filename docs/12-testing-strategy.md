# 12 — Testing & Quality Strategy

> **Status:** Draft v0.1 (2026-12-10: §1.1 P2 test plan; T-081 replayed locked evals PASS, Playwright still absent; 2026-12-11: §1.2 P4 test plan; gate 2 approved, tests land with each task). **Summary:** Most risk is in *AI quality* and *state logic*, not CRUD. So: deterministic engines get strong unit/property tests; AI components get **gold-set evals with numeric gates**; the whole loop gets **simulated-learner** tests; latency/RAM/offline are checked by harnesses; real-world precision is measured by the owner's weekly audit.

## 1. Test layers
| Layer | Scope | Tools | Gate |
|---|---|---|---|
| Unit | mastery fold, planner scoring, fluency metrics, taxonomy mapping, divergence alignment, chunker, turn policy | pytest, hypothesis (property tests) | ≥80% line coverage on `learner/`, `planner/`, `analysis/`; all AC-6-style invariants |
| Contract | provider Protocol conformance with fakes; REST/WS schemas | pytest + schemathesis/httpx; websockets test client | 100% endpoints in doc 10 have tests |
| Integration | pipeline stages with real small models on fixture audio; DB migrations up/down; job resume after kill | pytest (slow marker) | Stage idempotence; resume works |
| **AI eval (gold sets)** | GEC detector, LLM classifier, ASR fidelity, dual-pass divergence, pronunciation flags | `scripts/run_evals` → `evals/reports/*.md` | Precision of `confirmed` ≥85% (grammar), ≥70% (pron); planted-error surfacing ≥70% |
| **Simulated learner** | Synthetic learners with known error profiles run 30 simulated days through observe→mastery→plan→practice | pytest | Planner targets the true weaknesses within 5 days; **never Mastered prematurely**; regression detected |
| E2E | Browser flow with fake mic audio (Chromium `--use-file-for-fake-audio-capture`) | Playwright | Conversation → Review → Practice smoke passes |
| Performance | per-stage latency, RAM, analysis time | `scripts/bench_*` writing JSON | NFR-004/005/006 thresholds; regressions >15% flagged |
| Offline | In-process socket guard while the app lifespan is up (T-032, `backend/tests/integration/`). Full E2E in a network namespace / `docker --network none` is still not built. | pytest; script later | Zero outbound attempts (NFR-001) |
| Security | Host/Origin/token tests; dependency audit; permission checks | pytest, pip-audit, npm audit | doc 11 checklist |
| Content QA | every concept card/exercise validated | `scripts/validate_content` | Schema valid; examples pass GEC checks; owner-reviewed flag |
| Provider conformance (PL) | every registered provider passes the same Protocol + capability tests on fakes or recorded responses; no live paid calls in CI | pytest | all providers green; analysis roles also pass `run_evals` gates per provider (NFR-016) |
| Isolation & auth (PL) | two users, every endpoint and job; token expiry; WS ticket; GET/PATCH `/me` and password change scoped to bearer user | pytest + httpx/websockets | zero cross-user reads (NFR-017); email change 409 if taken; Google 409 AUTH_KIND |
| API contract (PL) | OpenAPI + WS schema snapshot; generated TS/Dart clients compile | pytest + codegen in CI | snapshot diff reviewed (NFR-014) |
| Deploy smoke (PL) | compose up, migrate, health/readiness, one scripted session with fake providers | script | passes on a clean host (NFR-015). **As built (T-062, 2026-12-08):** `scripts/compose_smoke` sets `ENGLISH_COACH_SMOKE_FAKES=1` and `deploy/models.smoke.yaml`, checks health/ready on HTTP+HTTPS, then `scripts/compose_smoke_ws.py` (Google HMAC sign-in, one `/ws/v1` text turn, no `end`). Unit gate: `backend/tests/unit/test_fake_smoke.py`. **CI image (T-058):** `.github/workflows/image.yml` builds `deploy/Dockerfile` without compose. |
| Human audit | Owner rates 20 random flags/week (valid / not / ASR error) | in-app dispute stats | NFR-007 trend; feeds threshold tuning |

## 1.1 P2 tests (design 2026-12-10; written with the code, tests first for deterministic engines)
| Area | Test | Layer | Gate |
|---|---|---|---|
| Mastery fold | AC-6 property: any sequence of `exercise` observations (S1–S3, any rung) never yields Mastered; criteria (a)–(e) each flip state alone; regression; decay; rung-2 factor 0.6; unreviewed / version-mismatched card evidence excluded; anchor rule for (d) | unit + hypothesis | all pass; ≥ 80 % on `learner/` |
| Simulated learner | 30 simulated days for 3 learners with known weak concepts: planner targets the true weakness within 5 days; Today changes after performance changes (AC-5); no Mastered before ≥ 7-day span + delayed probe; regression detected | unit (no models) | doc 12 §1 row |
| Practice stage machine | every transition, cancel/end from each stage, adaptation (≥ 85 % / ≤ 50 % / 3 fails), ladder rungs → credit → one observation, re-queue once, verdict rule (doc 05 §7), S1 transfer never gets a form hint | unit | **T-074 done** — 16 pytest in `test_practice_engine.py` + guards `[M]` 2026-12-10 |
| Item guards | G1–G5 on good and bad fixture items; failing item discarded and logged; curated item without `guard_json` at current `card_version` not served. **As built (T-070, 2026-12-10):** 12 unit tests `[M]`; good fixture exit 0; bad fixture exit 1 names the guard; `--live` exit 2 | unit + `scripts/validate_content` | 0 served items fail a guard |
| Evaluator | choice/text normalisation; spoken check on recorded A/B transcript fixtures (agree → confirmed, disagree → suspected, not fired → `not_attempted`) | unit | all pass |
| Planner | score terms, budget, ≤ 3 items, exactly one cited fact per reason, cold start, skip exclusion, stale rebuild keeps done/skipped | unit | **T-078 done** — 11 pytest in `test_planner.py` `[M]` 2026-12-10; simulated learner: weak concept inside 5 days, Today changes after three confirmed errors, no Mastered from exercises in the first 7 days |
| Routes | every §11.5 route: happy path, 404 other user (NFR-017), 409 active session, idempotent run create, OpenAPI snapshot | contract + isolation | 100 % routes |
| Live text split (ADR-025) | clean rules R1–R3 table tests (fillers, 1–3-token repeats, stutter prefixes, real-word allow-list, never changes inflection); static test: no module under `analysis/`, `learner/`, `review` reads `text_live` | unit + static | all pass |
| Reply rules | repeat filter (question Jaccard 0.6, sentence 0.8, never empties a reply, history stores kept text); nudge eligibility and `plan_json.nudges`; history rebuild byte-identical with nudges | unit | all pass |
| Temp audio (ADR-024) | fake-clock sweep; job `done`/`failed`/`cancelled` deletes temp audio; practice clip deleted on success and on error; export zip has no audio; `GET /audio/{id}` → 404 `AUDIO_NOT_RETAINED`; `review.v1` `audio: false` | unit + integration | **T-076** job/export/route; **T-077** practice clip gone after success and after a raised ASR error `[M]` 2026-12-10 |
| Gemini (ADR-023, postponed; do not build) | recorded SSE fixtures: deltas, final `Usage`, safety block → `ProviderUnavailable`, timeout; `local-offline` + gemini endpoint → `ConfigError`; hosted allow-list = Gemini host only (+ blob host if set); `analysis_llm: gemini` → `ConfigError`; `run_evals --role analysis_llm --provider gemini` exits 1 `no locked eval` with zero HTTP calls; consent gate 409 | provider conformance | no live Google call |
| E2E | fake-mic Talk → Review → Practise this → verdict → Today changed (doc 12 §1 E2E row) | Playwright | smoke passes. **T-081 (2026-12-10):** Playwright is still absent from the repo. This row has no run. |
| Regression | locked evals (`scripts/run_evals`) unchanged after `gmap.v2` refinement and stage 10/10b; analysis wall time on session-18-sized fixture ≤ 600 s | eval + bench | precision ≥ 0.85, S2 gates, NFR-006. **T-081 `[M]` 2026-12-10:** harness exit 0, precision 0.8795, S2 0.875/0.875/0.906. Wall-time bench was not re-run. |

## 1.2 P4 tests (design 2026-12-11, T-085; gate 2 approved 2026-12-11; written with each task)
| Area | Test | Layer | Gate |
|---|---|---|---|
| Lexicon capture | ≤ 8 candidates; gap does not need ASR-B; above-level needs both passes, function-word and name skips, grammar-span skip, previous-coach skip; missing `lemma_band.tsv` → gaps only; Zipf under 4.0 only when the map has no row. **T-090:** 35 pytest `[M]` 2026-12-11 | unit | doc 05 §9.1 |
| Lexicon state | keep schedules; skip × 3 stops proposals; qualifying use ignores proposed/skipped, FSRS reviews, practice, and the nudged turn; Established is never a §6 Mastered row | unit | ADR-027 |
| FSRS wrapper | `practice/` and `analysis/` do not import `fsrs`; again/hard/good map `[E]`; due date moves only through `review_card` | unit + static | ADR-027 |
| Isolation | two users: each new 010 table, export, delete-my-account | isolation | zero cross-user rows (NFR-017) |
| Live stack | `voice/`, `conversation/`, `api/`, `practice/` do not import `simplemma` or `wordfreq` | static | ADR-026 |
| Scenario brief | `SCENARIO:` present, `TOPIC:` absent, line kept by the trim; both ids → 422; unknown id → 422 | unit | ADR-013, ADR-022, ADR-028 |
| Timed talk | 2000 ms silence does not end the turn; `end_turn` and the timer do; retell with another prompt → 422; delta numbers match the two rows | unit | ADR-028 |
| Markers | gold set precision ≥ 85% `[E]`; a point cue outside the first 40 words does not count; no LLM client in the marker module | unit | T-095; a miss stops, it does not add a model call |
| Scenario goals | job elapsed ≥ 570 s → all "not seen" and zero LLM calls; a quote that is not a learner substring is not met | unit | ADR-028 |
| Weekly summary | a number absent from `facts_json` → template; route does not enqueue `analyze_session` | unit | doc 05 §9.5 |
| No better-way | analysis pipeline has no rewrite stage; `review.v1` schema has no rewrite list | static | ADR-028 |
| Guided talk | `POST /sessions` mode `guided_talk` 201; scenario/timed fields 422; fake LLM: edits → `correction` then coach; empty/timeout → coach only; `conversation` emits no `correction`; live modules do not `acquire("analysis_llm")`; Finish still enqueues analyze | unit | ADR-035 |
| Offline | runtime does not fetch word lists; bootstrap is the only writer of `resources/cefrj/` | unit | NFR-001 |

## 2. Gold sets (see doc 08 §9)
Sources: owner-recorded planted-error sentences (consented, stays local), public learner corpora for GEC dev (licence checked, not committed if restricted), synthetic dialogues. Each set: README (provenance, licence), JSONL schema, versioned. **Do not tune on the test split.**

**As built (T-033, 2026-11-19):** `scripts/run_evals` (`python -m evals.harness`) reads the locked S3 and S2 JSON files and writes `evals/reports/p1-eval-*.md`. Gates: confirmed-edit precision ≥ 0.85 (locked **0.8795** `[M]` 2026-11-11, published as 0.880) and filtered planted-error surfacing ≥ 0.70 on each ASR-A engine (0.875 / 0.875 / 0.906 `[M]`). False-candidate rate is printed and not gated (D-13). Default run does not call a model and does not re-decode owner audio. `--live` is a ≤5-row spike-scorer smoke, not a gate. The ASR confidence floor 0.40 `[E]` is still unmeasured.

## 3. Definition of Done (any task)
1. Linked to requirement IDs; acceptance criteria demonstrably met.
2. Tests added/updated and passing; evals rerun if prompts/models/thresholds changed.
3. No new network calls; privacy checklist items touched are re-verified.
4. Docs synchronised (`coach-docs-handoff` checklist); TASKS/PROJECT_STATUS updated.
5. No architecture deviation — or an ADR approved by the owner.
6. Review done (`coach-verify`, built-in `/review` for substantial diffs).

## 4. Regression risk map
| Change | Re-run |
|---|---|
| Prompt/model/GEC threshold | gold-set evals + simulated learner |
| Mastery config | mastery unit/property tests + simulated learner + `rebuild_mastery` diff report |
| Audio pipeline/VAD | latency bench + fake-mic E2E |
| DB schema | migration up/down + export/delete tests |
| Content card | content QA + owner review |

## 5. Known hard-to-test areas (accepted)
Conversational naturalness and pedagogy quality → owner blind ratings per model/prompt change; pronunciation correctness → owner judgement samples; real latency under thermal throttling → repeated 30-min soak.
