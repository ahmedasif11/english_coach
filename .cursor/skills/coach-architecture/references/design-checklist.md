# Design review checklist

- [ ] Traces to FR/NFR/ADR ids.
- [ ] Profiles (D-14): `local-offline` has no outbound calls, loopback only, models local and checksummed; `hosted` egress only to configured providers, auth + `user_id` scoping, cost limits.
- [ ] Budgets: live RAM ≤6.5 GB; turn latency p50 ≤6 s; analysis ≤10 min per 10-min session — recomputed with this change.
- [ ] Single writer: only `learner/` mutates observations/mastery/profile memory.
- [ ] LLM outputs are schema-constrained and validated; no LLM tool/network access; user text treated as data.
- [ ] Provider Protocol used; implementation swappable; typed errors + timeouts + degradation path defined.
- [ ] Module dependency rule respected (api → engines → learner/providers/storage).
- [ ] DB: migration written/planned, indices, integrity rules, rebuildability of derived tables.
- [ ] Failure modes: crash mid-turn, model OOM, job restart — resume/idempotence defined.
- [ ] Security/privacy: data dir permissions, Host/Origin/token checks, retention/delete behaviour.
- [ ] Testability: unit/contract/eval/E2E layer chosen (doc 12).
- [ ] Simpler alternative considered and rejected for a stated reason.
