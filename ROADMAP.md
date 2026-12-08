# ROADMAP

> **Plan the whole product, build one phase at a time.** Effort labels are *estimates* for one developer using Cursor at ~10–15 h/week; they are not commitments. Each phase ends with a **phase-exit review** (below) before the next starts.
> **Updated:** 2026-12-08 · **Current phase:** **P1 — Talk & Review** (owner exit week open) **in parallel with PL — Platform** (D-14) — see PROJECT_STATUS.md. Eval harness (T-033) gates the locked S2/S3 numbers. Session 18 (2026-11-24) is the latest analyzed talk: first-audio p50 5.1 s `[M]`, review 579 s `[M]`. T-034 is not passed. The owner week and delete-all are still open. Offline on session 18 is owner-stated. PL code: T-038–T-054, T-058, and T-059 done. T-055 evidence recorded 2026-12-08 (`evals/reports/t055-pl-exit-2026-12-08.md`); exit not closed. Next code: T-060, then T-061.

```
P0 Feasibility ─► P1 Talk & Review ─► PL Platform ─► P2 Teach & Master ══ MVP ══► P3 Pronunciation & Listening ─► P4 Vocabulary·Expression·Scenarios ─► P5 Depth & Polish
   (1–2 wk)          (3–5 wk)         (4–7 wk)         (4–6 wk)                      (4–6 wk, gated by S5)          (4–6 wk)                              (open-ended)
```

## P0 — Feasibility & Foundation  *(status: **done** 2026-11-11; D-13 conditional GO)*
- **Deliverables:** spike report, `config/models.yaml`, harness, bootstrap — **delivered** (T-011).
- **Exit criteria (met):** turn p50 ≤6 s `[M]` synthetic · S2 surfacing ≥70% (false-candidate conditional) · RAM ≤6.5 GB `[M]` · GEC P ≥85% on `owner_reviewed_v1` · models chosen · **owner exit D-13**.

## P1 — Talk & Review  *(status: **in progress**; first usable alpha, v0.1)*
- **Objective:** natural offline voice conversation that ends with a trustworthy, evidence-backed Review and starts the persistent learner model.
- **Features:** FR-001, 002(light), 003, 010–014, 020, 022(basic), 023, 025, 026, 028, 030, 031, 032(basic), 035, 040, 045, 080–082; NFR-001…009.
- **Depends on:** P0 exit (D-13); D-01, D-04, D-11/ADR-014.
- **Constraints (D-13):** S2 false-candidate gating before surfacing; no phoneme flags (S5); conversation/analysis model `qwen3:4b-instruct`; re-verify latency on real voice.
- **Deliverables:** running app (Setup, Onboarding, Conversation, Review, History, Settings/Data); migrations 001; analysis pipeline stages 1–8,10,11; eval reports; offline test.
- **Exit criteria:** AC-1, AC-2, AC-7 pass; AC-3 (persistence/disputes); 1 week of owner daily use; owner audit ≥85% valid confirmed flags; all P1 tests green.

