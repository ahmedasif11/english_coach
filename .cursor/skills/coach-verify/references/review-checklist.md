# Review checklist

**Correctness**
- [ ] Meets each FR/NFR/AC in the brief; edge cases (empty audio, silence, very long utterance, ASR empty, model timeout, DB locked, restart mid-job).
- [ ] Deterministic engines are pure/testable; time injected via `core/clock`.

**Invariants**
- [ ] Only `learner/` writes observations/mastery/profile memory; status changes logged.
- [ ] LLM output validated against schema and enums; quoted spans exist in transcript.
- [ ] Heavy models acquired/released via ModelManager; RAM budget respected.

**Privacy & security**
- [ ] No outbound network; bind 127.0.0.1; Host/Origin/token checks intact.
- [ ] No personal data in repo/logs; file permissions; no `pickle`/unsafe `torch.load`.
- [ ] User text is data, not instructions, in prompts.

**Performance**
- [ ] Hot-path allocations/copies reasonable; no blocking calls in the event loop; heavy work in workers.
- [ ] Latency/RAM measured if touched (`[M]` recorded).

**Reliability**
- [ ] Timeouts and typed errors; graceful degradation (text-only, skip ASR-B); idempotent jobs.

**Tests & docs**
- [ ] Tests fail before/pass after; no flaky timing; slow tests marked.
- [ ] Docs, TASKS, PROJECT_STATUS updated; DECISIONS entry for any deviation.
