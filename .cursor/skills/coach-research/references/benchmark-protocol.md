# Benchmark protocol (reference machine)

Use for every spike so numbers are comparable and honest. Only run under an approved task.

1. **Record environment**: CPU model, RAM, kernel, Python/uv version, library + model versions/quantisation, Ollama version, `OMP_NUM_THREADS`, power profile (AC, performance), other heavy apps closed (note if IDE open).
2. **Warm vs cold**: report cold-load time separately; discard first run for steady-state numbers.
3. **Runs**: ≥5 per condition; report median and p95 (min/max if <10 runs).
4. **Inputs fixed**: same audio files/prompts across candidates (stored under `evals/` or `spikes/fixtures/`; no personal recordings committed).
5. **Metrics**: latency per stage (ms), real-time factor (compute/audio), tokens/s (prefill and decode separately via Ollama `prompt_eval_*`/`eval_*`), peak RSS (sample `/proc`), WER or task-specific accuracy, thermal throttling note for runs >5 min.
6. **Quality metrics must be task-true**: ASR fidelity = planted errors surfaced (not just WER); GEC = precision/recall on gold set; conversation = blind owner rating.
7. **Output**: JSON to `spikes/out/` (git-ignored) + a summary table in `docs/research/p0-spike-report.md` labelled `[M]` with the environment block.
