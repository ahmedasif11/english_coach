# 12 — Testing & Quality Strategy

> **Status:** Draft v0.1. **Summary:** Most risk is in *AI quality* and *state logic*, not CRUD. So: deterministic engines get strong unit/property tests; AI components get **gold-set evals with numeric gates**; the whole loop gets **simulated-learner** tests; latency/RAM/offline are checked by harnesses; real-world precision is measured by the owner's weekly audit.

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
| Isolation & auth (PL) | two users, every endpoint and job; token expiry; WS ticket | pytest + httpx/websockets | zero cross-user reads (NFR-017) |
| API contract (PL) | OpenAPI + WS schema snapshot; generated TS/Dart clients compile | pytest + codegen in CI | snapshot diff reviewed (NFR-014) |
| Deploy smoke (PL) | compose up, migrate, health/readiness, one scripted session with fake providers | script | passes on a clean host (NFR-015). **As built (T-062, 2026-12-08):** `scripts/compose_smoke` sets `ENGLISH_COACH_SMOKE_FAKES=1` and `deploy/models.smoke.yaml`, checks health/ready on HTTP+HTTPS, then `scripts/compose_smoke_ws.py` (Google HMAC sign-in, one `/ws/v1` text turn, no `end`). Unit gate: `backend/tests/unit/test_fake_smoke.py`. **CI image (T-058):** `.github/workflows/image.yml` builds `deploy/Dockerfile` without compose. |
| Human audit | Owner rates 20 random flags/week (valid / not / ASR error) | in-app dispute stats | NFR-007 trend; feeds threshold tuning |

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