## PL — Platform: several clients, deployed backend, swappable providers  *(status: **in progress** 2026-12-08, D-14; T-038–T-054, T-058, T-059, and T-060 done; T-055 evidence in, exit open; next code T-061)*
- **Objective:** the web app and a Flutter Android app share one versioned backend; the backend can be deployed; every model role can point at a local model or a paid API by config. `local-offline` stays the default profile. **2026-12-08:** T-054 done (`2ba98ca`, `049989e`): Android client in `mobile/`. `flutter test` 14 passed `[M]`. No device run. T-058 done (`33c87e9`): encrypted backup, app DB role, CI image build, `docs/deploy.md`. `compose_smoke` exit 0 `[M]`. **T-055** evidence is in (`evals/reports/t055-pl-exit-2026-12-08.md`): suite **598** passed / **1** failed `[M]` (privacy allow-list vs `mobile/lib/audio/*.dart`). Exit stays open. T-059 done (privacy allow-list). T-060 done (`test_auth.py` **14** passed `[M]`; hosted account delete only). Next code is **T-061** (cross-user HTTP tests).
- **Features:** FR-083; NFR-001…003 (profile-scoped), NFR-014…018; ADR-016…019.
- **Depends on:** D-14 ✓. Owner decisions D-15 (hosting), D-16 (hosted storage), D-17 (sign-in) block only their own tasks. Runs alongside the P1 owner week (T-034); code tasks start with config and providers, which do not change P1 behaviour.
- **Order:** config v2 → provider registry + neutral LLM contract → egress policy → ModelManager split → first remote provider + per-provider evals → per-user data → auth → API v1 + WS v1 + uploads → runtime split → Postgres/object storage → web client on v1 → containers/TLS/CI → Flutter client → exit verify (TASKS T-038…T-055).
- **Why before P2:** P2 adds `mastery_state` and practice tables; adding `user_id` first avoids a second tenancy migration.
- **Exit criteria:** `local-offline` passes all P1 tests and evals unchanged; one role switched to a paid API by config only, with no route or engine diff; analysis on any new provider passes the locked eval gates or stays disabled; two-user isolation tests green; web + Flutter complete Talk → Review against a deployed backend over TLS; account deletion works; cost limits enforced.

## P2 — Teach & Master (grammar)  *(MVP complete, v0.2)*
- **Objective:** close the loop — practise weaknesses with teaching, gated by honest mastery; planner decides what's next.
- **Features:** FR-022, 024, 029, 041–044, 050–056, 070; ≥8 concept cards (owner-reviewed); delayed probes; Today screen; simulated-learner tests.
- **Depends on:** P1 exit; D-09; PL per-user data (T-046) recommended first.
- **Deliverables:** Practice Engine, mastery engine live, planner, Progress screen, content validator, content cards.
- **Exit criteria:** AC-4, AC-5, AC-6; 2 weeks real use; at least 3 concepts moved Needs practice→Improving with evidence; no premature "Mastered".

## P3 — Pronunciation & Listening  *(gated by spike S5 result)*
- **Objective:** phoneme-level, L1-aware pronunciation practice with honest confidence; listening via dictation/shadowing.
- **Features:** FR-033, 034, 057, 059(part); phoneme provider, tips table, replay-vs-model; pron concepts.
- **Exit criteria:** ≥70% of pronunciation flags judged valid by owner over 100 samples; measurable reduction in targeted confusions across 3 weeks. If S5 fails, re-scope to read-aloud + shadowing only.

## P4 — Vocabulary, Expression & Scenarios
- **Features:** FR-021, 027, 032(full), 036, 058, 060, 061, 071; FSRS lexicon; productive-recall steering; scenarios; impromptu talks; naturalness upgrades; weekly summary.
- **Exit criteria:** lexicon items reach "used unprompted" criterion; weekly summary useful (owner rating); scenario realism acceptable.

## P5 — Depth & Polish *(optional items chosen by data)*
FR-015 barge-in, FR-016 own-voice playback (D-06), FR-072 time-capsule; L1-adaptive tuning; BKT/Elo if data justify; installer/packaging; performance upgrade path (second machine/GPU on LAN, TLS+auth ADR first).

## Phase-exit review (required)
1. Run `coach-verify` (tests, evals, privacy checklist, DoD). 2. Compare delivered vs exit criteria; list gaps. 3. Update docs via `coach-docs-handoff` (status, decisions, requirement statuses). 4. Owner retro: what hurt/helped in real use. 5. Re-prioritise remaining phases using real data (`coach-plan-tasks`); owner approves next phase. 6. Tag release; refresh HANDOFF.md.

## Dependency summary
P0 → P1 → PL → P2 → (P3, P4 independent after P2; P3 first if S5 passes) → P5. Content authoring (concept cards) is a continuous track from P2 onward.
