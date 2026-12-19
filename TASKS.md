# TASKS

> **Only the current phase is broken into tasks.** Later phases are broken down at the previous phase exit using the `coach-plan-tasks` skill (avoids stale speculative tasks).
> **Status:** `todo` · `doing` · `blocked` · `done`. One `doing` task at a time. IDs never reused.
> **Updated:** 2026-12-19 · **Current phase:** P4 (gate 2 approved; **T-091…T-098** done; **T-099** open; **T-124** **T-125** **T-126** **T-127** done) + P2 (T-081 open) + PL (T-055 open). P1 owner-closed (T-034). **T-123 done.** **T-104 done.**

## Task brief (required before any significant implementation task)
```
T-xxx <title>
What:        <outcome in 1–2 lines>
Requirements: <FR/NFR/AC ids>          Decisions/ADRs: <ids>
Docs to read: <doc § list — targeted sections only>
Workflow:    <skill(s) + mode: Plan / Agent / subagent>
Files/components touched: <paths/modules>    Out of scope: <explicit>
Verify:      <tests/evals/commands + expected result>
Depends on:  <T-ids>        Risks: <short>
```

## Phase 0 — Feasibility & Foundation
| ID | Task | Req/Decision | Owner | Depends | Status |
|---|---|---|---|---|---|
| T-001 | Owner reviews planning package; answers D-01…D-08 (+D-09 optional) and supplies D-02 profile inputs | D-01…D-09 | owner | — | **done** 2026-11-09 — D-02 profile supplied (Urdu L1, GA reference, intermediate, speaking-confidence goal) |
| T-002 | Install & verify Ollama, `uv`, Python 3.12; pull candidate LLMs (qwen3:4b-instruct, gemma3:4b, qwen3:1.7b) | D-05, ADR-011 | agent | T-001 | **done** 2026-11-08 — uv 0.13.7 + Python 3.12.16; Ollama 0.40.15 (user-run `ollama serve`); `qwen3:1.7b`, `qwen3:4b-instruct`, `gemma3:4b` installed; `scripts/bootstrap` run for real (idempotent, exit 0) |
| T-003 | Create stack rules (`backend-python.mdc`, `frontend-react.mdc`) and `scripts/bootstrap` skeleton | D-01, D-08 | agent | T-001 | **done** (bootstrap now run for real: passes, idempotent); 2026-11-09 frontend rule replaced by `frontend-nextjs.mdc` (D-11) |
| T-003b | Git: baseline commit, hardened `.gitignore`, `git-workflow.mdc`, versioned pre-commit guard in `scripts/git-hooks/` (blocks personal data, model weights, secrets, files > 1 MB) | D-12 | agent (hook script: Cursor model, D-10) | — | **done** 2026-11-09 |
| T-004 | Spike harness in `spikes/` (timers, RSS sampler, audio fixtures, JSON report writer) | NFR-004/005, D-10 | agent (implementer: `composer-2.5`) | T-002 (only the two installed LLMs needed to start) | **done** 2026-11-08 — implemented by `composer-2.5` (D-10); reviewer re-ran: 12 tests pass, ruff clean, live smoke report written. Deviations: no `tests/spikes/__init__.py` (shadowed package); `UV_PYTHON=~/.local/bin/python3.12` helps avoid a managed-Python fetch |
| T-005 | **S1** latency bench: ASR×LLM×TTS combos, iGPU/Vulkan prefill test | NFR-004 | agent (implementer: Cursor model, D-10) | T-004 | **done** 2026-11-08 — LLM, ASR, TTS legs + Vulkan A/B measured `[M]` (reports `spikes/reports/S1-*.json`; sine-based ASR run was invalid and moved to `invalid-sine/`). Implemented by `composer-2.5` (D-10); reviewer re-ran 37 tests + ruff. iGPU: Ollama drops Iris Xe unless `OLLAMA_IGPU_ENABLE=1` — untested, optional. Full end-to-end turn latency is measured in T-009/T-011 |
| T-006 | Owner records planted-error read-aloud set (≈40 sentences, local only); **S2** ASR fidelity incl. dual-pass divergence | FR-012, ADR-003 | owner+agent | T-004 | **CONDITIONAL PASS** 2026-11-11 — owner 40/40 clips QA-clean; `[M]` filtered surfacing 0.875–0.906 (≥70% ✓) on all three ASR-A engines; false-candidate rate 0.538–0.667 (≤15% ✗). Report `S2-fidelity-owner-2026-11-11T11-50-47.948667+00-00.json`. Parakeet leading ASR-A; P1 needs tighter candidate/confidence gating |
| T-007a | Gold GEC set v0 (150 sentences, JSONL + schema validator, **no Ollama/CPU load**) | FR-030, NFR-007 | agent (implementer: `composer-2.5-fast`, D-10) | T-004 | **done** 2026-11-08 — 150 rows (100 incorrect/30 correct/20 acceptable, 100 edits, 14 categories); 6 tests + ruff green. Reviewer spot-checked 24 rows, fixed 2 bad labels (gec_035, gec_100). Labels are agent-written v0: owner review of ~30 rows still advised before S3 numbers count |
| T-009b | Corrected full-loop latency + soak re-run (unload other models, stable prefix, swap counters, distinct utterances) | D-04, NFR-004/005, ADR-013 | agent (`composer-2.5-fast`) | T-009 | **done** 2026-11-08 — validity fixed (one model resident, 7 clips, prompt_eval_count, vmstat/PSI) but review found the turn is still sequential and resets too frequent ⇒ T-009c |
| T-009c | Pipelined first-sentence TTS + pre-warm of next prefix; re-measure p50 (D-04 verdict) | D-04, ADR-013 | agent (`composer-2.5-fast`) | T-009b | **done** 2026-11-08 — `[M]` 4b p50 4.34 s pipelined / 7.36 s sequential, 1.7b 3.07 s; 15-min soak p50 4.74 / p95 9.54, peak RSS 5.5 GB, swap-out 0; 54 tests + ruff. Caveat: 1–2 word first sentences flatter it |
| T-007b | **S3** detector+classifier eval runner on the gold set (LLM-only baseline) | FR-030, NFR-007, ADR-004 | agent (`composer-2.5-fast`) | T-007a ✓, T-009c ✓ | **partly done** 2026-11-08/09 — `[M]` 4b sentence-level P 0.94 / R 0.90, confirmed-tier P 0.937 (≥85% ✓), FPR 0/30 on correct but **6/20 on acceptable** (British/informal usage flagged). **Edit-level and category results INVALID**: model returned the whole sentence as the 'edit' (strict edit P/R 0.10/0.12, category acc 0/12; lenient 0.99 is trivial). 1.7b returned `[]` for all 150 (unusable with this prompt). 65 tests + ruff. ⇒ T-007c |
| T-007c | S3 redo: corrector-style detector (LLM rewrites; **code** diffs into minimal edits), per-edit classifier with `no_error` | FR-030, NFR-007, ADR-004 | agent (`composer-2.5-fast`) | T-007b | **done, classifier failed** 2026-11-09 — 4b confirmed edit P 1.00 / R 0.17, FPR 0/50 on guards. Review of checkpoint: **corrector alone** flags 85/100 incorrect (≥2/3 samples) and only 2/50 guard rows ⇒ good; **classifier** marked 73/91 edits `no_error` (hallucinated reasons) and only emitted M:VERB/M:PREP ⇒ kills recall and category accuracy. 1.7b classifier: 56/56 `no_error`. 72 tests + ruff |
| T-007d | Replace classifier: op (M/R/U) by code from diff, LLM picks TYPE only, no veto, reuse cached corrector | FR-030, NFR-007, ADR-004 | agent (`composer-2.5-fast`) | T-007c | **done, bar FAIL but cause found** 2026-11-09 — `[M]` 4b confirmed sentence P .96 / R .51, edit strict P .80 / R .41, **category acc .78 ✓**, FPR 0/30 correct, 2/20 acceptable; corrector-only ceiling R .85; 1.7b cat .46, ceiling .56 (weaker). Review: **dialect guard bug** (`edit.original in phrase` demotes any edit whose text is a substring of an allow-list phrase: "in", "to", "the"…; 34 demotions) and **51/150 gold-vs-diff span mismatches** make strict edit metrics noisy ⇒ T-007e |
| T-007e | Fix dialect-guard bug + corrected-sentence-exact metric; recompute from cache | FR-030, NFR-007 | agent (`composer-2.5-fast`) | T-007d | **done** 2026-11-09 — guard fixed (0 demotions). `[M]` 4b confirmed: sentence P .98 / R .85, edit strict P .835 / R .71, cat .85, FPR 0/30 & 2/20, sentence-exact .54; 1.7b: sent 1.0/.56, edit .82/.46, cat .63. Bar (edit P ≥85, R ≥60) missed by 1.5 pts on 4b. Review: the 53 'genuine gold problems' are mostly **encoding**: gold writes M:/U: edits as multi-word context spans ("bought new"→"bought a new") while the diff yields the single inserted word; classification in the report is wrong ⇒ metric understated ⇒ T-007f |
| T-007f | Normalise zero-width/insert-delete matching; re-classify encoding vs genuine; recompute offline | FR-030, NFR-007 | agent (`composer-2.5-fast`) | T-007e | **done** 2026-11-09 — strict unchanged (.835/.71; strict already used canonical diffs, my 'understated' guess was wrong for strict), lenient fixed (~1%→70% recall), 54/54 mismatches = encoding, 0 genuine gold errors. 91 tests + ruff, 0 LLM calls |
| T-007 | **S3 verdict (series a–f closed)** | FR-030, NFR-007 | agent | T-007a–f | **CONDITIONAL PASS** 2026-11-09 — design validated; model = qwen3:4b-instruct (see DECISIONS). Gold v0.1 (8 label fixes, offline recompute, 0 LLM calls): confirmed edit P .871 / R .747 ⇒ bar met on agent-reviewed gold. Pending: owner spot-check `docs/research/gold-gec-owner-review.md` |
| T-007g | Owner spot-check **30** gold GEC rows (`docs/research/gold-gec-owner-review.md`); if fixes, recompute S3 from checkpoint; bump gold `source` to `owner_reviewed_v1` | FR-030, NFR-007 | owner | T-007 | **done** 2026-11-11 — owner-approved, AI-assisted (external chatbot); fixes gec_032/033/064/065 (+ prior 054/063/075); `owner_reviewed_v1`; recompute conf. edit P .880 / R .760 (`S3-gec-2026-11-11T12-01-54.411533+00-00.json`, 0 LLM) |
| T-008 | **S4** conversation-quality blind test (3 LLMs × 10 dialogues) | FR-020 | owner+agent | T-005 | **done** 2026-11-11 — ratings via AI-assisted external chatbot (owner-approved); `S4-blind-scored-2026-11-11T12-01-54.794965+00-00.json`; **qwen3:4b-instruct** clear winner (8/10 first, mean rank 1.2); weaker than live owner blind test |
| T-009 | **S6** TTS bench and **S7** 30-min live-stack memory soak + **full-loop p50 turn latency** (D-04 gate) | NFR-004, NFR-005, D-04 | agent (implementer: `composer-2.5-fast`, D-10) | T-005 | **done** 2026-11-08 — see T-009c (final); gate D-04 not triggered |
| T-010 | **S5** pronunciation spike (wav2vec2 phone recogniser on owner minimal pairs) — informs P3 | FR-033, D-03 | owner+agent | T-004, D-02 | **FAIL** 2026-11-11 — owner 60/60 takes QA-clean; `[M]` planted recall 0.60, careful false alarm 0.63, precision 0.49 (vs ≥0.70). Report `S5-pron-owner-2026-11-11T11-51-37.675617+00-00.json`. **Defer phoneme-flag P3**; fluency metrics still OK for MVP |
| T-011 | Write `docs/research/p0-spike-report.md`; update docs 03/08/05, `config/models.yaml`; go/no-go (owner spikes may stay PENDING) | all P0 | agent | T-005…T-010 | **done** 2026-11-11 — report + models.yaml; **P0 exit approved D-13** |
| T-012 | Break P1 into task briefs (`coach-plan-tasks`); LLD source = doc 10/09 (no new ADR unless gap) | D-13, doc 10 | agent | T-011 | **done** 2026-11-11 — P1 tasks T-013…T-034 in table below |

### Brief — T-004 Spike harness
```
T-004 Spike harness
What:        Reusable measurement library + a first runnable LLM latency probe in spikes/ so S1 can start on the installed Ollama models.
Requirements: NFR-004, NFR-005            Decisions/ADRs: D-07, D-10, ADR-005, ADR-011
Docs to read: doc 03 §7 (spikes S1/S7), doc 04 NFR-004/005, doc 12 (latency harness), backend-python.mdc
Workflow:    coach-implement; implementer MUST be a Cursor model (composer-2.5) per D-10; then coach-verify, coach-docs-handoff (non-Cursor session reviews only)
Files/components touched: pyproject.toml, uv.lock, spikes/{__init__,timing,memory,report,ollama_client,fixtures}.py, spikes/run_llm_latency.py, tests/spikes/test_*.py, .gitignore (spikes/reports/ allowed, spikes/out/ ignored)
Out of scope: ASR/TTS engines (T-005), any backend/ app code, real recordings (owner data stays out of repo), network beyond 127.0.0.1:11434
Verify:      `uv run pytest tests/spikes -q` green (no real models in unit tests); `uv run ruff check spikes tests`; `uv run python -m spikes.run_llm_latency --model qwen3:1.7b --runs 3` writes a valid JSON report (TTFT, tokens/s, total, peak RSS of ollama process) to spikes/reports/
Depends on:  T-002 (qwen3:1.7b, qwen3:4b-instruct installed)        Risks: RSS of the Ollama runner must be sampled by process-tree lookup; ollama must be running
```

### Brief — T-005 (remainder) S1 ASR + TTS legs
```
T-005b S1 ASR/TTS latency legs
What:        Extend spikes/ with ASR and TTS timing probes, then (after code+tests are green) download the engines and measure RTF/RSS on the reference CPU. Output: JSON reports in spikes/reports/ + a short S1 summary for T-011.
Requirements: NFR-004, NFR-005            Decisions/ADRs: D-04, D-07, D-10, ADR-003, ADR-005, ADR-013
Docs to read: doc 03 §3-4,§7; doc 08 (ASR/TTS interfaces); spikes/*.py (reuse timing/memory/report/fixtures); backend-python.mdc
Workflow:    coach-implement; implementer = composer-2.5 (D-10); then coach-verify + coach-docs-handoff by reviewing session
Files:       pyproject.toml (optional dependency group `speech`), uv.lock, spikes/{asr_engines,tts_engines,run_asr_latency,run_tts_latency}.py, tests/spikes/test_asr_tts_*.py, scripts/fetch_speech_models (the ONLY place that downloads; resumable; idempotent; prints sizes), spikes/reports/
Steps (in order, stop and report on failure):
  1. Code + unit tests FIRST using fake engines (no network, no models). `uv run pytest tests/spikes -q` and `uv run ruff check spikes tests` green.
  2. Engine adapters behind a tiny interface (name, load(), transcribe(wav)->text / synth(text)->wav, close()). ASR: faster-whisper base.en int8 (required); Moonshine base via sherpa-onnx or onnx (optional); Parakeet TDT 0.6B v2 (optional, ~660 MB, do LAST). TTS: Kokoro-82M ONNX (required, US+UK voice); Piper (optional, run as separate subprocess, GPL).
  3. Download SMALLEST FIRST: faster-whisper base.en -> Kokoro ONNX -> Piper voice -> Moonshine -> Parakeet. Connection is SLOW: run each download in the background with a log file, poll it, NEVER kill/restart a download that is still making progress (use resumable downloads/HF cache). One engine at a time. Skip Parakeet if >30 min stalled and report it.
  4. Measure with the existing synthetic/fixture audio only (NO owner recordings): ASR on 3 / 8 / 15 s clips x 5 runs, record load time, RTF, per-call latency, peak RSS; TTS on 1-, 2-, 3-sentence texts x 5 runs, record time-to-first-audio, RTF, RSS. Use --cold style isolation (one engine resident at a time) as in run_llm_latency.
  5. iGPU/Vulkan prefill test: ONLY check whether Ollama exposes Vulkan/iGPU (OLLAMA_VULKAN=1 on a separate temporary server on another port; do not touch the owner's running server). If unsupported/unstable, record "no gain / unsupported" and move on. Time-box 20 min.
  6. Write spikes/reports/S1-asr-*.json, S1-tts-*.json; do not edit docs — print a ≤10-line summary in your final message.
Out of scope: backend/ app code, owner recordings, network access other than the fetch script and 127.0.0.1, editing docs/DECISIONS/TASKS (reviewer does that), model-quality judgements (S4/S6 preference)
Verify:      tests green, ruff clean, fetch script idempotent (2nd run downloads nothing), reports valid JSON with RTF + RSS fields, no leftover background processes (`pgrep -af 'uv|ollama serve --port'`), no files >5 MB committed under spikes/ (models live in ~/.cache or spikes/out/ which is gitignored)
Depends on:  T-004          Risks: slow download; sherpa-onnx/Kokoro wheels on py3.12; Piper GPL (subprocess only); RAM (do not load ASR+TTS+LLM together here)
```

### Brief — T-009 S6/S7 full-loop latency + soak
```
T-009 Full voice-loop bench and 30-min memory soak
What:        One probe that runs the REAL live stack end to end (WAV in -> ASR-A -> Ollama LLM -> TTS -> first audio) and reports per-stage and total turn latency p50/p95, then repeats turns for 30 min while sampling peak RSS per process + system swap. This answers the D-04 gate (p50 <= 8 s, target <= 6 s) and S7 (peak <= 6.5 GB, no swap thrash).
Requirements: NFR-004, NFR-005            Decisions/ADRs: D-04, D-07, D-10, ADR-005, ADR-013
Docs to read: doc 03 §7 (S6/S7); doc 08 §2-3 (live path), ADR-013 in DECISIONS.md; existing spikes/{timing,memory,report,ollama_client,asr_engines,tts_engines,speech_fixtures,fixtures}.py (REUSE, do not duplicate)
Workflow:    coach-implement; implementer = composer-2.5-fast (D-10); reviewer re-runs tests + inspects reports
Files:       spikes/run_loop_soak.py (+ small helpers in spikes/loop.py if needed), tests/spikes/test_run_loop_soak.py, spikes/reports/S7-*.json, S6-*.json. Do NOT edit docs/DECISIONS/TASKS.
Steps (stop and report on failure):
  1. Code + unit tests FIRST with fake ASR/LLM/TTS engines (no models, no network). `uv run --group speech pytest tests/spikes -q` and `uv run ruff check spikes tests` green.
  2. Live stack under test: ASR = faster-whisper base.en; LLM = qwen3:4b-instruct (primary) and qwen3:1.7b (secondary) via the already running Ollama (127.0.0.1:11434; do NOT start/stop/restart it); TTS = Kokoro. Prompt per ADR-013: system prompt + memory <= ~300 tokens, stable prefix, pre-warm the prefix once, rolling history of the last <= 4 turns, `think:false`, num_predict capped (<= 80 tokens, 1-2 spoken sentences). Models loaded sequentially is NOT required here: the live profile keeps ASR+LLM+TTS resident (that is exactly what S7 measures).
  3. Turn latency definition: user-speech-end (WAV end) -> first TTS audio chunk ready. Record per stage: asr_s, llm_ttft_s, llm_first_sentence_s (time until first sentence boundary; start TTS on first sentence = streaming pipeline), tts_ttfa_s, total_first_audio_s; plus total_full_reply_s. Use Kokoro-synthesised input clips of 3/8/15 s from spikes/speech_fixtures (NO owner data). 10 turns per LLM for the latency report -> report p50/p95 (nearest-rank, spikes.timing).
  4. Soak: 30 min wall clock with the 4b model, one turn every ~20 s (simulated user), sample RSS of: this process, ollama runner (process-tree lookup, as in run_llm_latency), plus system MemAvailable and swap used every 5 s. Report peak/mean per process, peak total, swap delta, turns completed, any turn > 2x p50. Add `--minutes` flag (default 30) so a 2-min smoke run works. Run the 2-min smoke run first; only then the full 30 min (in the BACKGROUND with a log file; poll it; do not block the shell).
  5. S6 part: from existing S1 TTS reports + a short Kokoro US-voice vs UK-voice vs Piper table (RTF, TTFA, RSS) written to S6-tts-*.json (owner preference judgement is T-008 time; just emit 3 US + 3 UK sample WAVs per engine into spikes/out/s6-samples/ for the owner to listen to).
  6. Leave no stray processes (`pgrep -af 'run_loop_soak|piper|kokoro'`), do not touch ollama serve. Final message: <= 12-line summary with the numbers.
Out of scope: backend/ code, owner recordings, VAD, mic capture, model-quality judgement, running T-007b at the same time (CPU contention invalidates both)
Verify:      tests green, ruff clean, reports valid JSON with p50/p95 + RSS + swap fields; 2-min smoke before 30-min run
Depends on:  T-005          Risks: CPU contention (close nothing yourself; note `uptime` load at start); owner IDE uses ~5 GB so MemAvailable is low: report it, do not fix it
```

### Brief — T-009b Corrected full-loop run (follow-up to T-009, review findings)
```
T-009b Fix measurement validity of the T-009 loop probe, then re-measure
Why:         T-009 reviewer found three validity bugs: (1) qwen3:1.7b stayed resident during the 4b soak (inflated runner RSS + swap); (2) loop.py MAX_HISTORY_TURNS=4 slides the window, so the prompt prefix changes every turn from turn 5 on => full re-prefill (4b TTFT jumps 0.8-3 s -> ~7 s) which violates ADR-013 stable-prefix; (3) the soak repeats identical clips/prompts so Ollama's prompt cache flatters TTFT (p50 0.16 s), and its "turns > 2x p50" check used a bad baseline.
Files:       spikes/loop.py, spikes/run_loop_soak.py, tests/spikes/test_run_loop_soak.py, new reports only. No docs edits.
Do:
  1. Before each leg (and between 4b and 1.7b legs) unload every other model (keep_alive=0 on /api/generate, poll /api/ps until empty; reuse the unload helper from ollama_client / run_llm_latency --cold). Record `ollama ps` model list at start of each leg in the report.
  2. History: append-only until a budget (e.g. history tokens <= ~400), then SUMMARISE-BY-TRUNCATION in blocks (drop the oldest N turns at once, rebuild prefix, and mark that turn `prefix_reset=true`) so the prefix is stable between resets. Record per turn prompt_eval_count, prompt_eval_duration, and whether prefix_reset. Report p50/p95 both over all turns and over non-reset turns.
  3. Soak/latency inputs must NOT repeat an identical (clip, history) pair back to back: use >= 6 distinct synthesized utterances (Kokoro, spikes.speech_fixtures, 3-15 s) with varied content; the simulated user turn text must be a plausible conversation (not "Hi Sam" loops: give the system prompt a coach persona and use an utterance list of ~20 learner sentences).
  4. Sample `/proc/vmstat` pswpin/pswpout deltas (swap thrash) and `/proc/pressure/memory` (some/full avg10 max) during the soak, plus MemAvailable and swap used at start/end. Report `swap_in_pages` and `swap_out_pages`, not just swap-used delta.
  5. Soak criteria: compute baseline from the first 10 *non-reset* turns of the same run; flag turns > 2x that baseline; also report p50/p95 total_first_audio_s for the whole soak.
  6. Runs: 10-turn latency leg for 4b and 1.7b (>= 20 turns each if time allows, they are ~6-10 s each), 2-min smoke, then the 30-min 4b soak in the BACKGROUND with a log (poll with short sleeps; never block). Do not stop/restart ollama serve. Note `uptime` load average and `free -m` at start of every leg.
Verify:      tests green (`uv run --group speech pytest tests/spikes -q`), ruff clean, reports contain prompt_eval_count per turn, pswpin/pswpout, ps lists. Final message <= 12 lines with numbers.
Depends on:  T-009          Risks: owner IDE holds ~5 GB; do not close anything, just report start MemAvailable
```

### Brief — T-009c Pipelined turn + pre-warm (D-04 verdict run)
```
T-009c Make the probe match the designed live path, then re-measure
Why:         Review of T-009b: spikes/loop.py run_voice_turn waits for the FULL LLM reply (complete_turn) and only then calls tts.synth(first_sentence), so total_first_audio_s = asr + LLM_full + tts (sequential upper bound). The design (doc 08 §2, ADR-013) streams: TTS starts at the first sentence boundary while the LLM keeps generating. Also HISTORY_TOKEN_BUDGET=400 caused 42 prefix resets in 90 turns; each reset costs a cold ~400-token prefill (~7 s on 4b).
Files:       spikes/loop.py, spikes/run_loop_soak.py, tests/spikes/test_run_loop_soak.py; new reports only; no docs edits.
Do:
  1. `--mode sequential|pipelined` (default pipelined). Pipelined: consume the Ollama stream; at the first sentence boundary start TTS (Kokoro, in a worker thread) while the LLM stream continues to be consumed to the end. total_first_audio_s = time from turn start to first-sentence audio READY (max(first sentence ready, ASR done) + tts_ttfa); also record total_full_reply_s and total_audio_ready_s (if the reply has >1 sentence, synthesise remaining sentences after the first, not required to be gapless). Because LLM and TTS now compete for 4 cores, report CPU contention honestly: tts_ttfa_s measured WHILE the LLM is generating. Keep sequential mode for comparison and report both.
  2. History: HISTORY_TOKEN_BUDGET -> 900 and, on overflow, drop the oldest turns in blocks so a reset happens at most every ~6 turns. Add `--prewarm`: right after a reply finishes (while the simulated user is 'thinking' - the idle part of the 20 s soak interval), send a num_predict=1 request with the NEXT turn's prefix when the next turn would be a reset; record prewarm_s separately and exclude it from turn latency (it is off the critical path, but report its count and total CPU seconds).
  3. Runs (one model resident at a time; unload the other via keep_alive=0, poll /api/ps): 4b and 1.7b, 12 turns each, modes sequential vs pipelined, with and without --prewarm for pipelined only; report p50/p95 of total_first_audio_s for (all turns, non-reset turns), TTS ttfa under contention, prefix resets. Then a 15-minute pipelined+prewarm 4b soak in the BACKGROUND (log file, short polls), 1 turn / ~20 s, capture vmstat swap in/out, PSI, peak RSS self/runner/total, MemAvailable+swap start/end. Do a 2-min smoke first.
  4. Tests first with fakes (no models); `uv run --group speech pytest tests/spikes -q` and `uv run ruff check spikes tests` green. Do not stop/restart ollama serve (API unload only). Only 127.0.0.1:11434. Do not touch evals/. Leave existing reports untouched.
Verify:      new reports contain mode, prewarm flag, per-turn prompt_eval_count, prefix_reset, tts_ttfa under contention; final message <= 12 lines with numbers
Depends on:  T-009b          Risks: IDE/browsers hold ~5 GB so MemAvailable is low: report it at start, do not fix it
```

### Brief — T-007b S3 detector+classifier eval (LLM-only baseline)
```
T-007b S3 eval runner on evals/gold_gec.jsonl
What:        Measure how well a local LLM alone detects and classifies grammar errors on the gold set, with a precision-first "confirmed" tier. Output: spikes/reports/S3-gec-*.json + a <=15-line summary. Pass criterion (doc 03 §7): precision >= 85% on the confirmed tier (NFR-007), with recall reported honestly.
Requirements: FR-030, NFR-007            Decisions/ADRs: ADR-004, ADR-013, D-10
Docs to read: doc 08 §4/§4.1 (edit + classification contract), doc 05 §3.1; evals/README.md, spikes/gold_gec.py, spikes/ollama_client.py, spikes/wer.py
Workflow:    coach-implement; implementer = composer-2.5-fast (D-10); reviewer re-runs tests and spot-checks FPs/FNs
Files:       spikes/run_gec_eval.py, spikes/gec_metrics.py (pure functions), tests/spikes/test_gec_metrics.py + test_run_gec_eval.py (fake LLM), spikes/reports/S3-gec-*.json. No docs/evals edits.
Do:
  1. Metrics first (pure, unit-tested, no models): sentence-level (flagged vs label!=correct/acceptable -> precision, recall, F1, false-positive rate on `correct` and on `acceptable` separately); edit-level (match gold edit if char spans overlap AND replacement text equal after normalisation; also a lenient overlap-only match) -> precision/recall; category accuracy on matched edits (macro + per category); invalid-output rate (JSON/schema/offset errors).
  2. Detector prompt per doc 08 §4.1: Ollama `format` JSON schema, `think:false`, temperature 0 for pass 1; output edits [{original, replacement, category (enum from evals/gec_taxonomy.json), confidence 0-1}] and instruction to return [] when unsure or when usage is acceptable (British/American, contractions, spoken fragments). Locate spans in code (find `original` in sentence; reject if not found/ambiguous; code, not LLM, computes offsets). Stable system prefix (ADR-013), short sentences only per request.
  3. Confirmed tier (code, deterministic): an edit is `confirmed` if it appears (same original span and same category) in >= 2 of 3 samples (temp 0 plus two at temp 0.5), after validation; otherwise `suspected`. Report metrics for suspected+confirmed and for confirmed only. Also report with a confidence threshold sweep (0.5/0.7/0.9) for the pass-1 sample.
  4. Models: qwen3:4b-instruct (primary, 3 samples) and qwen3:1.7b (1 sample at temp 0, for comparison). One model resident at a time (unload other via keep_alive=0, poll /api/ps before each leg). Do not stop/restart ollama serve. A 10-sentence smoke first, then the full 150 in the BACKGROUND with a log file and checkpointing per sentence (resumable); poll with short sleeps, never one long blocking command.
  5. Include error analysis in the report: list of the false positives on `correct`/`acceptable` rows (id, text, flagged edit) and the 10 most common missed gold edits by category.
Out of scope: GEC ONNX models (follow-up if LLM-only misses the bar), editing gold labels (report suspected label errors by id instead), pronunciation, UI, backend/
Verify:      tests green (`uv run --group speech pytest tests/spikes -q`), ruff clean, report valid JSON with the metrics above; no stray processes after
Depends on:  T-007a (done), T-009c (done, CPU idle)          Risks: gold labels are agent-written v0 (~8% bad in spot check) so precision is a lower bound; 3 samples x 150 on 4b is ~40 min
```

### Brief — T-007c S3 redo with diff-derived edits
```
T-007c S3 detector redo (doc 08 §4 stages 4-5 done properly)
Why:         T-007b review: the JSON-edit prompt made qwen3:4b return the whole sentence as original/replacement, so span/category metrics are meaningless; 1.7b returned [] always; the 4b flags 6/20 acceptable (British/informal) sentences ("in hospital", "different to", "on the underground", "Kinda busy"). Sentence-level P/R (0.94/0.90) is valid and is the baseline to beat or match.
Files:       spikes/run_gec_eval.py, spikes/gec_metrics.py, new spikes/gec_diff.py (pure), tests (fake LLM), new reports only. Do not edit evals/gold_gec.jsonl, docs/, TASKS/HANDOFF/STATUS/DECISIONS.
Do:
  1. gec_diff.py (pure, unit-tested): token-level difflib alignment of (text, corrected) -> minimal edits [{start,end,original,replacement,op:M|R|U}] with char offsets, adjacent changed tokens merged, punctuation/case-only changes flagged `style`. Apply it to GOLD (text, corrected) as well to get canonical gold edits; map each canonical gold edit to the category of the overlapping hand-labelled gold edit (so differing span encodings no longer matter). Strict match = same canonical (original,replacement) after normalisation.
  2. Stage A corrector (LLM, think:false, temp 0 + 2 samples at temp 0.5): prompt returns {"corrected": "<sentence>"} with minimal changes only; explicit rules: keep British and American variants as-is, keep contractions/informal spoken forms ("kinda", "gonna", "No worries"), do not rephrase for style, return the sentence unchanged if it is acceptable. Stable system prefix (ADR-013).
  3. Stage B classifier (LLM, per edit, JSON schema enum = taxonomy ids + "no_error"): input sentence + code-derived edit; "no_error" for dialect/style/ASR-artefact; max 25 words explanation optional. Edits classified no_error are dropped (and counted).
  4. Confirmed tier: edit present in >= 2/3 corrector samples AND classifier != no_error AND edit not `style`. Report sentence-level, edit-level strict + lenient (lenient = char overlap AND same category family), category accuracy on strict matches (overall + per category), FPR on `correct` and on `acceptable` separately, invalid-output rate, for ALL and CONFIRMED tiers. Compare with T-007b sentence-level numbers.
  5. Models: qwen3:4b-instruct (3 corrector samples + classifier) full 150; qwen3:1.7b same pipeline, 1 sample (rewrite style should work where JSON edits did not). One model resident at a time (unload via keep_alive=0, poll /api/ps). Never stop/restart ollama serve; 127.0.0.1:11434 only. Fakes-first tests green, 10-sentence smoke, then full run in the BACKGROUND with a log and per-sentence checkpoints (resumable); short polls only.
  6. Error analysis in report: all confirmed-tier FPs (id,text,edit,category), 10 most common missed gold edits by category, and any rows where gold looks wrong (report by id; do NOT edit gold).
Pass bar:    confirmed-tier EDIT precision >= 85% (NFR-007), report recall honestly; acceptable FPR should drop below 15% or explain why not
Verify:      `uv run --group speech pytest tests/spikes -q` green, ruff clean, valid JSON report, no stray processes; final message <= 15 lines with numbers
Depends on:  T-007b          Risks: difflib on short sentences may split one human edit into two (merge rule); gold v0 still agent-labelled
```

### Brief — T-007d Classifier replacement (reuse cached corrector samples)
```
T-007d S3 classifier fix
Why:         T-007c diagnosis (from spikes/out/gec_eval_checkpoint-qwen3_4b-instruct.json): the corrector+diff stage works (85/100 gold-incorrect sentences flagged by >=2/3 samples; 2/50 guard rows flagged) but the per-edit classifier (a) returned `no_error` for 73/91 edits with false reasoning (e.g. "meet is correct in past tense") and (b) only ever emitted M:VERB / M:PREP, i.e. it does not understand ERRANT op prefixes. Its veto destroyed recall (0.17) and category accuracy (~0.06).
Files:       spikes/run_gec_eval.py, spikes/gec_metrics.py, spikes/gec_diff.py (add op/type helpers), tests (fake LLM), new reports only. Do not edit gold, docs/, TASKS/HANDOFF/STATUS/DECISIONS.
Do:
  1. Code derives the OP (M missing / R replacement / U unnecessary) from the diff; the LLM is asked ONLY for the TYPE from a short list: VERB:TENSE, VERB:SVA, VERB:FORM, VERB (missing/extra verb), DET, PREP, NOUN:NUM, WO, ADJ/ADV, OTHER (derive from evals/gec_taxonomy.json by stripping op prefixes; keep mapping in code; final category id = op + ":" + type, falling back to R:OTHER if the combination is not in the taxonomy). Prompt: show FULL original sentence, FULL corrected sentence, and the edit, plus 8-10 few-shot examples (written fresh, NOT from evals/gold_gec.jsonl). Constrained JSON schema enum.
  2. Remove the `no_error` veto from the default path. Optional dialect guard: a small deterministic allow-list (e.g. "different to", "in hospital", "on the underground", spoken informal forms) may demote an edit to `suspected`; keep it tiny and report how often it fires. Optional second variant `--veto` that lets the classifier answer a yes/no 'is the ORIGINAL acceptable English?' and report it separately (do not make it default).
  3. REUSE cached corrector samples from the existing checkpoints in spikes/out/ (do not re-run the corrector for 4b; for 1.7b reuse its checkpoint too). Only classifier calls are new (~90-130 calls, short). Verify the checkpoint format is reused read-only (copy to a new checkpoint file for the new run).
  4. Report for 4b and 1.7b: confirmed and all-tier sentence P/R, edit strict + lenient P/R, category accuracy (overall + per category), FPR on correct and acceptable, number of edits dropped, invalid-output rate. Compare with T-007b and T-007c numbers in one table. Also report CORRECTOR-ONLY sentence P/R (no classifier) as the ceiling.
  5. Fakes-first tests green (`uv run --group speech pytest tests/spikes -q`), ruff clean; 10-sentence smoke; full run in the BACKGROUND with log + checkpoint; short polls; one model resident; keep_alive=0 unload at end; never touch ollama serve. Final message <= 15 lines.
Pass bar:    confirmed-tier edit precision >= 85% with edit recall >= 60%; category accuracy on strict matches >= 60% (if lower, list the confusion pairs); report honestly otherwise
Depends on:  T-007c          Risks: diff-vs-gold span encodings (gec_008/015/023/024/025 suspected): list mismatches by id, do not edit gold
```

### Brief — T-007a Gold GEC set v0
```
T-007a Gold GEC set v0
What:        150 hand-labelled learner-style sentences with gold edits, in a validated JSONL, so T-007b can measure detector precision/recall and classifier accuracy. DATA + validator only: no model calls, no Ollama, no heavy CPU (T-009 is measuring latency at the same time).
Requirements: FR-030, NFR-007            Decisions/ADRs: ADR-004, ADR-007, D-10
Docs to read: doc 05 §3.1 and §4 (precision-first, ERRANT-style taxonomy), doc 08 §4/§4.1 (edit + classification contract), doc 12 §2 (gold sets)
Workflow:    coach-implement + coach-learning-design (labels); implementer = composer-2.5-fast (D-10); reviewer spot-checks 30 rows
Files:       evals/gold_gec.jsonl, evals/gec_taxonomy.json, evals/README.md (<= 30 lines: schema, provenance, how to add owner rows), spikes/gold_gec.py (loader + validator), tests/spikes/test_gold_gec.py. No docs/DECISIONS/TASKS edits.
Content rules:
  - 150 rows: ~100 with 1-2 errors, ~30 fully correct (guards false positives; most important for precision), ~20 "tricky/acceptable" (British vs American usage, informal contractions, fragments in speech, "gonna", valid but unusual) that a good detector must NOT flag.
  - Spoken-style, 6-25 words, A2-B2 learner mistakes typical of South-Asian and general L1 learners (articles, prepositions, tense, subject-verb agreement, plural/uncountable, word order, missing/extra word, wrong word form, "do/does" questions, conditionals). Write them yourself (original text; do NOT copy copyrighted corpora; no network).
  - Row schema: {id, text, source:"agent_synthetic_v0", label:"incorrect|correct|acceptable", edits:[{start,end,original,replacement,category}], corrected, notes?}. start/end are char offsets into text. `corrected` must equal text with edits applied.
  - Categories: define ~14 ERRANT-style ids in evals/gec_taxonomy.json (e.g. R:VERB:TENSE, R:VERB:SVA, M:DET, U:DET, R:DET, R:PREP, M:PREP, U:PREP, R:NOUN:NUM, R:WO, M:VERB, R:VERB:FORM, R:ADJ/ADV, R:OTHER) with a one-line description + example each. Every edit category must be in the taxonomy; roughly balanced (no category < 5 edits among the top 10).
  - Validator checks: unique ids, offsets valid and original == text[start:end], applying edits yields `corrected`, label consistency (correct/acceptable => no edits), category in taxonomy, counts per label and per category printed by `uv run python -m spikes.gold_gec --stats`.
Verify:      `uv run pytest tests/spikes/test_gold_gec.py -q` green; `uv run ruff check spikes tests`; `uv run python -m spikes.gold_gec --stats` prints counts matching the content rules; whole run under 1 min
Depends on:  T-004          Risks: synthetic text under-represents real learner speech; labelled "v0 synthetic" so owner/own-recording rows can replace it. Labels are agent-written => reviewer spot-check required before S3 results count
```

## Phase 1 — Talk & Review
**Order:** T-013→019 core · T-020→022 live path · T-023→025 analysis (D-13/S2 gating in T-023) · T-026→030 UI · T-031→034 ship/verify. **D-10:** every code task → implementer `composer-2.5` or `composer-2.5-fast`. **File ownership:** `backend/app/main.py`+`core/*` (T-013) then `storage/*` (T-014); `providers/*` (T-015) before `models_mgr/*` (T-016); `api/*` (T-018,T-021); `voice/*`+`conversation/*` (T-020–022); `analysis/*` (T-023–025); `frontend/*` (T-026–030 sequential). Parallel only read-only subagents.

| ID | Task | Req/Decision | Owner | Depends | Status |
|---|---|---|---|---|---|
| T-013 | Backend app skeleton: `backend/app/main.py`, `core/{config,logging,errors,clock}`, lifespan stub, `127.0.0.1` bind, offline egress guard hook | NFR-001, D-01, ADR-001, ADR-015 | agent (D-10) | T-012 | **done** 2026-11-11 — `create_app`, `/api/health` (REST under `/api` per doc 10 §5), guard in `core/offline.py`; 13 backend unit tests |
| T-014 | Storage: Alembic migration **001** (doc 09 P1 tables), SQLAlchemy models, `audio_store.py`, data dir `~/.local/share/english_coach/` | FR-035, ADR-008 | agent (D-10) | T-013 | **done** 2026-11-11 — 11 doc 09 P1 tables + FTS5-gated `turn_fts`; DB `app.sqlite` (doc 09 §3); WAL/FK pragmas per connection; not yet wired into lifespan; 14 storage tests |
| T-015 | Provider Protocols + adapters porting spikes ASR-A/B, TTS, LLM, VAD (fakes-first tests; no pron provider) | NFR-010, ADR-003/011, D-13 | agent (D-10) | T-014 | done |
| T-016 | ModelManager: registry, `acquire`/`release`, live vs analysis RAM profiles per `config/models.yaml` (in-process models) | NFR-005, ADR-005 | agent (D-10) | T-015 | **done** 2026-11-11 — in-process registry/manager, shared LLM entry, LRU eviction, 16 unit tests |
| T-016b | ModelManager subprocess worker for ASR-B (wav2vec2/torch, analysis-only); crash/timeout handling | NFR-005, NFR-006, ADR-005 | agent (D-10) | T-016 | **done** 2026-11-11 — `models_mgr/workers/` spawn worker, dict pipe IPC, timeout/death/respawn; 6 tests + optional real smoke |
| T-017 | Job runner: SQLite queue, retry, resume, `analyze_session` payload checkpoints | doc 08 §4, FR-028, NFR-006 | agent (D-10) | T-014 | done |
| T-018 | REST P1: `GET /health`, profile CRUD, session start/end/list, review 404-until-ready, jobs, export/delete scaffolds | doc 10 §5, FR-080–082 | agent (D-10) | T-016, T-017 | **done** 2026-11-13 — `api/{schemas,security,rest}.py`; Host/Origin/`X-Coach-Token` middleware (health token-exempt); end → `analyze_session`; export/delete 501 (T-035); thread-safe runner wake; tests no longer touch the real data dir (+ conftest guard); 257 passed ×5 |
| T-019 | Learner service v1: `add_observations`, `dispute`, concept mirror load, profile facts; REST `/profile/facts` + `POST /observations/{id}/dispute` via the service; **no** mastery_state writes (P2) | FR-035, FR-045, AC-3, ADR-002 | agent (D-10) | T-014, T-018 | **done** 2026-11-13 — `learner/{service,schemas,concepts}.py`; 30-concept seed `content/concepts/index.yaml` synced at startup; facts CRUD (tombstone delete) + dispute routes; static single-writer test; `Conflict` moved to `core/errors`; 285 passed ×5 |
| T-020 | Voice loop: VAD/PTT policy, turn state machine, persist turn+audio before LLM | FR-010–012, doc 08 §2 | agent (D-10) | T-015, T-016 | **done** 2026-11-13 — `voice/` loop (VAD/PTT, WAV + turn row before ASR-A, injected emit/reply); VAD `reset()`; Silero in fetch script; **324** passed + 1 skipped `[M]` |
| T-021 | WebSocket `/ws/session/{id}` frames per doc 10 §6; origin/host check | FR-001, doc 11 | agent (D-10) | T-018, T-020 | **done** 2026-11-13 — `api/ws.py` (pre-accept Host/Origin + subprotocol token, one live socket, start-error close codes, end → analysis frames); composer-2.5; **340** passed + 1 skipped `[M]` |
| T-022 | Conversation engine: Brief builder, ADR-013 history/pre-warm, pipelined sentence→TTS | FR-020, ADR-013 | agent (D-10) | T-021 | **done** 2026-11-13 — `conversation/` (brief, plan stub, block-truncated history, engine) + `voice/chunker.py`; greeting + pre-warm at start; coach/audio/metrics frames; first-token retry; TTS → text-only degrade; composer-2.5; **368** passed + 1 skipped `[M]` |
| T-023 | Analysis stages 1–3: segment, ASR-B, divergence + **false-candidate gate** (port `classify_divergence_candidate` + ASR conf gate doc 08 §3 item 6; **no stage-9 pron**) | FR-012, **D-13**, S2 | agent (D-10) | T-017, T-015, T-016b | **done** 2026-11-13 — stages 1–3 in `analysis/`; conf floor 0.40 `[E]`; opus skipped; stage 9 absent; **299** passed + 1 skipped `[M]` |
| T-024 | Analysis stages 4–6: GEC corrector→`gec_diff`→type classifier + confirmed tier (reuse spikes) | FR-030, ADR-004 | agent (D-10) | T-023 | **done** 2026-11-13 — `analysis/{gec_diff,grammar}.py`; stage 6 checkpoint = findings {tier, category_id, concept_id, confirmed_by, demoted_by, span_conf, divergence_support, text_display offsets}; `gec` ok/partial/skipped; 6 catch-all concepts + `grammar_map.yaml`; prompts `gec.v1`. Composer-2.5; review fixed span-conf indexing, divergence mapping, partial-failure loss, M-edit offsets. 401 passed + 1 skipped. Not run on Ollama yet (T-033) |
| T-025 | Analysis stages 7–8,10–11: fluency metrics, vocab basic, persist obs, Review builder (facts-constrained LLM prose) | FR-023, 025, 026 | agent (D-10) | T-024, T-019 | **done** 2026-11-13 — `analysis/{fluency,vocab,persist,review}.py`; `LearnerService.insert_gec_findings` / `promote_or_demote`; Review `review.v1` + session `analyzed`; `GET /api/audio/{turn_id}`. Content `review/categories.yaml` + `prompts/review.yaml` by agent (owner review pending). Composer-2.5; review fixed filler-split runs, MTLD, summary number check, unguarded profile switch, edit fallback, +23 tests. 436 passed + 1 skipped. Not run on real models yet |
| T-026 | Frontend scaffold: Next.js App Router, `output:'export'`, FastAPI static serve (ADR-014), API client | D-11, ADR-014 | agent (D-10) | T-018 | **done** 2026-11-13 — `frontend/` (next 15.5.29, react 19.2.9, pnpm, Vitest) + `api/static_ui.py`; token injected into HTML (also the RSC inline payload — brief's "exactly once" check was wrong), client caches it; static routes Host-checked; composer-2.5; review bumped Next/React past the RSC advisories and added the token cache. 452 passed + 1 skipped, 14 Vitest, smoke [M]: page 200 no-store, profile 200 with token / 401 without, bad Host 403. Follow-ups: CSP; audit highs on transitive sharp/postcss (build-time, images unoptimized) |
| T-027 | UI Setup/Health + Onboarding (mic test, offline badge, profile seed D-02) | FR-002, 003, J1 | agent (D-10, in-session) | T-026 | **done** 2026-11-19 — setup `/` + onboarding `/onboarding/`; 22 Vitest; no composer subagent |
| T-028 | UI Conversation live: AudioWorklet→WS, captions, PTT/hands-free, latency debug toggle | FR-010, FR-020, AC-1 | agent (D-10, implementer `composer-2.5`) | T-027, T-022 | **done** 2026-11-19 — `/talk/` (`cf1489d`, `8417a00`, `a1f2445`); 42 Vitest `[M]`; real mic and AC-1 not measured |
| T-029 | UI Review + History + dispute flow | FR-023, 025, 028, AC-3 | agent (D-10, implementer `composer-2.5`) | T-028, T-025 | **done** 2026-11-19 — `/history/` + `/review/?session=` (`bb20295`); 57 Vitest `[M]`; Practice button disabled; real audio and AC-3 persistence not measured in the browser |
| T-030 | UI Settings/Data: facts, export/delete; voice, retention, correction shown as fixed | FR-045, FR-081, FR-082 | agent (D-10, implementer `composer-2.5`) | T-029, T-035 | **done** 2026-11-19 — `/settings/` (`efcf0af`); 71 Vitest `[M]`; voice, retention, and correction are read-only (no API); real download not measured in the browser |
| T-031 | `scripts/run` one-command start; wire `scripts/bootstrap`; README run path | NFR-011 | agent (D-10, implementer `composer-2.5`) | T-030 | **done** 2026-11-19 — `a3edd9b`; `bash -n` ok; `--nope` exit 2; `--check` exit 1 because Ollama was down (UI build present); full bootstrap not re-run |
| T-032 | Integration tests: offline socket guard, loopback-only, no repo personal data in tests | NFR-001, doc 11 §4 | agent (D-10) | T-031 | **done** 2026-11-19 — `backend/tests/integration/`; lifespan blocks non-loopback connect, `0.0.0.0` YAML raises, `run()` bind host is loopback, `git ls-files` has no personal/model artifacts; composer-2.5; **457** passed + 1 skipped `[M]` |
| T-033 | P1 eval harness: `scripts/run_evals` — GEC on `owner_reviewed_v1`, S2 fidelity regression gates | NFR-007, doc 12 | agent (D-10, implementer `composer-2.5`) | T-025 | **done** 2026-11-19 — `evals/harness.py` + `scripts/run_evals`; locked gates pass (GEC precision 0.8795, S2 surfacing 0.875/0.875/0.906 `[M]` 2026-11-11); false-candidate printed only; `--live` is a spike-scorer smoke, not the product grammar path and not a gate; confidence floor still unmeasured; **467** passed + 1 skipped `[M]` |
| T-035 | Data ownership backend: `GET /export` (JSON + audio zip under data dir `exports/`), `DELETE /data` typed confirm (stop runner, wipe DB + audio, re-migrate), `DELETE /sessions/{id}` (cascade + session observations + audio dir; 409 while active/analyzing); retention sweep | FR-081, AC-7, doc 09 §5, doc 11 §2 | agent (D-10) | T-018, T-019 | **done** 2026-11-13 — `storage/{export,retention}.py`; export zip (tombstoned facts skipped); session delete one transaction (evidence via Learner, analyze job rows, FTS rebuild, audio dir); delete-all = table wipe + VACUUM + fresh runner (not file re-migrate); `audio_retention_days` 90 sweep at startup + after analysis; composer-2.5; review made session delete atomic; 442 passed |
| T-034 | P1 exit verify: AC-1/2/3/7 measured; owner-audit checklist; `coach-verify` + docs handoff | AC-1…3,7 | agent+owner | T-032, T-033, T-035 | **done** 2026-12-10 — owner closed the remaining gates (network-off conversation, one week of use, ≥20 confirmed flags at ≥85% valid, one delete-all). No new evidence file. Session 18 (2026-11-24) stays the latency and review evidence: first-audio p50 **5.1 s** `[M]` (n=17; 4 replies > 6 s), review **579 s** `[M]`. Offline on that run is owner-stated. Dispute 1 and export stay the session 13 records. See `evals/reports/t034-session18-2026-11-24.md` |
| T-036 | Hands-free endpoint: one silence timer, 2000 ms hangover, so a thinking pause does not steal the turn | FR-010, doc 06 §4, doc 08 §2 | agent (D-10, implementer `composer-2.5`) | T-020 | **done** 2026-11-19 — 473 passed, 1 failed (env: `test_real_wav2vec2_worker_smoke`) |

### Brief — T-013 Backend app skeleton
```
T-013 Backend app skeleton
What:        Create `backend/app/` package with FastAPI factory, typed config loader (`config/app.yaml`), structured logging, error types, and testable lifespan (DB/ModelManager slots empty ok).
Requirements: NFR-001, NFR-002, FR-035     Decisions/ADRs: D-01, D-10, ADR-001
Docs to read: doc 07 §5–6, doc 10 §1–2, doc 11 §1, `backend-python.mdc`
Workflow:    coach-implement; implementer = composer-2.5 (D-10); coach-verify; coach-docs-handoff
Files:       backend/app/main.py, backend/app/core/{config,logging,errors,clock}.py, backend/tests/unit/test_config.py, pyproject.toml (backend package), config/app.yaml (ports, data_dir)
Out of scope: providers, DB migrations, frontend, WS
Validity:    No outbound network in import/app startup except 127.0.0.1 placeholder; pytest uses tmp data dir not ~/.local/share
Verify:      `uv run pytest backend/tests/unit -q` green; `uv run ruff check backend`; `uv run python -c "from backend.app.main import create_app"`
Depends on:  T-012     Risks: none
Done:        importable app, `/health` stub returns offline=true on loopback test client
```

### Brief — T-014 Storage migration 001
```
T-014 Storage migration 001
What:        Alembic env + migration 001 creating doc 09 P1 tables (no P2 mastery/practice tables); SQLAlchemy models; audio file store under configured data dir.
Requirements: FR-035, NFR-008     Decisions/ADRs: ADR-008, ADR-010
Docs to read: doc 09 §2 (P1 DDL), doc 10 §1 storage/, doc 11 (paths)
Workflow:    coach-implement; implementer = composer-2.5-fast (D-10)
Files:       backend/app/storage/{db,models,audio_store}.py, backend/app/storage/migrations/001_*.py, alembic.ini, backend/tests/unit/test_models.py
Out of scope: FTS triggers content sync, P2 tables, learner logic
Validity:    tests use :memory: or tmp_path; never write owner audio to repo
Verify:      alembic upgrade head on tmp DB; pytest model round-trips; WAL pragma set
Depends on:  T-013     Risks: FTS5 availability — gate migration on sqlite compile options
Done:        empty DB schema matches doc 09 P1 sketch
```

### Brief — T-015 Provider layer
```
T-015 Provider layer
What:        Implement `providers/base.py` Protocols and production adapters wrapping spikes engines (ASR-A Parakeet path, ASR-B wav2vec2, Kokoro TTS, Ollama LLM, Silero VAD). **No PronunciationProvider** (D-13/S5).
Requirements: FR-010–012, NFR-010     Decisions/ADRs: ADR-003, D-13, config/models.yaml
Docs to read: doc 08 §2–3, doc 10 §2, spikes/{asr_engines,tts_engines,ollama_client}.py
Workflow:    coach-implement; implementer = composer-2.5-fast (D-10)
Files:       backend/app/providers/*.py, backend/tests/unit/test_providers_fakes.py
Out of scope: ModelManager loading policy, WS, analysis pipeline
Validity:    unit tests use fakes only; optional live smoke manual not in CI
Verify:      pytest providers fakes green; ruff clean; one manual smoke script optional in spikes style
Depends on:  T-014     Risks: torch group alignment with spikes uv groups
Done:        Protocol-compliant fakes + real adapter modules importable
```

### Brief — T-016 ModelManager (in-process)
```
T-016 ModelManager
What:        `models_mgr/` registry + manager over the T-015 adapters: `acquire(role)` → handle (lazy load, ref-counted),
             `release(handle)`, `use_profile("live"|"analysis")`, `health()`, `shutdown()`; RAM accounting on per-role
             `est_rss_mb` against the profile budget; LRU-evict idle models; never evict a model with open handles.
             Models stay in-process (ASR-B subprocess worker = T-016b; owner 2026-11-11).
Requirements: NFR-005, NFR-001, NFR-006     Decisions/ADRs: ADR-005 (clarified 2026-11-11), ADR-013, D-13
Docs to read: doc 08 §7, doc 03 §3, doc 10 §1–2 + §8, config/models.yaml, backend/app/providers/{base,models_config,llm_ollama}.py
Workflow:    coach-implement, Agent mode; implementer = composer-2.5 (D-10); coach-verify; coach-docs-handoff
Files:       backend/app/models_mgr/{__init__,registry,manager}.py; config/models.yaml (per-role `est_rss_mb`, profiles);
             providers adapters: add idempotent `unload()` (Ollama: POST /api/generate keep_alive=0 on 127.0.0.1);
             backend/app/main.py (lifespan: create manager, no model loads at startup; `shutdown()` on exit);
             backend/tests/unit/test_model_manager.py
Rules:       - Roles: conversation_llm, analysis_llm, asr_a, asr_b, tts_coach, vad. Profiles from models.yaml:
               live = asr_a + conversation_llm + tts_coach + vad, budget `live_stack_target` (6500);
               analysis = asr_b + analysis_llm, budget `analysis_sequential_max` (5000).
             - Roles that resolve to the same model (both LLM roles = qwen3:4b-instruct) share ONE loaded entry and
               one RSS charge; switching profile must not unload/reload it.
             - Switching profile unloads idle models not in the new profile; acquiring a role outside the active
               profile → ModelUnavailable.
             - If a load cannot fit after evicting all idle models → `ModelUnavailable` (retryable=True). No silent overrun.
             - One asyncio.Lock serialises load/evict; concurrent acquire of the same role loads once; blocking loads
               run via `asyncio.to_thread`.
             - est_rss_mb seeds: asr_a Parakeet 1240 [M S1], LLM runner 3860 [M S7], tts Kokoro 600 [E], asr_b
               wav2vec2 1300 [E], vad 50 [E]. Label each in YAML comments. (So analysis cannot hold ASR-B + LLM at once:
               the LLM acquire must evict an idle ASR-B — test this.)
             - health(): per role loaded/refcount/est_rss_mb/last_used + profile, budget, charged total. No network
               except the Ollama loopback call already allowed by the offline guard.
Out of scope: subprocess workers (T-016b); real RSS measurement for eviction decisions; syncing `model_asset` DB rows
             (bootstrap); REST exposure of health (T-018); fallback model switching (doc 10 §8, later).
Validity:    unit tests use fakes with declared sizes and an httpx MockTransport for Ollama; no real models or network in CI.
Verify:      `uv run pytest -q` (all 198 existing + new green); `uv run ruff check .`. Tests must cover: lazy load; ref-count;
             LRU order; in-use never evicted; over-budget → ModelUnavailable; shared LLM entry across profiles;
             profile switch evicts; concurrent acquire loads once; unload sends keep_alive=0 to 127.0.0.1 only;
             shutdown unloads everything; offline guard stays installed. Optional manual smoke (not CI): acquire live
             profile with real models and log process RSS so the [E] seeds can be replaced with [M].
Depends on:  T-015     Risks: the LLM is not counted in the app's own RSS (it is in the Ollama runner) — accounting is by
             estimate, so record the smoke numbers; lock held during long loads blocks other roles (acceptable in P1).
Done:        `app.state.model_manager` is a working ModelManager; T-020 and T-023 can acquire roles through it.
```

### Brief — T-016b ASR-B subprocess worker
```
T-016b ASR-B subprocess worker
What:        Run the wav2vec2 ASR-B provider (torch, analysis-only) in a subprocess worker owned by ModelManager, so its
             memory is returned to the OS on release/evict and a crash cannot take down the server. Live roles stay
             in-process (owner 2026-11-11).
Requirements: NFR-005, NFR-006, NFR-001     Decisions/ADRs: ADR-005, ADR-001, D-13
Docs to read: doc 08 §7, doc 10 §2 + §8, T-016 manager code, backend/app/providers/asr_wav2vec2.py
Workflow:    coach-implement, Agent mode; implementer = composer-2.5 (D-10); coach-verify; coach-docs-handoff
Files:       backend/app/models_mgr/workers/{__init__,asr_worker,client}.py; models_mgr/registry.py (asr_b → worker
             client implementing ASRProvider); backend/tests/unit/test_asr_worker.py
Rules:       spawn start method (no fork of the asyncio server); worker installs the offline guard before importing
             torch; PCM in / Transcript out over a pipe (no pickled torch objects); per-call timeout → ProviderTimeout;
             worker death → ProviderUnavailable, one automatic respawn on next acquire; release/evict terminates the
             process and waits for exit.
Out of scope: workers for ASR-A/TTS/VAD; pronunciation model (D-13); analysis pipeline wiring (T-023).
Validity:    tests use a fake ASR target inside the worker (no torch, no model files); real wav2vec2 only in optional smoke.
Verify:      `uv run pytest -q`, `uv run ruff check .`; tests: round-trip transcript, evict → child pid gone, kill -9 child
             → ProviderUnavailable then respawn, timeout path, offline guard active in child.
Depends on:  T-016     Risks: spawn start-up cost (~seconds for torch) per analysis job — acceptable; log it.
Done:        `acquire("asr_b")` returns a worker-backed provider; evicting it frees the child process.
```

### Brief — T-017 Job runner
```
T-017 Job runner
What:        In-process background runner over the existing SQLite `job` table: enqueue, claim, run one job at a time,
             retry, resume after crash, cancel. Generic handler registry plus an `analyze_session` handler that runs an
             ordered list of stages with a checkpoint after each stage. Stages are stubs here; real ones are T-023+.
Requirements: FR-028, NFR-006, NFR-001     Decisions/ADRs: ADR-005 (one heavy model family at a time)
Docs to read: doc 08 §4 (stage list, "Runtime" line), doc 10 §1 (`jobs/runner.py`) + §8 (max 3 attempts),
             doc 09 `job` table, backend/app/storage/{db,models}.py, backend/app/main.py, backend/app/core/{clock,errors}.py
Workflow:    coach-implement, Agent mode; implementer = composer-2.5 (D-10); coach-verify; coach-docs-handoff
Files:       backend/app/jobs/{__init__,runner,analyze}.py; backend/app/main.py (lifespan: open DB → app.state.db,
             start runner → app.state.job_runner, stop on exit); backend/tests/unit/test_job_runner.py
Rules:       - Use the existing `job` table and statuses (queued/running/done/failed/cancelled). No new migration.
               Timestamps are ISO-8601 UTC strings from an injected `Clock`.
             - API (Pydantic v2 `JobView` out): `enqueue(type, payload) -> id`, `get(id) -> JobView`, `cancel(id)`,
               `register(type, handler)`, `start()`, `stop()`. Unknown `type` at enqueue → ValueError.
             - One asyncio worker task; strictly one job running at a time (ADR-005). Woken by an asyncio.Event on
               enqueue (no busy polling). Claim = single UPDATE queued→running, attempts += 1, started_at set.
               Sync SQLAlchemy calls run via `asyncio.to_thread`; each status change is its own committed transaction.
             - Handler signature: `async (ctx) -> None`, where ctx exposes job id, payload, `checkpoint(stage, result)`
               (merges into payload_json and commits), `is_cancelled()`, and a `progress` callback hook (0–1) for later WS
               use (T-021). No REST/WS here.
             - analyze_session payload: `{"session_id": int, "stages": {name: {"done": true, "result": {...}}},
               "progress": float}`. Stages with done=true are skipped on resume. Stage names from doc 08 §4 (1–8, 10, 11);
               stage 9 (pronunciation) is absent per D-13. Stub stages return `{}`. Each stage must be idempotent.
             - Retry: exception in handler → record `error`; if `CoachError` with retryable=False → failed now; else
               if attempts < 3 → back to queued; else failed. finished_at set on done/failed/cancelled.
             - Crash recovery at start(): every `running` row → `queued` (the interrupted run already counted as an
               attempt); if attempts ≥ 3 → failed with error "interrupted". Checkpoints survive, so resume skips done stages.
             - Cancel: queued → cancelled immediately; running → flag checked between stages, then cancelled.
               done/failed/cancelled → no-op.
             - stop(): finishes the current stage, leaves the job `running` (recovered on next start), awaits the task.
             - Logs carry job id/type/status/attempt only — never payload contents (may hold learner text).
Out of scope: real analysis stages (T-023–025); `GET /jobs/{id}` (T-018); WS `analysis` frame (T-021); session-end
             trigger (T-018); multiple workers; job priorities; scheduled retries/backoff.
Validity:    tests use a temp data_dir (conftest) and fake handlers; no models, no network.
Verify:      `uv run pytest -q` (220 existing + new green, 1 skipped), `uv run ruff check .`. Tests must cover: enqueue →
             done; one-at-a-time ordering (FIFO by id); retryable failure retries then succeeds; 3 failures → failed;
             non-retryable → failed after 1 attempt; crash mid-stage (simulate by stopping runner / fresh runner on same
             DB) resumes and skips checkpointed stages; recovery marks attempts≥3 as failed; cancel queued and running;
             analyze_session has no stage 9; app lifespan sets app.state.db and app.state.job_runner and shuts down cleanly.
Depends on:  T-014     Risks: SQLite write contention with the live path (WAL + busy_timeout already set); long sync DB
             calls on the event loop (hence to_thread).
Done:        `app.state.job_runner` accepts `analyze_session` jobs and survives restart; T-018 and T-023 can build on it.
```

### Brief — T-018 REST P1
```
T-018 REST P1
What:        `/api` REST surface for P1 over the existing DB, ModelManager and JobRunner: health, profile row, session
             start/end/list/get, review (404 until ready), job status, and 501 scaffolds for export / delete-all /
             per-session delete. Session end enqueues `analyze_session`. Loopback Host/Origin checks + per-launch token.
Requirements: FR-080, FR-081 (scaffold only), FR-082 (settings blob), FR-001 (profile), FR-028, NFR-001, NFR-003
             Decisions/ADRs: ADR-001, ADR-002, ADR-005, D-10, D-13
Docs to read: doc 10 §5 + §8, doc 11 §1 + §4, doc 09 §2 (profile/session/review/job), backend/app/main.py,
             backend/app/jobs/runner.py, backend/app/models_mgr/manager.py (`health()`), backend/app/core/errors.py
Workflow:    coach-implement, Agent mode; implementer = composer-2.5 (D-10); coach-verify by reviewer; coach-docs-handoff
Files:       NEW backend/app/api/{__init__,schemas,security,rest}.py; backend/app/main.py (include router, middleware,
             token on app.state); backend/app/jobs/runner.py (ONLY the thread-safe wake below);
             NEW backend/tests/unit/test_api_*.py; existing tests that call `/api/health` (base_url change only).
Rules:
  Async / blocking
   - Route handlers are `async def`. Every SQLAlchemy call and every JobRunner `enqueue/get/cancel` runs through
     `asyncio.to_thread` (one small sync helper per operation, each opening its own `app.state.db()` session).
     `ModelManager.health()` is in-memory → call directly. No sync DB call on the event loop.
   - runner.py: `asyncio.Event.set()` is not thread-safe, so `enqueue` from a worker thread could lose the wake
     (the T-017 hang class). `start()` stores the running loop; enqueue wakes via `self._wake.set()` when called on
     that loop's thread, else `loop.call_soon_threadsafe(self._wake.set)`; no loop yet → plain set(). No other
     runner changes; all existing runner tests stay green unchanged.
  Errors
   - Pydantic v2 request/response models in api/schemas.py (`extra="forbid"` on requests; strings max_length 200,
     lists ≤ 20 items). Domain errors raise `CoachError` subclasses → existing envelope
     `{"error":{code,message,retryable}}`. Unknown id → `NotFound`; `runner.get` KeyError → `NotFound`.
     Add in api/ (not core/): `Conflict` (409, CONFLICT) and `NotImplementedYet` (501, NOT_IMPLEMENTED), both
     subclasses of CoachError. FastAPI 422 validation errors stay as FastAPI default.
  Security (doc 11) — lands HERE for REST
   - Middleware on paths starting `/api`: (1) Host must be one of 127.0.0.1 / localhost / [::1] / settings.host,
     with no port or settings.port → else 403 `FORBIDDEN_HOST`. (2) If an `Origin` header is present it must be
     exactly `http://{127.0.0.1|localhost}:{settings.port}` → else 403 `FORBIDDEN_ORIGIN`; absent Origin is allowed
     (non-browser clients; browsers always send it cross-site). (3) Header `X-Coach-Token` must equal
     `app.state.api_token` (secrets.compare_digest) → else 401 `UNAUTHORIZED`. `GET /api/health` is exempt from (3)
     only (no personal data; needed for readiness checks). Same error envelope.
   - Token: `secrets.token_urlsafe(32)` generated in create_app, stored on `app.state.api_token`, never logged,
     never returned by any endpoint. No CORS middleware.
   - Later: WS Host/Origin/token on upgrade = T-021; delivering the token to the UI (static bootstrap) = T-026;
     loopback-only start / file modes / egress test = T-032.
  Endpoints (all under /api)
   - GET /health → {status:"ok", offline:true, version, models: ModelManager.health(), jobs:{queued:int,
     running:int|null}} (counts from `job` table). No Ollama network probe.
   - GET /profile → singleton row (id=1) fields: display_name, l1, target_accent, goals[list], interests[list],
     self_level, level_estimate (read-only), available_min_per_day, settings{dict}, updated_at. No row → same shape
     all null/empty, 200. PUT /profile → upsert; only fields present in the body change (exclude_unset);
     level_estimate not accepted; JSON fields stored in *_json columns; created_at/updated_at from injected Clock.
   - /profile/facts routes: NOT here → T-019 (ADR-002: profile memory goes through LearnerService).
   - POST /sessions {mode:"conversation"|"baseline", scenario?, concept_id?} → 201 {id, ws_url:"/ws/session/{id}"};
     status "active", started_at now. "practice" → 422 (P2).
   - POST /sessions/{id}/end → conditional UPDATE status active→analyzing + ended_at (rowcount 0 → 409 if the
     session exists, 404 if not), then enqueue `analyze_session` {"session_id":id,"stages":{},"progress":0.0};
     if enqueue raises, set status back to "ended" and re-raise. → 202 {session_id, status:"analyzing", job_id}.
   - GET /sessions?limit=50&offset=0 (limit 1–200) → newest first; GET /sessions/{id}. Fields: id, mode, scenario,
     concept_id, started_at, ended_at, status. Never plan/brief/metrics/model_info JSON.
   - GET /sessions/{id}/review → review row exists: 200 {session_id, status, content (parsed content_json),
     generated_at}. Session exists, no row: 404 body {"error":{code:"REVIEW_NOT_READY",message,retryable:true},
     "status": session.status}. Session missing: plain NotFound.
   - GET /jobs/{id} → JobView (existing model).
   - Scaffolds → 501 NOT_IMPLEMENTED, no reads/writes: GET /export; DELETE /data (body {"confirm":"DELETE"} validated
     first: wrong/missing → 422); DELETE /sessions/{id}. Owned by T-035.
  Logging / privacy
   - Log method, route template, status, ids only. Never profile values, scenario text, payloads, token or headers.
Out of scope: WebSocket (T-021); real analysis stages + session → analyzed transition (T-023–025); profile facts
             and dispute routes (T-019); GET /audio (T-020+); GET /models, POST /models/{role}/warm (T-027 if needed);
             export/delete implementation (T-035); frontend (T-026); new migrations.
Validity:    tests use the conftest temp data dir, TestClient(app, base_url="http://127.0.0.1:8765") inside `with`,
             the token from app.state.api_token; no models, no network, no sleeps > 0.05 s, every wait bounded.
Verify:      `timeout 120 uv run pytest -q -p no:cacheprovider` 5× green (236 + new, 1 skipped); `uv run ruff check .`;
             `pgrep -af pytest` empty afterwards. Tests must cover: health shape + no token needed; bad Host 403; bad Origin
             403; good Origin ok; missing/wrong token 401; profile GET empty → PUT partial → GET; level_estimate rejected;
             session create/list/get/404; end → 202 + job exists and reaches "done" with the real runner; second end
             409; end unknown 404; review 404 REVIEW_NOT_READY with status "analyzing", then 200 after inserting a
             review row; GET /jobs/{id} + 404; scaffolds 501 (and DELETE /data 422 without confirm); enqueue from a
             worker thread wakes an idle runner within 2 s (thread-safe wake regression).
Depends on:  T-016, T-017     Risks: end→enqueue is two transactions (crash between leaves "analyzing" with no job;
             T-023 adds a startup sweep if seen); token unusable by a browser until T-026 bootstrap.
Done:        P1 REST contract callable from tests; T-019/T-021/T-026 build on api/.
```

### Brief — T-019 Learner service v1
```
T-019 Learner service v1
What:        `backend/app/learner/` = the single writer (ADR-002) for observations, disputes, profile facts and the
             concept mirror. REST `/profile/facts` CRUD + `POST /observations/{id}/dispute` go through it.
             No mastery_state / mastery_history writes (P2); no recurrence promotion (T-025 adds `promote_or_demote`).
Requirements: FR-035, FR-045, AC-3, NFR-001     Decisions/ADRs: ADR-002, ADR-004, ADR-008, D-10, D-13
Docs to read: doc 10 §3 (service API) + §5; doc 09 §2 (profile_fact, concept, observation, dispute) + §6;
             doc 05 §2 (concept IDs) + §3/§3.1; backend/app/api/{rest,schemas,security}.py; backend/app/main.py;
             backend/app/storage/models.py; backend/tests/unit/test_api_rest.py (client/token fixtures)
Workflow:    coach-implement, Agent mode; implementer = composer-2.5 (D-10); coach-verify by reviewer; coach-docs-handoff
Files:       NEW backend/app/learner/{__init__,service,schemas,concepts}.py; NEW content/concepts/index.yaml;
             backend/app/api/{rest,schemas}.py (new routes only); backend/app/main.py (lifespan: load concepts,
             app.state.learner); NEW backend/tests/unit/test_learner_*.py, test_api_learner.py
Rules:
  Concept mirror (P1 seed; curated cards stay P2)
   - content/concepts/index.yaml: list of {id, domain, title, level: null} for doc 05 §2 v0 IDs in domains gram,
     vocab (collocation, phrasal_verbs, word_choice, register; no topic.<x>), flu. IDs are `domain.` + doc 05 name
     (e.g. `gram.verb.past_simple`, `flu.pausing`). No pron/comm/listen in P1 (D-13; P2+). Title = readable English.
   - concepts.load_concepts(path) validates (id regex `^(gram|vocab|flu)(\.[a-z_]+){1,2}$`, domain = id prefix,
     no duplicates) → ConfigError on bad/missing file. sync_concepts(session) upserts by id (insert new; update
     domain/title/level); never deletes rows. Called in lifespan after open_database, before the runner starts.
  Service (sync; DB via injected session_factory + Clock; API calls it through asyncio.to_thread)
   - add_observations(list[NewObservation]) -> list[int]: one transaction, all-or-nothing. Validate: concept_id
     exists in `concept`; kind/context/scaffold/status in the doc 09 enums; confidence in [0,1] or None;
     weight = doc 05 §3 default for (context, scaffold) when None (S0 conv 1.0 · S0 delayed_probe 1.5 · S1 0.8 ·
     S2 0.5 · S3 0.25; constants in learner/, not config yet); status "confirmed" requires detail.confirmed_by =
     non-empty list of rule names (doc 09 §6 evidence; e.g. ["samples_2of3","classifier_valid"]); "disputed" not
     accepted on insert. ts/created_at from Clock when None. Violations → `LearnerValidationError` (CoachError,
     422, LEARNER_VALIDATION) and nothing is written.
   - dispute(observation_id, reason, note) -> DisputeResult: reason in not_an_error|did_not_say|asr_wrong|other;
     unknown id → NotFound; status already disputed/rejected → Conflict (409). Same transaction: insert `dispute`
     row; set status "disputed"; append {ts, from, to:"disputed", by:"owner", reason} to detail_json.history
     (create list if absent; never touch other observation columns).
   - Profile facts: list_facts() (deleted=0, pinned first then updated_at desc), add_fact(key, value, pinned,
     source_turn_id=None, confidence=1.0), update_fact(id, partial: key/value/pinned), delete_fact(id).
     Delete = tombstone: deleted=1 and value=NULL (content gone; key kept so a future extractor does not re-add
     it). Unknown or already-deleted id → NotFound. key ≤ 60 chars, value ≤ 300 chars, both non-empty after strip.
  Single writer (doc 09 §6 "enforced by module API + test")
   - Static test: no module under backend/app outside learner/ and storage/ constructs or updates Observation,
     Dispute or ProfileFact (scan source for `Observation(`, `Dispute(`, `ProfileFact(`, `update(Observation`,
     `update(ProfileFact`). Reads are allowed elsewhere.
  REST (under /api; same middleware, token required; Pydantic extra="forbid")
   - GET /profile/facts → {facts:[{id,key,value,pinned,source_turn_id,confidence,updated_at}]};
     POST → 201 fact; PATCH /profile/facts/{id} (exclude_unset) → fact; DELETE → 204.
   - POST /observations/{id}/dispute {reason, note? ≤ 500} → 200 {observation_id, dispute_id, status:"disputed"}.
  Logging / privacy: ids, counts and reason codes only; never fact keys/values, notes or observation text.
Out of scope: mastery fold/recompute/mastery_map/evidence (P2); recurrence promotion (T-025); fact extraction
             from conversation (T-022/T-025); ASR per-word calibration table from `asr_wrong` (T-023 follow-up);
             ERRANT type → concept map (T-024; may need a catch-all id — decide there); export/delete (T-035);
             new migrations (schema is enough).
Validity:    conftest temp data dir; settings via load_settings().model_copy(update=...); TestClient as in T-018;
             no models, no network.
Verify:      `timeout 120 uv run pytest -q -p no:cacheprovider` 5× green (257 + new, 1 skipped); `uv run ruff check .`;
             `pgrep -af pytest` empty. Tests cover: concept file validation + idempotent sync (second run = no
             dupes, edits applied); add_observations ok + default weights + each rejection (unknown concept, bad
             enum, confidence range, confirmed without confirmed_by, disputed on insert) and no partial write;
             dispute → row + status + history entry, 404, 409 second dispute; facts CRUD order, partial PATCH,
             tombstone hides fact and clears value, 404 after delete, length limits 422; routes need token;
             single-writer static test.
Depends on:  T-014, T-018     Risks: seed concept list may not cover every ERRANT type (T-024 decides catch-all);
             tombstone keeps fact keys (privacy) — T-035 export must skip deleted facts.
Done:        app.state.learner is the only writer path; T-025 can persist observations and T-029 can dispute them.
```

### Brief — T-023 Analysis stages 1–3 + S2 gating (D-13)
```
T-023 Analysis stages 1–3 + false-candidate gate
What:        Replace the stub bodies of analyze_session stages "1","2","3" with deterministic
             segment/normalise, ASR-B verbatim pass, and divergence filtering. Port the S2
             filter into backend/app/analysis (do not import spikes from app code). Add the
             doc 08 §3 item 6 confidence drop on top of that filter. Stages 4–8 and 10–11 stay
             empty stubs. Stage 9 stays absent (D-13). Job payload records raw vs kept counts.
Requirements: FR-012, NFR-001, NFR-006     Decisions/ADRs: D-13, ADR-003, ADR-005
Docs to read: doc 08 §3 and §4 rows 1–3 (not §4.1), doc 09 turn columns, doc 10 §1 analysis/
             + §8 degrade line, spikes/s2_metrics.py (port source only), backend/app/jobs/analyze.py,
             backend/app/providers/base.py (Word, Transcript), backend/app/models_mgr/manager.py
Workflow:    coach-implement, Agent mode; implementer = composer-2.5 (D-10); reviewer runs
             coach-verify + coach-docs-handoff. Do not edit TASKS/STATUS/HANDOFF/DECISIONS/docs.
Files:       backend/app/analysis/{__init__.py,divergence.py,audio_pcm.py,pipeline.py};
             backend/app/jobs/analyze.py; backend/app/main.py (bind deps);
             backend/app/models_mgr/manager.py (one public transcribe(handle, pcm, sr) that
             delegates to the acquired ASRProvider — no other manager changes);
             backend/app/core/config.py + config/app.yaml (asr_conf_floor only);
             backend/tests/unit/test_divergence_gate.py;
             backend/tests/unit/test_job_runner.py (update the no-stage-9 test).
Rules:
  Handler binding
   - Keep JobContext's signature. Add build_analyze_handler(deps) -> async (ctx) -> None.
     main lifespan registers that, closing over the app's session_factory, ModelManager,
     and settings.asr_conf_floor. analyze_session payload stays {session_id, stages, progress}.
  Stage 1 — segment & normalise (no models)
   - Learner turns only (speaker=="learner"), ordered by idx. Missing session → CoachError
     retryable=False. Zero learner turns → empty result, job still succeeds. Coach turns ignored.
   - Normalise A-text with the ported normalize (lowercase, strip punctuation, contraction
     expand, digits 0–20). Strip only whole-token fillers: um, uh, er, ah, hmm, mm, mhm.
     Do not strip "like" / "you know". Record filler_count per turn. Do not write observations.
  Stage 2 — ASR-B (one acquire for the stage, release in finally)
   - Switch to profile "analysis", remember the previous profile from health(), restore it
     after release. acquire("asr_b"); on ModelUnavailable / ProviderUnavailable, or
     ProviderTimeout after one retry: do not fail the job. Mark every learner turn
     asr_b="skipped", skip_reason set, reduced_confidence=true (doc 08 fallback). No B text.
   - Audio: turn.audio_path null → skip_reason "no_audio", reduced_confidence=true.
     Else read only a path under the configured data_dir (reject escape). Decode 16-bit mono
     WAV (stdlib wave) or raw .pcm s16le. If the header says sr != 16000, skip_reason
     "sample_rate_unsupported". Any other codec (including .opus) → skip_reason
     "audio_codec_unsupported". No new dependency and no opus decoder.
   - On success: persist Turn.text_verbatim (overwrite, idempotent). Do NOT overwrite
     words_json (that is ASR-A, written later by T-020). Put B words only in the stage
     checkpoint: [{w, start_ms, end_ms, conf}].
  Stage 3 — divergence + gates (no models)
   - Read stage 1 and 2 results from ctx.payload (resume must work when those stages are
     already done). If asr_b was skipped: raw=0, kept=0, reduced_confidence=true, no candidates.
   - Else port: divergence_candidates then classify_divergence_candidate. Copy the pure
     helpers (align, function-word/inflection keep, compound/near-spelling drop, plausible-B
     vocab). Vocab = /usr/share/dict/american-english when that file exists, plus the same
     extra list as spikes; tests pass an explicit vocab and must not depend on the OS file.
   - Confidence gate runs only on candidates the filter KEPT. Span conf = mean of numeric
     (non-NaN) word confs. A side from words_json [{w,start_ms,end_ms,conf}] aligned by
     index to the normalised A tokens; B side from the stage-2 B words in the candidate span.
     Drop reason "drop:low_conf" only when BOTH means exist and both < asr_conf_floor.
     Missing/NaN on either side, or words_json length != normalised A token count → do not
     drop (set conf_gate "unaligned" or "no_conf" on that turn). Floor default 0.40, labelled
     [E] in app.yaml comment — untested in S2; T-033 measures it. Do not retune from owner audio.
  Checkpoint result (stage "3"), counts required:
   - per turn: turn_id, idx, raw_candidates, kept_after_filter, kept_after_conf,
     reduced_confidence, skip_reason|null, filler_count, conf_gate.
   - session totals: raw_total, kept_total.
   - kept candidates may store a_words/b_words/reason in the DB payload (data dir only).
     Logs: ids, counts, skip reasons only — never transcript text, word strings, or audio bytes.
  Resume / cancel: existing runner skips stages with done=true and checks cancel between
   stages. Do not re-checkpoint a done stage. Stages 4–8, 10, 11 still checkpoint {}.
  Single writer: this task UPDATEs Turn.text_verbatim only. No Observation / Dispute /
   ProfileFact construction. Do not change session status (stays "analyzing"; T-025 sets analyzed).
Out of scope: GEC (T-024); observations and review (T-025); WebSocket progress (T-021);
             owner-audio S2 re-measure and false-candidate rate on the owner set (T-033 —
             personal data, not a unit-test gate); opus/resample; pronunciation imports;
             new migrations; changing JobContext or the job table.
Validity:    conftest temp data dir; settings via load_settings().model_copy(update=...);
             fake ASR only (no torch, no models, no network, no ~/.local/share/english_coach).
Verify:      `export PATH="$HOME/.local/bin:$PATH" UV_PYTHON="$HOME/.local/bin/python3.12"`
             then `timeout 180 uv run pytest -q -p no:cacheprovider` and `uv run ruff check .`
             green; `pgrep -af pytest` empty afterwards.
             Tests: port matches spikes.classify_divergence_candidate on a fixed (a,b) table
             (import spikes only from the test); filter keeps a function-word swap and drops
             compound/spacing, near-spelling, b-nonword, and content-word noise; conf gate
             drops a kept candidate when both confs are below the floor and keeps it when
             either side is high or missing; stage 2 skip reasons (no audio, bad codec,
             ASR-B unavailable) set reduced_confidence and produce zero candidates; success
             path writes text_verbatim and does not change words_json; checkpoint resume
             skips a done stage 2 (fake ASR not called again); no stage "9" in the payload;
             static scan: analysis/ and jobs/ do not construct Observation, Dispute, ProfileFact.
Depends on:  T-017, T-015, T-016b
Risks:       Floor 0.40 is [E]; over-filtering is T-033's problem, do not "fix" recall here.
             Opus audio cannot be decoded until a later task adds a decoder — skipped honestly.
Done:        analyze_session checkpoint for stage 3 has raw_total and kept_total; stage 9 absent.
```

### Brief — T-020 Voice loop (turn policy, state machine, crash-safe persistence)
```
T-020 Voice loop
What:        Transport-agnostic `voice/` session loop: takes 16 kHz PCM16 frames + PTT/mode/text inputs, endpoints
             utterances (Silero VAD hands-free or push-to-talk), saves learner audio + turn row BEFORE ASR/LLM, runs
             ASR-A, emits doc 10 §6 `state`/`asr`/`error` events through an injected emitter, then hands the turn to an
             injected reply handler (T-022 plugs the conversation engine in; default no-op). No WebSocket (T-021).
Requirements: FR-010, FR-011, FR-012 (A-pass + audio kept for B-pass), NFR-001, NFR-004, NFR-008
             Decisions/ADRs: ADR-005 (live profile, in-process), ADR-013, D-10, D-13
Docs to read: doc 08 §2 (turn policy, persistence), doc 10 §2 (+ T-015 as-built) + §6 (frame shapes) + §7, doc 09 §2
             `turn` + §5 (audio layout), backend/app/providers/{base,vad_silero,vad_segment,fakes}.py,
             backend/app/models_mgr/manager.py (acquire/release, module `transcribe`), backend/app/storage/audio_store.py,
             backend/app/jobs/analyze.py `_resolve_audio_path` + analysis/audio_pcm.py (what stage 2 can read)
Workflow:    coach-implement, Agent mode; implementer = composer-2.5 (D-10); reviewer runs coach-verify +
             coach-docs-handoff. Implementer does not edit TASKS/STATUS/HANDOFF/DECISIONS/docs.
Files:       NEW backend/app/voice/{__init__,events,turn_policy,persist,loop}.py;
             backend/app/providers/{base,vad_silero,fakes}.py (VAD `reset()` only);
             backend/app/core/config.py + config/app.yaml (`turn_policy` block only);
             scripts/fetch_speech_models (add `silero` step);
             NEW backend/tests/unit/test_voice_{turn_policy,loop}.py
Rules:
  Shape
   - `VoiceLoop(session_id, *, session_factory, model_manager, audio_store, settings, emit, reply=None, clock)`.
     `emit: async (VoiceEvent) -> None`; `reply: async (LearnerTurn) -> None`, LearnerTurn = {session_id, turn_id,
     idx, text, utterance_end_monotonic}. Inputs: `await start()`, `await on_audio(bytes)`, `await on_ptt(bool)`,
     `await on_mode(handsfree: bool)`, `await on_text(str)`, `await close()`.
   - events.py: Pydantic v2 models matching doc 10 §6 exactly: StateEvent {t:"state", v: listening|transcribing|
     thinking|speaking|idle}, AsrEvent {t:"asr", text, final:true, turn: idx}, ErrorEvent {t:"error", code, message}.
     No partial captions in P1. T-022 emits coach/audio/metrics events itself through the same `emit`.
  Start / close
   - start(): session must exist with status "active" (else NotFound / Conflict). Acquire `vad` and `asr_a` once
     for the session; do NOT call use_profile (if analysis holds the profile, acquire raises ModelUnavailable →
     propagate; T-021 maps it to an error frame). Call vad `reset()`. Emit state "listening".
   - close(): stop accepting input; if a turn is being processed, await it (its audio and row must land);
     discard a partial un-ended utterance; release both handles in finally; emit state "idle". Idempotent.
  Turn policy (turn_policy.py: pure, no I/O, unit-tested on synthetic frames)
   - Frames: even byte length, 1–3200 bytes (≤100 ms); else ErrorEvent BAD_FRAME, frame ignored. Stream clock =
     ms of audio received since start() (all frames, including dropped ones); turn started_ms/ended_ms use it.
   - Hands-free (default from `turn_policy.default_handsfree`): feed every frame to VAD while listening. Keep a
     pre-roll ring of the last `preroll_ms` + vad min_segment_ms of audio so the utterance starts at the
     speech_start `offset_ms` (start is deferred by min_segment_ms). speech_end closes the utterance.
   - PTT: on_ptt(true) while listening starts capture; on_ptt(false) ends it. VAD not consulted while in PTT mode.
     on_mode switch while capturing discards the partial utterance.
   - Utterances shorter than `min_utterance_ms` (400) are discarded silently (doc 08 §2). Reaching
     `max_utterance_ms` (30000) force-ends the utterance (processed normally).
   - Barge-in off: frames and PTT presses while not "listening" are dropped (counted, debug log); never buffered.
  Turn processing (one at a time; runs as a task so on_audio never blocks on ASR)
   1. State "transcribing". In ONE to_thread transaction (persist.py): idx = max(idx)+1 for the session (0 if
      none), save audio via AudioStore as 16-bit mono 16 kHz WAV (stdlib `wave`, suffix "wav"), insert Turn
      {speaker:"learner", idx, started_ms, ended_ms, audio_path:"audio/<sid>/<idx>.wav" (relative to data_dir —
      what analysis `_resolve_audio_path` expects)}, commit. If the insert fails, delete the just-written file.
   2. ASR-A via manager module `transcribe(handle, pcm, 16000)`. ProviderTimeout → retry once. Success → UPDATE
      the same row: text_display = transcript.text, words_json = [{w,start_ms,end_ms,conf}] (NaN conf → null),
      asr_info_json {model, avg_conf|null, verbatim:false}, latency_json {audio_ms, asr_ms}. Then emit AsrEvent.
      Failure (ProviderUnavailable / second timeout / empty text) → row keeps audio, asr_info_json {error: code},
      ErrorEvent ASR_FAILED (or no event for empty text), back to "listening"; reply NOT called.
   3. State "thinking", await reply(LearnerTurn) if set; reply exception → ErrorEvent REPLY_FAILED (turn kept).
      Then state "listening" (vad reset()).
   - on_text(text): typed fallback, 1–2000 chars after strip (else BAD_TEXT). Same path minus audio/ASR: row with
     text_display, no audio_path/words_json, asr_info_json {source:"typed"}; emit AsrEvent; reply. Only while
     "listening".
  VAD reset (providers, minimal)
   - Add `reset()` to the VADProvider Protocol, SileroVadProvider (new VadSegmentTracker; backend `reset()` if
     sherpa exposes it, else recreate the detector) and FakeVAD. The manager shares one VAD entry, so state must
     not leak between sessions/turns. No other provider changes.
  Config: config/app.yaml `turn_policy: {default_handsfree: true, min_utterance_ms: 400, max_utterance_ms: 30000,
   preroll_ms: 300}` + typed model in core/config.py (all > 0, min < max). VAD timings stay in models.yaml.
  Fetch: scripts/fetch_speech_models gains `--only silero` (and in "all"): download sherpa-onnx
   `asr-models/silero_vad.onnx` to `spikes/out/models/silero/silero_vad.onnx` (the path `silero_vad_path` checks).
   Do not run it in tests.
  Single writer / privacy: voice/ writes Turn rows only (no Observation/Dispute/ProfileFact). Coach turn rows are
   T-022's. Logs: session id, turn idx, durations, sizes, error codes — never transcript text or audio bytes.
Out of scope: WebSocket + frame (de)serialisation + Host/Origin/token (T-021); LLM/TTS/brief/chunker/coach rows/
             metrics frame (T-022); partial captions; opus encoding; resampling (client sends 16 kHz); barge-in/AEC
             (P5); GET /audio; session-end trigger (REST already has it); retention sweep (T-035); new migrations.
Validity:    conftest temp data dir; settings via load_settings().model_copy(update=...); FakeASR/FakeVAD (scripted)
             through a ModelManager built on a fake registry as in test_model_manager.py; no models, no network,
             no sleeps > 0.05 s, every await bounded with asyncio.wait_for.
Verify:      `export PATH="$HOME/.local/bin:$PATH" UV_PYTHON="$HOME/.local/bin/python3.12"` then
             `timeout 180 uv run pytest -q -p no:cacheprovider` (299 + new green, 1 skipped) and `uv run ruff check .`;
             `pgrep -af pytest` empty afterwards. Tests cover: turn policy — hands-free start/end with pre-roll
             (utterance begins at offset_ms), <400 ms discarded, 30 s force-end, PTT on/off, mode switch discards,
             bad frame sizes; loop — event order listening→transcribing→asr→thinking→listening; turn row + WAV file
             exist BEFORE the fake ASR is called (assert inside the fake); WAV is 16 kHz mono s16 and analysis
             `load_pcm16_mono` reads it back; audio_path relative; idx increments 0,1,2; NaN conf → null in
             words_json; ASR timeout retried once; ASR unavailable keeps row+audio, no reply, error event; reply
             exception → REPLY_FAILED and loop keeps listening; frames during thinking are dropped; typed turn;
             start on non-active session → Conflict; close() during processing awaits the turn and releases
             handles (manager health refcount 0); VAD reset called on start and after each turn; static scan:
             voice/ constructs no Observation/Dispute/ProfileFact.
Depends on:  T-015, T-016     Risks: VAD runs on the event loop per 20 ms frame (sherpa is sub-ms; measure in the
             owner smoke, move to a thread if not); WAV ≈ 1.9 MB/min of learner speech `[E]` (retention T-035);
             live session started during an analysis job fails with ModelUnavailable (T-021 surfaces it).
Done:        A test drives VoiceLoop with synthetic frames and gets a persisted, transcribed learner turn plus a
             reply call; T-021 can bind WS frames to it and T-022 can pass the conversation engine as `reply`.
```

### Brief — T-021 WebSocket `/ws/session/{id}` (transport + upgrade security)
```
T-021 WebSocket session transport
What:        `/ws/session/{id}` binds doc 10 §6 client frames to one VoiceLoop and sends its events back as JSON text
             frames. Host, Origin and token are checked before the upgrade is accepted. One live socket per app.
             `{"t":"end"}` ends the session through the same code path as REST and streams `analysis` progress.
             No conversation reply yet (T-022 passes `reply`).
Requirements: FR-001, FR-010, FR-011, NFR-001, NFR-003, AC-7 (WS part of doc 11 §4)
             Decisions/ADRs: ADR-001, ADR-005, D-10, D-13
Docs to read: doc 10 §6 (frames) + §5 as-built (REST security) + §8; doc 11 §1 row 2 + §4; backend/app/api/
             {security,rest,schemas}.py; backend/app/voice/{loop,events}.py; backend/app/main.py;
             backend/app/jobs/runner.py (JobView, statuses); backend/tests/unit/test_voice_loop.py (`_manager` fake
             registry) + test_api_rest.py (client/token fixtures)
Workflow:    coach-implement, Agent mode; implementer = composer-2.5 (D-10); reviewer runs coach-verify +
             coach-docs-handoff. Implementer does not edit TASKS/STATUS/HANDOFF/DECISIONS/docs.
Files:       NEW backend/app/api/ws.py; NEW backend/app/api/ws_schemas.py; backend/app/api/security.py (make the
             Host/Origin/token checks reusable; REST behaviour unchanged); backend/app/api/rest.py (move the end
             logic into one shared async helper; route behaviour unchanged); backend/app/main.py (include ws router,
             app.state.audio_store, live-socket slot); NEW backend/tests/unit/test_api_ws.py
Rules:
  Upgrade security (before accept; ApiSecurityMiddleware is BaseHTTPMiddleware and does NOT see websocket scope)
   - Same rules as REST, applied in the endpoint, in this order: Host (loopback names or settings.host; no port or
     settings.port) → Origin if present must be exactly `http://{127.0.0.1|localhost}:{port}` → token. Any
     failure → `await websocket.close(code=1008)` without accept (client sees HTTP 403). Reuse the security.py
     helpers; no second copy of the rules.
   - Token transport: browsers cannot set headers on a WebSocket, and a query string lands in access logs. The
     client offers subprotocols `["coach.v1", "coach.token.<api_token>"]`. Server requires "coach.v1" and exactly
     one `coach.token.` entry equal to app.state.api_token (secrets.compare_digest), then
     `accept(subprotocol="coach.v1")` — never echo the token entry. Token never logged.
  Session binding (after accept)
   - One live socket per app (single user; the manager shares one VAD entry). app.state holds the live session id
     or None; check-and-set with no await between. Busy → error frame SESSION_BUSY, close 4409.
   - Build the loop through `app.state.voice_loop_factory(session_id, emit)` (default builds VoiceLoop from
     app.state db/model_manager/audio_store/settings/clock, reply=None) so tests inject a fake-registry manager.
   - `await loop.start()`. CoachError → error frame {code: exc.code, message: exc.message}, then close with
     NotFound 4404 · Conflict 4409 · ModelUnavailable 1013 · other 1011. Unexpected exception → INTERNAL, 1011.
     start() can fail after acquiring vad: `loop.close()` must still run (it releases whatever was acquired).
  Frames
   - ws_schemas.py: Pydantic v2 discriminated union on `t` — PttFrame {on:bool}, ModeFrame {handsfree:bool},
     TextFrame {text:str max 4000}, EndFrame; extra="forbid". AnalysisEvent {t:"analysis", job:int,
     progress:float 0–1} for the server side.
   - Receive loop on `websocket.receive()`: bytes → loop.on_audio (size checks stay in the loop: BAD_FRAME);
     text > 16 KiB, bad JSON or failed validation → error frame BAD_MESSAGE (never echo the content), socket stays
     open; ptt/mode/text → loop.on_ptt/on_mode/on_text; disconnect → exit.
   - Sender: one object with an asyncio.Lock that serialises `send_json(event.model_dump())` and `send_bytes`
     (T-022 pairs `audio` tag + binary under that lock). Sending after the client left is swallowed (debug log)
     and marks the socket gone; emit never raises into VoiceLoop.
  End
   - `{"t":"end"}`: `await loop.close()` first (in-flight turn lands), then the shared end helper (active →
     analyzing + enqueue analyze_session; same rollback as REST). Conflict/NotFound → error frame, close 4409/4404.
   - Then send AnalysisEvent at once and whenever payload.progress changes, polling runner.get via to_thread
     every 0.5 s; stop at status done (send progress 1.0) / failed / cancelled (error frame ANALYSIS_FAILED),
     then close 1000. Stop polling if a send fails (client gone). Client frames after end are ignored.
  Disconnect without end: finally → loop.close(), clear the live slot. Session stays "active" (reconnect allowed;
   ending is explicit via end frame or REST).
  Logging / privacy: session id, close codes, error codes, frame counts only. Never text, audio, token or headers.
Out of scope: conversation engine / coach / audio / metrics frames (T-022); token delivery to the UI (T-026);
             frontend; per-message rate limiting; reconnect resume of a partial utterance; auto-ending sessions
             on disconnect or idle timeout; barge-in; GET /audio; new migrations; any VoiceLoop behaviour change
             (if one is needed, stop and report).
Validity:    conftest temp data dir; settings via load_settings().model_copy(update=...); Starlette TestClient
             (base_url "http://127.0.0.1:8765") inside `with`; FakeVAD/fake ASR via a fake-registry ModelManager
             swapped in through voice_loop_factory; no models, no network, every wait bounded.
Verify:      `export PATH="$HOME/.local/bin:$PATH" UV_PYTHON="$HOME/.local/bin/python3.12"` then
             `timeout 180 uv run pytest -q -p no:cacheprovider` (324 + new green, 1 skipped) and `uv run ruff check .`;
             `pgrep -af pytest` empty afterwards. Tests cover: bad Host, bad Origin, missing token, wrong token,
             token without "coach.v1" → rejected (1008) and no loop built; good Origin + no Origin accepted, chosen
             subprotocol is "coach.v1"; first frame state listening; PTT + audio frames → transcribing, asr,
             thinking, listening; typed text → asr frame; bad JSON / unknown t / extra field → BAD_MESSAGE and the
             socket still works; second socket → SESSION_BUSY 4409; unknown session 4404; non-active session 4409;
             ModelUnavailable on start → error frame + 1013 and manager refcounts back to 0; end → turn row
             persisted, session "analyzing", job exists, analysis frames end at 1.0, close 1000; disconnect
             mid-turn → turn row + WAV exist, handles released, live slot cleared, session still "active"; REST
             security tests unchanged and green.
Depends on:  T-018, T-020     Risks: Starlette TestClient + asyncio task timing (keep waits bounded, no sleeps
             > 0.05 s); subprotocol token is an implementation choice under doc 11 (reviewer records it in doc 10
             §6 as-built); an analysis job holding the profile blocks live start with 1013 (expected in P1).
Done:        A test client completes connect → turn → end → analysis progress over the socket; T-022 plugs
             `reply` and audio frames into the same loop and sender.
```

### Brief — T-022 Conversation engine (walking skeleton milestone)
```
T-022 Conversation engine
What:        The coach replies. Per session: code-built Brief (profile + facts + plan stub) as a byte-stable system
             prefix, pre-warmed at start while a template greeting is spoken; per learner turn: coach row, Ollama
             stream → `coach` deltas → sentence chunker → pipelined TTS → `audio` tag + binary → `coach_done` →
             `metrics`. Plugs into VoiceLoop (reply + start/close hooks) and WsSender (atomic audio send).
Requirements: FR-020, NFR-004, AC-1 (measurement hooks only)   Decisions/ADRs: ADR-005, ADR-013, D-10, D-13
Docs to read: doc 08 §2 + §2.1 + §8; doc 10 §2, §6 (+ T-021 as-built), §8; doc 09 §2 `session`/`turn`;
             backend/app/voice/{loop,events,persist}.py; backend/app/api/ws.py (WsSender, factory);
             backend/app/main.py (_voice_loop_factory); backend/app/providers/{base,llm_ollama,tts_kokoro,fakes}.py;
             backend/app/models_mgr/{manager,registry}.py; backend/app/api/rest.py (profile JSON helpers);
             spikes/loop.py (ConversationState block truncation, prewarm_next_turn_if_reset) + spikes/s4_common.py
             (SYSTEM_PROMPT, GENERATION_OPTIONS) — reference only, never import spikes/ from backend/app;
             backend/tests/unit/{test_voice_loop,test_api_ws}.py (fake-registry manager, WS fixtures)
Workflow:    coach-implement, Agent mode; implementer = composer-2.5 (D-10); reviewer runs coach-verify +
             coach-docs-handoff. Implementer does not edit TASKS/STATUS/HANDOFF/DECISIONS/docs.
Files:       NEW backend/app/conversation/{__init__,engine,brief,plan,history,persist}.py; NEW backend/app/voice/chunker.py;
             backend/app/voice/{loop,events}.py; backend/app/api/ws.py; backend/app/main.py;
             backend/app/providers/{base,llm_ollama,tts_kokoro,fakes}.py (only the changes listed below);
             backend/app/core/config.py + config/app.yaml (`conversation` block only);
             NEW content/prompts/coach_conversation.yaml;
             NEW backend/tests/unit/test_conversation_{brief,history,chunker,engine}.py; backend/tests/unit/test_api_ws.py
Rules:
  Prompt file (content/prompts/coach_conversation.yaml, doc 08 §8)
   - `version: "conv.v1"`, `role:` = the S4 SYSTEM_PROMPT text verbatim (the evaluated persona; D-13 no live
     correction), `style:` one line (warm, contractions, no lists/emojis/markdown), `greeting:` template with
     `{name}` ("Hi {name}! …one open question") and `greeting_no_name:`. Loaded once, validated by a Pydantic model.
  Brief (brief.py, pure + one DB read; doc 08 §2.1)
   - `build_brief(profile, facts, plan, prompt) -> Brief{version, text, est_tokens}`. Lines in fixed order:
     ROLE, STYLE, LEVEL (level_estimate or self_level, else "intermediate"), LEARNER (display_name, interests,
     goals), FACTS (non-deleted profile_fact key: value, pinned first then id asc), PLAN (hidden steer line from
     plan.py). Empty sections are omitted. est_tokens = len(text)//4 `[E]`; if > `conversation.brief_token_cap`
     (500) drop facts from the end, then truncate interests/goals; ROLE/STYLE never cut.
   - No concept IDs, grammar terms or observation data in the Brief (topics only, doc 08 §2.1).
   - Built once per session and saved to `session.brief_json` {version, text, est_tokens}; if brief_json is
     already set (reconnect), reuse its text byte-for-byte. plan_json and model_info_json {llm, tts_voice,
     prompt_version} saved the same way. Never logged.
  Plan stub (plan.py, pure): `plan_stub(session.scenario, interests) -> {steer: str|None}`: scenario if set, else
   first interest, else None. No probes (P2).
  History (history.py, pure; ADR-013)
   - Messages = [system(brief.text)] + verbatim (user, assistant) pairs. Token estimate len//4. Before a turn, if
     history > `history_token_budget` (900) drop the oldest `truncate_block_turns` (6) pairs, repeating until under
     budget (block truncation keeps the prefix stable between drops; never a sliding window). Rolling summary is
     out of scope.
   - `rebuild_from_rows(turns)`: from DB rows in idx order, text_display not null; learner → user, coach →
     assistant (greeting = leading assistant message). Used on every engine start (handles reconnect).
  Engine (engine.py) — `ConversationEngine(session_id, *, session_factory, model_manager, settings, emit,
   emit_audio, clock)`; `emit: async (VoiceEvent)`, `emit_audio: async (AudioEvent, bytes) -> None`.
   - start(): load session/profile/facts/turns; build or reuse Brief; acquire `conversation_llm` and `tts_coach`
     (no use_profile; ModelUnavailable propagates); start a background pre-warm task: llm.prewarm([system],
     options=<turn options with num_predict=1>). If the session has no turns: insert greeting coach row (idx 0),
     emit coach delta + coach_done for it, speak it (same TTS path as a reply, state "speaking"); greeting
     failure (TTS) → TTS_FAILED error event, text kept, start still succeeds.
   - reply(turn: LearnerTurn): (1) await the pre-warm task if still running (bounded by first_token_timeout_s; a
     failed pre-warm is logged and ignored); (2) apply history truncation; if it dropped pairs, note
     prefix_reset=true; (3) insert coach row {speaker:"coach", idx = next, text_display NULL} — its idx is `n` in
     every coach/audio/metrics frame of this reply; (4) stream llm.chat(messages+user, stream=True, options);
     each non-empty delta → CoachEvent; deltas also feed the chunker; (5) a TTS consumer task takes chunks from an
     asyncio.Queue in order, synthesises (sanitised text), splits PCM into ≤48 000-byte pieces, sends each via
     emit_audio(AudioEvent{turn:n, sr}, piece); first piece → StateEvent "speaking"; (6) after the stream ends:
     flush chunker, await TTS consumer, emit CoachDoneEvent, UPDATE the coach row (text_display = full reply
     stripped, latency_json = metrics + {prefix_reset, prompt_eval_count, eval_count} when known), emit
     MetricsEvent, append the pair to history; (7) if the next turn would truncate, truncate now and start a
     background pre-warm of the new prefix (spikes prewarm_next_turn_if_reset).
   - Options (from config): temperature 0.7, num_predict 90, num_ctx from models.yaml runtime
     (4096), keep_alive "30m". Pre-warm and turns MUST use the same num_ctx (a different num_ctx makes Ollama
     reload the model and drops the cache).
   - Timeouts / errors (doc 10 §8): no first delta within first_token_timeout_s (20) or ProviderTimeout/
     ProviderUnavailable before the first delta → retry once; second failure → ErrorEvent LLM_FAILED, coach row
     kept with latency_json {error}, no history append. Failure after some text → keep partial text, error
     LLM_FAILED, coach_done still sent. Whole reply bounded by reply_timeout_s (60). TTS failure → ErrorEvent
     TTS_FAILED once per reply, captions/coach_done/metrics continue (text-only degrade; no Piper).
     CancelledError (VoiceLoop.close): best-effort shielded update of the coach row with partial text and
     {error:"cancelled"}, cancel the TTS task, re-raise. reply() never raises other exceptions.
   - close(): cancel pre-warm and any TTS task, release both handles in finally. Idempotent.
  Chunker (voice/chunker.py, pure): feed(delta) -> list[str]; flush() -> list[str]. A boundary is [.!?] (plus
   closing quotes/brackets) followed by whitespace; not after common abbreviations (Mr Mrs Ms Dr St e.g. i.e.
   etc. vs) or single capital letters. Emit at a boundary only once the pending chunk has ≥ min_chunk_words (6)
   `[E]` words (short sentences such as "Sure!" merge into the next one, per the D-04 caveat); force-split at the
   last comma/space past max_chunk_chars (220). sanitise_for_tts(text): drop markdown chars [*_#`], links,
   <think> blocks, emoji/non-BMP; collapse whitespace; empty after sanitise → skip.
  Metrics (all ms from LearnerTurn.utterance_end_monotonic, monotonic clock): asr_ms (new LearnerTurn field,
   null for typed), llm_first_ms (first delta), tts_first_ms (first audio piece sent — the AC-1 number, null if
   no audio), total_ms (last audio piece sent or coach_done). One INFO log line per turn with numbers only.
  Events (voice/events.py, Pydantic, added to the VoiceEvent union): CoachEvent {t:"coach", delta, turn},
   CoachDoneEvent {t:"coach_done", turn}, AudioEvent {t:"audio", turn, sr}, MetricsEvent {t:"metrics", turn,
   asr_ms|null, llm_first_ms|null, tts_first_ms|null, total_ms}.
  VoiceLoop (minimal changes): optional `on_start` / `on_close` async hooks. start(): after acquiring vad/asr and
   reset, `await on_start()` BEFORE emitting "listening" (state stays non-listening so frames are dropped during
   the greeting); if it raises, the error propagates as today (caller still calls close()). close(): `await
   on_close()` in the finally that releases handles. LearnerTurn gains `asr_ms: int | None`. Raise
   _CLOSE_TASK_WAIT_S to cover reply_timeout_s. No other behaviour change.
  WS / main: WsSender gains `send_tagged_bytes(payload, data)` that holds the lock across both sends (no frame may
   interleave between an `audio` tag and its binary). VoiceLoopFactory becomes `(session_id, emit, emit_audio)`;
   ws.py passes emit_audio → sender.send_tagged_bytes. main.py default factory builds ConversationEngine and
   passes reply=engine.reply, on_start=engine.start, on_close=engine.close.
  Providers (only these): `LLMProvider.prewarm(messages, *, options: LLMOptions | None = None)` — Ollama uses the
   given options (num_predict forced to 1) incl. num_ctx/keep_alive; Ollama stream records
   `last_stream_stats` {prompt_eval_count, prompt_eval_duration_ns, eval_count} from the done chunk; TTS providers
   expose `sample_rate: int` (Kokoro 24000, FakeTTS 24000) and the Protocol gains it; FakeLLM prewarm accepts
   options. No other provider changes.
  Config: config/app.yaml `conversation: {temperature: 0.7, num_predict: 90, keep_alive: "30m",
   history_token_budget: 900, truncate_block_turns: 6, brief_token_cap: 500, min_chunk_words: 6,
   max_chunk_chars: 220, first_token_timeout_s: 20, reply_timeout_s: 60, tts_speed: 1.0}` + typed model (all > 0).
   Voice stays models.yaml tts_default_voice.
  Single writer / privacy: conversation/ writes coach Turn rows and session brief/plan/model_info JSON only; no
   Observation/Dispute/ProfileFact/Profile writes. Logs: ids, idx, ms, token counts, error codes — never learner
   text, reply text, brief, facts or audio.
Out of scope: real planner and probe injection (P2); rolling history summary; LLM fallback model and Piper TTS
             fallback; coach audio files on disk; barge-in/AEC (P5); session.metrics_json aggregation (T-034
             computes p50 from turn.latency_json); frontend playback (T-028); changes to analysis/ or jobs/;
             new migrations.
Validity:    conftest temp data dir; settings via load_settings().model_copy(update=...); scripted fake LLM (deltas,
             delays ≤0.05 s, failure injection) and FakeTTS through a fake-registry ModelManager that adds
             conversation_llm + tts_coach to the test_voice_loop `_manager` pattern; no Ollama, no models, no
             network; every await bounded with asyncio.wait_for.
Verify:      `export PATH="$HOME/.local/bin:$PATH" UV_PYTHON="$HOME/.local/bin/python3.12"` then
             `timeout 180 uv run pytest -q -p no:cacheprovider` (340 + new green, 1 skipped) and `uv run ruff check .`;
             `pgrep -af pytest` empty afterwards. Tests cover: brief — fixed line order, identical bytes on rebuild
             and on reuse from brief_json, deleted facts excluded, pinned first, cap drops facts first, no concept
             IDs; history — block truncation drops 6 pairs and reports reset, rebuild from rows (greeting first,
             NULL text skipped); chunker — "Sure! That sounds great, tell me more." is one chunk, abbreviations and
             "3.5" not split, force-split at max chars, flush returns the tail, sanitise strips markdown/emoji/think;
             engine — greeting row idx 0 + audio on a fresh session and none on reconnect; prewarm called once at
             start with the turn num_ctx; reply awaits a running prewarm; frame order per reply: thinking → coach
             deltas → audio tag+binary (speaking on first piece) → coach_done → metrics; coach row idx/text/
             latency_json; metrics fields present and monotonic; LLM failure before first delta retried once then
             LLM_FAILED with row kept; partial-text failure keeps text; TTS failure → TTS_FAILED and text still
             completes; cancel during reply leaves row and releases handles; history truncation triggers background
             prewarm; WS — fresh session over the socket: greeting frames, then 3 turns (typed and PTT audio) each
             produce asr → coach* → audio(+binary) → coach_done → metrics → listening; `turn` rows alternate
             coach/learner with idx 0..6; no JSON frame arrives between an audio tag and its binary; end → analysis
             frames still work; existing T-020/T-021 tests green (default hooks None); static scan: conversation/
             constructs no Observation/Dispute/ProfileFact.
Depends on:  T-021     Risks: real p50 vs AC-1 (≤6 s) unknown until the owner smoke — metrics frame + latency_json
             are the instrument; server returns to "listening" while the client may still be playing audio
             (T-028 must hold capture until playback ends; headphones assumed); greeting TTS competes with pre-warm
             for CPU (doc 08 accepts this); min_chunk_words 6 is `[E]`.
Done:        A WS test client completes greeting + ≥3 turns with coach captions, tagged audio and metrics, coach
             rows persisted; main.py wires the real engine so the owner smoke (Ollama + Kokoro) can run.
```

### Brief — T-024 Analysis stages 4–6 (grammar detect, classify, confirm)
```
T-024 Grammar stages 4–6
What:        Replace the stub bodies of analyze_session stages "4","5","6" with the S3-adopted grammar path:
             LLM corrector (3 samples) → code diff into minimal edits → LLM picks error TYPE only → code
             confirms (≥2/3 votes + valid type + allow-list + ASR span confidence) and maps category → concept.
             Output is checkpointed findings; nothing is written to observation (T-025 persists).
Requirements: FR-030, NFR-006, NFR-007     Decisions/ADRs: ADR-002, ADR-004, ADR-005, ADR-013, D-13,
             DECISIONS 2026-11-13 (T-024 planning: coarse concept map, spelling variants, num_ctx, degrade)
Docs to read: doc 08 §3 items 5–6, §4 rows 4–6 + §4.1, §8; doc 05 §2 (P1 mapping note) + §3.1;
             spikes/gec_diff.py, spikes/run_gec_eval.py (CORRECTOR_SYSTEM, CLASSIFIER_V2_*, build_*_prompt,
             corrector/type schemas, sample_specs_for_model, _classify_edits_v2, make_ollama_llm_fn),
             spikes/gec_metrics.py tier_from_samples(vote_by="pair") — port sources only, never import spikes
             from backend/app; backend/app/jobs/analyze.py; backend/app/analysis/{pipeline,divergence}.py;
             backend/app/providers/{base,llm_ollama,fakes}.py; backend/app/learner/concepts.py;
             evals/gec_taxonomy.json; config/models.yaml (conversation_llm/analysis_llm runtime)
Workflow:    coach-implement, Agent mode; implementer = composer-2.5 (D-10); reviewer runs coach-verify +
             coach-docs-handoff. Implementer does not edit TASKS/STATUS/HANDOFF/DECISIONS/docs.
Files:       NEW backend/app/analysis/gec_diff.py (pure port); NEW backend/app/analysis/grammar.py (stages 4–6);
             NEW content/prompts/gec.yaml; NEW content/concepts/grammar_map.yaml;
             content/concepts/index.yaml (+6 concepts below); backend/app/jobs/analyze.py; backend/app/main.py;
             backend/app/core/config.py + config/app.yaml (`grammar` block only);
             NEW backend/tests/unit/test_gec_diff.py, test_grammar_stages.py; update existing tests only where
             stages 4–6 stopped being stubs.
Rules:
  Port (analysis/gec_diff.py, pure)
   - Copy derive_edits (difflib on whitespace tokens, _merge_ops, M/R/U op, zero-width M anchor), DiffEdit,
     is_style_change, DIALECT_ACCEPTABLE_PHRASES + edit_overlaps_allowlist (word-boundary regex, T-007e fix),
     canonical_edit_key, ERROR_TYPE_IDS, category_id_from_op_type, and pair voting from tier_from_samples.
     GEC_CATEGORY_IDS = the 14 keys of evals/gec_taxonomy.json as a constant.
   - Add: US/UK spelling-variant style drop. An R edit of one token → one token is style when the two words
     are equal after case-folding and one of: our↔or, ise↔ize, yse↔yze, isation↔ization, tre↔ter, ogue↔og,
     doubled l before -ed/-ing/-er (travelled↔traveled), or the pair is in {grey/gray, programme/program,
     cheque/check, tyre/tire, practise/practice, licence/license, defence/defense, aluminium/aluminum}.
  Prompt file (content/prompts/gec.yaml, doc 08 §8)
   - version "gec.v1", corrector_system = spikes CORRECTOR_SYSTEM verbatim, classifier_fewshot and
     classifier_system = CLASSIFIER_V2_FEWSHOT / CLASSIFIER_V2_SYSTEM verbatim. Loaded once, Pydantic-validated.
   - Build each call as ONE user message whose text is byte-identical to spikes build_corrector_prompt /
     build_classifier_v2_prompt output (that is what S3 measured). No system message.
  LLM calls
   - analysis_llm via ModelManager: remember previous profile from health(), use_profile("analysis"),
     acquire("analysis_llm"), release + restore profile in finally (same pattern as stage 2). Stages 4 and 5
     each acquire once.
   - chat(schema=…, stream=False, options=LLMOptions(temperature, seed, num_predict=grammar.num_predict (512),
     num_ctx = conversation_llm runtime num_ctx from models.yaml (4096), keep_alive = conversation.keep_alive)).
     Same num_ctx as live turns, else Ollama reloads the shared model (ADR-013). think:false is already set by
     the provider.
   - Corrector schema {"corrected": string} (required). Type schema {"type": enum ERROR_TYPE_IDS,
     "confidence": number, "why": string}, required type+confidence. Parse with Pydantic; invalid JSON / schema
     / empty corrected → that sample is invalid (counted). Classifier invalid → retry once → drop the edit.
   - ProviderTimeout → retry the call once. ModelUnavailable / ProviderUnavailable at acquire → the stage
     records gec "skipped", skip_reason "llm_unavailable"; stages 5–6 then produce empty results with the same
     reason; the job still succeeds. After `max_consecutive_failures` (3) sentences in a row fail on provider
     errors, stop calling the LLM; remaining sentences get skip_reason "llm_unavailable".
  Stage 4 — corrector + diff
   - Inputs: learner turns from stage 1 (turn_id, idx, tokens) and stage 3 (kept_candidates, reduced_confidence)
     from ctx.payload (resume-safe), plus turn.text_display, words_json and asr_info_json read from the DB.
   - Clean text: drop whitespace tokens of text_display whose normalize() is a filler (FILLER_TOKENS, incl.
     attached punctuation, e.g. "Um,"). Split into sentences at [.!?] + whitespace. Skip a sentence with
     < min_words (3) words ("too_short") or > max_words (60) ("too_long"); count skips by reason.
   - Samples: temperatures from models.yaml analysis_llm.runtime.temperature ([0.0, 0.5, 0.5]); seeds from
     app.yaml grammar.seeds ([42, 43, 44]); lengths must match (config validation).
   - Per valid sample: corrected == sentence → no edits; else derive_edits, drop style edits (incl. spelling
     variants), count drops. Vote by canonical (original, replacement) pair across samples; votes = number of
     samples containing it. Keep, per voted edit, the corrected sentence and DiffEdit of the FIRST sample that
     produced it (op and span come from that diff — fixes the spike fallback to op "R").
   - Checkpoint: per sentence {turn_id, idx, sent_idx, char_offset, text, skip_reason|null, n_valid_samples,
     edits:[{start,end,original,replacement,op,votes,corrected}]}; totals {sentences, skipped_by_reason,
     llm_calls, invalid_samples, style_dropped, llm_ms}; gec "ok"|"skipped"; skip_reason; model; prompt_version.
  Stage 5 — type classifier
   - One classifier call (temperature 0, no seed) per voted edit, any vote count. type → category_id via
     category_id_from_op_type(op, type, GEC_CATEGORY_IDS). Checkpoint per edit {…, type, category_id,
     classifier_conf} or dropped with reason "classifier_invalid"; totals.
  Stage 6 — confirm + concept (no models)
   - confirmed iff ALL: votes ≥ min_votes (2) of 3 → "samples_2of3"; valid type → "classifier_valid";
     not edit_overlaps_allowlist → "allowlist_clear"; ASR rule passes → "asr_conf_ok" | "typed_input".
     Otherwise suspected, with demoted_by listing each failed rule ("votes", "allowlist", "low_asr_conf",
     "reduced_confidence"). Edits with votes 1 are suspected (not dropped).
   - ASR rule (doc 05 §3.1 (d), doc 08 §3 fallback). Typed turn (asr_info_json.source == "typed") → passes.
     Else span_conf = mean of numeric conf of words_json entries for the edit's tokens (M edit: the tokens
     either side of the anchor). Align filler-stripped words_json to filler-stripped display tokens by index;
     count mismatch → span_conf null. If span_conf known and < span_conf_min (0.7 `[E]`) → fail
     "low_asr_conf". If the turn is reduced_confidence (ASR-B skipped) → pass only when span_conf is known and
     ≥ span_conf_min, else fail "reduced_confidence". span_conf null on a normal turn → pass.
   - divergence_support: true if the edit's display tokens map (normalize() per token, concatenation must
     equal stage-1 tokens, else null) onto a stage-3 kept candidate [ref_start, ref_end) (empty ranges:
     adjacent counts); false otherwise. Recorded only; never changes the tier.
   - concept_id from content/concepts/grammar_map.yaml (map below). confidence = votes / n_samples `[E]`.
   - Checkpoint findings [{turn_id, idx, sent_idx, start, end (turn-text char offsets), original,
     replacement, op, type, category_id, concept_id, tier, confirmed_by[], demoted_by[], votes, confidence,
     classifier_conf, span_conf|null, divergence_support|null}] + totals by tier and category_id.
     confirmed_by is the doc 09 §6 evidence T-019 requires for status "confirmed".
  Concept map (content/concepts/grammar_map.yaml, version "gmap.v1"; loaded + validated at startup:
   every GEC_CATEGORY_ID mapped exactly once, every target exists in the concept seed → else ConfigError)
   R:VERB:TENSE→gram.verb.tense · R:VERB:SVA→gram.verb.sv_agreement · R:VERB:FORM, M:VERB→gram.verb.form ·
   M:DET, U:DET, R:DET→gram.noun.articles · R:PREP, M:PREP, U:PREP→gram.prep.general ·
   R:NOUN:NUM→gram.noun.plural_countable · R:WO→gram.order.general · R:ADJ/ADV→gram.adj.form ·
   R:OTHER→gram.other.general. New seed concepts (index.yaml, level null): gram.verb.tense "Verb tense
   (general)", gram.verb.form "Verb forms and auxiliaries", gram.prep.general "Prepositions (general)",
   gram.order.general "Word order (general)", gram.adj.form "Adjective and adverb forms",
   gram.other.general "Other grammar".
  Config: config/app.yaml `grammar: {seeds: [42, 43, 44], min_votes: 2, num_predict: 512, min_words: 3,
   max_words: 60, span_conf_min: 0.7, max_consecutive_failures: 3}` + typed model (span_conf_min in [0,1],
   ints > 0, min_words < max_words, min_votes ≤ len(seeds)); `[E]` comment on span_conf_min.
  Handler: AnalyzeDeps gains the loaded gec prompt, grammar map, grammar settings, num_ctx and keep_alive
   (main.py binds them). Stage order and JobContext unchanged. Progress: inside stages 4 and 5 call
   ctx.progress per sentence, interpolated between that stage's start and end fraction. Check
   is_cancelled()/is_stopping() between sentences; if set, return without checkpointing the stage.
   Stages 7, 8, 10, 11 still checkpoint {}.
  Single writer / privacy: no Observation/Dispute/ProfileFact construction; no DB writes at all in stages 4–6.
   Sentence text, corrections and words stay in the job payload (data dir only). Logs: ids, counts, ms,
   skip reasons, category ids — never sentence text, edits or LLM output.
Out of scope: persisting observations, recurrence promotion and Review (T-025); findings from divergence-only
             candidates (errors ASR-A repaired that only ASR-B shows — open gap, DECISIONS 2026-11-13);
             running GEC on ASR-B text; gold-set eval runner and live timing (T-033); intra-stage resume
             (a crash re-runs the whole stage); fewer samples / idle-time scheduling for NFR-006; new migrations;
             JobContext or runner changes.
Validity:    conftest temp data dir; settings via load_settings().model_copy(update=...); a scripted fake LLM
             that answers by prompt kind (corrector vs classifier) and sample seed, through a fake-registry
             ModelManager with analysis_llm (test_job_runner / test_voice_loop pattern); no Ollama, no models,
             no network; every await bounded.
Verify:      `export PATH="$HOME/.local/bin:$PATH" UV_PYTHON="$HOME/.local/bin/python3.12"` then
             `timeout 180 uv run pytest -q -p no:cacheprovider` (368 + new green, 1 skipped) and
             `uv run ruff check .`; `pgrep -af pytest` empty afterwards. Tests cover: port parity — for every
             evals/gold_gec.jsonl row, backend derive_edits(text, corrected) equals spikes derive_edits (import
             spikes only in tests); prompt text equals spikes build_corrector_prompt / build_classifier_v2_prompt;
             style + spelling-variant drops (colour→color, organise→organize, gray→grey dropped; go→went kept);
             allow-list overlap demotes "different to" but not a bare "to"; voting 2/3 → confirmed, 1/3 →
             suspected with demoted_by ["votes"]; op/span taken from the producing sample; classifier invalid
             twice → edit dropped; unknown type impossible (enum) but category fallback R:OTHER covered;
             corrector timeout retried once; acquire ModelUnavailable → gec skipped, job done, no findings;
             3 consecutive provider failures stop LLM calls; fillers removed before the corrector sees text;
             too_short / too_long skips; low span conf demotes; reduced_confidence turn with unknown conf →
             suspected; typed turn → "typed_input" confirmed; divergence_support true/false/null; grammar_map
             loader rejects a missing category and an unknown concept; concept seed sync adds the 6 concepts;
             LLMOptions.num_ctx == conversation num_ctx; resume skips a done stage 4 (corrector not called again);
             static scan: analysis/ and jobs/ construct no Observation/Dispute/ProfileFact.
Depends on:  T-023     Risks: NFR-006 — S3 measured ≈8.3 s/sentence with 3 samples `[M]`, so a 10-min session
             (~60 sentences) ≈ 8–10 min before classifier calls; T-033 measures it on the owner set. span
             0.7 floor and confidence = votes/3 are `[E]`. Parakeet may give NaN confs (then the ASR rule passes
             on normal turns). ASR-A repairs of learner grammar are invisible to this path (open gap).
Done:        analyze_session stage "6" checkpoint has findings with tier, category_id, concept_id and
             confirmed_by; T-025 can persist them through the Learner service unchanged.
```

### Brief — T-025 Analysis stages 7–8, 10–11 (fluency, vocab basic, persist, Review)
```
T-025 Fluency, vocabulary, persistence, Review
What:        Replace the stub stages "7","8","10","11" of analyze_session: deterministic fluency metrics and
             basic vocabulary capture; persist stage-6 findings as observations through the Learner service
             (+ recurrence promotion); build and store the Review, set session status "analyzed". Add
             GET /api/audio/{turn_id} so Review can play the learner's own sentence.
Requirements: FR-023, FR-025, FR-026, FR-031, FR-032 (basic), FR-035, AC-2, AC-3, NFR-006
Decisions/ADRs: ADR-002, ADR-004, ADR-005, ADR-007, ADR-009, D-13, DECISIONS 2026-11-13 (T-024 and T-025 planning)
Docs to read: doc 05 §3 + §3.1, §4, §9, §10 (plan disclosure); doc 08 §4 rows 7–11 + as-built notes; doc 09 §2
             observation/review/session, §6; doc 10 §3 (LearnerService) + §5 (review, audio rows) + T-018 note;
             doc 06 §3 item 5 (Review screen).
Code to read: backend/app/jobs/analyze.py; backend/app/analysis/{pipeline,grammar,gec_diff}.py (stage-1 row,
             stage-4 sentence record, stage-6 finding, apply_diff_edits); backend/app/learner/{service,schemas}.py;
             backend/app/api/{rest,schemas,security}.py; backend/app/main.py; backend/app/core/config.py;
             backend/app/providers/{base,llm_ollama,fakes}.py; backend/tests/unit/test_grammar_stages.py and
             test_job_runner.py (fake LLM + fake registry pattern); single-writer static test.
Workflow:    coach-implement, Agent mode; implementer = composer-2.5 (D-10); reviewer runs coach-verify +
             coach-docs-handoff. Implementer does not edit TASKS/STATUS/HANDOFF/DECISIONS/docs or the two
             content files below (read them; report problems instead).
Files:       NEW backend/app/analysis/{fluency,vocab,persist,review}.py; backend/app/jobs/analyze.py;
             backend/app/learner/{service,schemas}.py; backend/app/api/{rest,schemas}.py; backend/app/main.py;
             backend/app/core/config.py + config/app.yaml (`fluency`, `review` blocks only);
             READ-ONLY content/review/categories.yaml (rcat.v1), content/prompts/review.yaml (review.v1);
             NEW tests backend/tests/unit/test_{fluency,vocab,persist_observations,promotion,review_builder}.py,
             test_audio_route.py; update existing tests only where stages 7–11 stopped being stubs.
Rules:
  Stage 7 — fluency (analysis/fluency.py, pure, no models)
   - Input: learner turns' words_json (ASR-A [{w,start_ms,end_ms,conf}]) read from stage 1 rows; stage-1
     filler_count and tokens. Typed turns (no words_json) and turns whose words lack numeric start/end are
     excluded from timing metrics and counted as `untimed_turns`; their tokens still count for words/MTLD.
   - Per timed turn: span = last.end − first.start; pause = gap between consecutive words ≥ pause_min_ms
     (250 `[E]`); run = maximal word sequence without such a pause. Filler words (FILLER_TOKENS after
     normalize) are not counted as words but do not break runs.
   - Session metrics (round to 1 decimal; null when the denominator is 0): words (non-filler tokens, all
     learner turns), timed_words, speaking_ms, speech_rate_wpm = timed_words / speaking min,
     articulation_rate_wpm = timed_words / (speaking − pause time) min, pauses_per_min, mean_pause_ms,
     long_pauses (≥ long_pause_ms 1000 `[E]`), mean_length_of_run (non-filler words per run), longest_run,
     fillers_per_100w (stage-1 filler_count total), repetitions_per_100w (same normalized non-filler token
     immediately repeated, e.g. "I I"), mtld (bidirectional MTLD, factor 0.72, on all non-filler tokens; null
     if < mtld_min_tokens 50), untimed_turns, learner_turns.
   - Checkpoint {"metrics": {...}, "version": "flu.v1"}. No observations from fluency in P1.
  Stage 8 — vocabulary basic (analysis/vocab.py, code only, no LLM in P1)
   - Tokens = stage-1 tokens. A small STOPWORDS frozenset (≈150 common function words) lives in the module.
   - distinct_words; new_words: distinct alphabetic tokens, length ≥ 4, not stopwords, never seen in any
     learner turn of an earlier session with status "analyzed" (read-only DB query, normalize() the earlier
     text_display); cap new_words_max (20) in first-use order, each {word, turn_id}. If there is no earlier
     analyzed session → new_words [] and first_session true.
   - overused: non-stopword tokens (len ≥ 3) used ≥ max(5, 3 % of words) times; top 5 {word, count}.
   - gaps: case-insensitive match on text_display of: "how do you say", "how to say", "what do you call",
     "what's the word", "what is the word", "i don't know the word", "i forgot the word"; each {turn_id, phrase}.
   - Checkpoint {distinct_words, new_words, first_session, overused, gaps, version "voc.v1"}. No observations.
  Stage 10 — persist observations (analysis/persist.py → LearnerService only)
   - AnalyzeDeps gains `learner: LearnerService` (main.py passes app.state.learner). No ORM Observation
     construction outside backend/app/learner/ (static test must still pass).
   - One NewObservation per stage-6 finding (both tiers): concept_id; kind "error"; context "baseline" if
     session.mode == "baseline" else "conversation"; scaffold "S0"; status = tier; confidence = finding
     confidence; session_id, turn_id; span_start/span_end = finding start/end (text_display offsets);
     original_text = the stage-4 sentence; corrected_text = apply_diff_edits(sentence, [that one edit])
     (edit located in the stage-4 sentence record by turn_id, sent_idx, original, replacement, op);
     explanation null; detector "gec.corrector_vote"; prompt_version + model_name from stage 4;
     detail = {confirmed_by, demoted_by, category_id, type, op, original, replacement, votes, n_samples,
     classifier_conf, span_conf, divergence_support, sent_idx, gmap_version}.
   - Idempotent: new read-only LearnerService.session_observation_ids(session_id, detector) → if any exist,
     do not insert again (crash between commit and checkpoint); reuse those ids.
   - Then LearnerService.promote_or_demote(session_id) → PromotionResult {promoted_ids}. Rules (doc 05 §3.1,
     DECISIONS 2026-11-13 T-025): window = this session + the 2 most recent other sessions with status
     "analyzed" (by started_at); eligible = kind "error", status "suspected", detail.demoted_by == ["votes"]
     only (ASR, allow-list and reduced-confidence demotions never promote); group by detail.category_id; a
     group with eligible observations in ≥ 2 distinct turn_ids is promoted: status "confirmed",
     detail.confirmed_by = ["recurrence"], detail.recurrence = {category_id, turn_ids, session_ids},
     detail.history += {ts, from "suspected", to "confirmed", by "recurrence"}. Demotion is a no-op in P1.
     All in one transaction inside learner/service.py. Re-running is a no-op.
   - Checkpoint {observation_ids, inserted (bool), confirmed, suspected, promoted_ids}.
   - gec skipped or no findings → nothing inserted, promotion still runs. A group is promoted only if it
     contains ≥ 1 eligible observation of THIS session.
  Stage 11 — Review (analysis/review.py)
   - Load content/review/categories.yaml once at startup (Pydantic; every GEC_CATEGORY_ID exactly once,
     impact/learnability in (0, 1] → else ConfigError) and content/prompts/review.yaml (version + summary_user
     containing "{facts_json}").
   - Read this session's observations from the DB (status after promotion; read-only). Focus candidates =
     confirmed error observations grouped by detail.category_id. priority = freq_norm × impact × learnability ×
     recurrence_boost × stage_fit; freq_norm = count / max count in this session; recurrence_boost = 1 + 0.25 ×
     min(4, other analyzed sessions within 14 days before this session's started_at that have ≥ 1 confirmed
     observation of the category); stage_fit = 1.0 (concept levels are null in P1). Sort by priority desc, count
     desc, category_id. Top 3 → focus; rest → also_noticed. Suspected and disputed are never shown as text;
     only suspected_count.
   - Focus item: {rank, category_id, concept_id, concept_title, label, why (from categories.yaml), count,
     priority, examples ≤ 2 (confidence desc, then turn idx): {observation_id, turn_id, turn_idx, turn_text
     (text_display), start, end, sentence (original_text), corrected (corrected_text), original, replacement,
     audio (turn.audio_path is not null)}}.
   - positives (≥ 1 always): clean_sentences (stage-4 sentences checked with zero findings, if gec ran and
     > 0), longest_run (if ≥ 5), new_words count (if > 0), fluency metrics better than baseline by ≥ 10 %
     (speech_rate_wpm, mean_length_of_run up; fillers_per_100w, pauses_per_min down), categories confirmed in
     the previous analyzed session but absent now (only if words ≥ 100); fallback {kind "words", value words}.
     Each {kind, value, text} with text built by code.
   - fluency: {this: stage-7 metrics, baseline: per-metric median over the last ≤ 5 earlier analyzed sessions'
     session.metrics_json.fluency (null if none), baseline_sessions: n}.
   - vocab: stage-8 result. recommended: {concept_id, concept_title, reason "Most frequent confirmed pattern
     today"} from focus 1, else null. plan_disclosure: session.plan_json.steer or null.
   - notices (codes): "grammar_skipped" (stage-4 gec skipped), "grammar_partial", "reduced_precision" (any
     stage-3 turn reduced_confidence), "no_learner_speech" (0 learner turns).
   - summary: one analysis_llm call (same acquire/profile/restore pattern and LLMOptions as stage 4:
     num_ctx = conversation num_ctx, keep_alive, temperature review.temperature 0.3, seed review.seed 7,
     num_predict 200) with schema {"summary": string} and the prompt from review.yaml where facts_json =
     compact JSON of {words, minutes, positives texts, focus labels+counts, new_words count}. Validator: non-
     empty, ≤ 400 chars, ≤ 3 sentences, every digit sequence in the text appears in facts_json, no '"'
     character. Fail → retry once (seed+1) → template. ModelUnavailable/ProviderUnavailable/timeout →
     template, no retry loop. summary = {text, source "llm"|"template"}. Skip the LLM when 0 learner turns.
   - content_json = {version "review.v1", session {id, mode, started_at, ended_at, duration_ms, learner_turns,
     words}, notices, summary, focus, also_noticed, suspected_count, positives, fluency, vocab, recommended,
     plan_disclosure, categories_version, model_name|null}.
   - One DB transaction (helper in analysis/review.py, not api/): upsert review row by session_id
     (content_json, generated_at, prompt_version "review.v1", model_name); session.metrics_json =
     {"fluency": stage-7 metrics, "vocab": {distinct_words, new_words: count}}; session.status = "analyzed".
     Re-running replaces the same row (resume-safe). Checkpoint {review: "ok", summary_source, focus: n}.
   - Logs: ids, counts, ms, summary_source — never sentence text, words or LLM output.
  REST
   - GET /api/audio/{turn_id}: same Host/Origin/token middleware; learner turn with audio_path → FileResponse
     (audio/wav, Starlette Range support); path resolved under data_dir and must stay inside data_dir/audio
     (resolve() + is_relative_to) else 404; missing row/file/coach turn → 404 NOT_FOUND. Never logs the path.
   - GET /sessions/{id}/review unchanged except it now returns real content (ReviewResponse.content).
  Config: config/app.yaml `fluency: {pause_min_ms: 250, long_pause_ms: 1000, mtld_min_tokens: 50}` (`[E]`
   comment) and `review: {temperature: 0.3, seed: 7, num_predict: 200, new_words_max: 20}`; typed models with
   ints > 0, pause_min_ms < long_pause_ms, temperature in [0, 1].
  Handler: stage order unchanged; ctx.progress after each stage as today; cancel/stop checks between stages.
Out of scope: divergence-only findings (stay supporting evidence, DECISIONS 2026-11-13); flu/vocab/gap
             observations and lexicon_item (P4); vocab LLM check and L1-insertion detection; detector-weight
             lowering after ≥ 3 disputes (T-033/P2); mastery fold (P2); session status "failed" when the job
             fails (runner untouched — T-029 reads /jobs/{id}); WS progress changes; UI (T-029); new migrations;
             editing content files.
Validity:    conftest temp data dir; settings via load_settings().model_copy(update=...); fake LLM that answers
             the review prompt (scripted valid / invalid / unavailable); fake-registry ModelManager; no Ollama,
             no models, no network; every await bounded.
Verify:      `export PATH="$HOME/.local/bin:$PATH" UV_PYTHON="$HOME/.local/bin/python3.12"` then
             `timeout 180 uv run pytest -q -p no:cacheprovider` (401 + new green, 1 skipped) and
             `uv run ruff check .`; `pgrep -af pytest` empty afterwards. Tests cover: fluency on synthetic word
             times (rate, articulation, pauses, runs, fillers don't break runs, repetition, MTLD known value,
             MTLD null < 50, typed/untimed turns); vocab new_words vs an earlier analyzed session, first_session,
             stopwords, overused threshold, gap phrases; persist: both tiers inserted with confirmed_by detail,
             corrected_text has exactly one edit applied, baseline context, idempotent re-run inserts nothing;
             promotion: votes-only suspected in 2 turns → confirmed with recurrence detail + history, 1 turn →
             unchanged, low_asr_conf / allowlist demotions never promote, window excludes a 4th-oldest session,
             re-run no-op; review: priority order incl. impact/learnability and recurrence_boost, top-3 cut,
             suspected never in focus, examples ≤ 2, positives never empty, baseline median, notices, summary
             llm ok / invalid twice → template / number not in facts → rejected / unavailable → template,
             review row upserted + session analyzed + metrics_json written, resume re-run keeps one row;
             categories loader rejects a missing category; audio route 200 with Range, 404 for coach turn /
             missing file / path outside data_dir, 401 without token; full job end-to-end with fakes reaches
             status "analyzed" and GET review returns focus; single-writer static test still green.
Depends on:  T-024, T-019     Risks: NFR-006 (one more LLM call; small); fluency thresholds `[E]`; ASR-A word
             times from Parakeet may be coarse → pause metrics noisy (trend only, never a flag);
             categories.yaml text is agent-written (owner review pending); session stuck "analyzing" if the
             job fails permanently.
Done:        A finished analyze_session job leaves observations (via Learner service), a Review row whose
             content has ≤ 3 evidence-cited focus points + positives + fluency + vocab, session "analyzed",
             and the learner audio for each example is fetchable.
```

### Brief — T-035 Data ownership backend (export, delete, retention)
```
T-035 Data ownership backend
What:        Replace the three 501 scaffolds: GET /api/export (zip of JSON + learner audio), DELETE /api/sessions/{id}
             (session + its evidence + audio + its job rows), DELETE /api/data (typed confirm; wipe all personal
             rows + audio + exports). Add an audio retention sweep (`audio_retention_days`). No UI (T-030).
Requirements: FR-081, AC-7, NFR-001     Decisions/ADRs: ADR-002, D-10; doc 09 §3 retention + §5; doc 11 §2
Docs to read: doc 09 §2–3 + §5; doc 11 §2; doc 10 §5 T-018 as-built; backend/app/api/{rest,schemas,security}.py;
             backend/app/learner/service.py (delete_fact tombstone); backend/app/jobs/runner.py (start/stop);
             backend/app/main.py lifespan; backend/app/storage/{db,audio_store,models}.py;
             backend/tests/unit/test_api_rest.py (client/token helpers, scaffold test to replace)
Workflow:    coach-implement, Agent mode; implementer = composer-2.5 (D-10); reviewer runs coach-verify +
             coach-docs-handoff. Implementer does not edit TASKS/STATUS/HANDOFF/DECISIONS/docs.
Files:       NEW backend/app/storage/{export,retention}.py; backend/app/learner/service.py (new delete methods
             only); backend/app/api/{rest,schemas}.py; backend/app/main.py (startup sweep, post-analysis sweep);
             backend/app/core/config.py + config/app.yaml (`audio_retention_days` only);
             NEW backend/tests/unit/test_data_ownership.py; test_api_rest.py (drop the 501 test only)
Rules:
  Export — GET /api/export → 200 application/zip (FileResponse), built in asyncio.to_thread
   - Zip at <data_dir>/exports/english_coach_export_<UTC yyyymmddThhmmssZ>.zip; delete older export zips in
     exports/ first (only one personal copy kept). Members: `data.json` + `audio/<session_id>/<file>` for every
     learner turn whose audio_path resolves to an existing file under <data_dir>/audio (reuse the rest.py
     escape check; missing file → skipped, counted). ZIP_STORED for audio, DEFLATED for data.json.
   - data.json = {format:"english_coach.export.v1", exported_at, profile (all columns, *_json parsed),
     profile_facts (deleted=0 ONLY; tombstoned keys never exported), sessions:[{session columns (json parsed),
     turns:[...], observations:[... incl. detail parsed], disputes:[...], review: content parsed|null}],
     audio_files_missing:int}. Not exported: job, concept, model_asset, app_setting, alembic_version.
   - Read-only (reads outside learner/ are allowed). Logs: counts + byte size only.
  Session delete — DELETE /api/sessions/{id} → 204
   - Unknown → 404. 409 Conflict if status "active", or app.state.live_ws_session_id == id, or a job of type
     analyze_session with payload.session_id == id is queued/running. Status "analyzing" with no live job
     (permanently failed job) IS deletable — otherwise it is stuck forever.
   - One transaction: LearnerService.delete_session_evidence(session_id) -> int (new; deletes dispute rows then
     observation rows where observation.session_id == id — observation has no FK cascade); delete job rows of
     type analyze_session whose payload.session_id == id (payload holds transcript snippets); delete the session
     row (turn + review cascade via FK; PRAGMA foreign_keys is on). Keep turn_fts consistent if the table exists
     (external-content FTS5: issue the 'delete' command for each turn row before deleting it, or rebuild).
   - After commit: shutil.rmtree(<data_dir>/audio/<id>) if it exists (path must stay under data_dir).
  Delete all — DELETE /api/data {"confirm":"DELETE"} → 204 (existing 422 validation stays)
   - 409 if a live WS session is open. Else: await job_runner.stop(); one transaction deleting all rows of
     dispute, observation, review, turn, session, job, profile_fact, profile, app_setting (+ turn_fts 'delete-all'
     if present) — personal-row deletes for observation/dispute/profile_fact go through a new
     LearnerService.delete_all_personal(); keep concept, model_asset, alembic_version. Then `VACUUM` (outside the
     transaction) so deleted content leaves the file; rmtree contents of <data_dir>/audio and <data_dir>/exports
     (keep the dirs); finally restart the runner (start() again, or a fresh JobRunner with the same handlers
     re-registered and app.state.job_runner replaced — choose and test). Runner restarts even if a step fails.
   - This replaces the "wipe DB file + re-migrate" wording in the task row: same effect without closing the live
     engine / WAL file.
  Retention — config `audio_retention_days: int | null` in app.yaml (default 90; 0 = delete after analysis;
   null = forever; ge=0)
   - storage/retention.py `sweep_audio(session_factory, data_dir, days, now) -> int`: for sessions with status
     "analyzed" and ended_at ≤ now − days (days=0 → every analyzed session), delete each learner turn's audio file
     (under data_dir only) and set turn.audio_path = NULL; remove the empty audio/<sid> dir. Idempotent. Never
     touches active/analyzing sessions, observations or metrics. days null → no-op.
   - Run once at startup (after migrations, in to_thread) and after each successful analyze_session job (wrap the
     handler in main; sweep failure logs and never fails the job). GET /api/audio for a NULL path stays 404.
  Single writer: observation/dispute/profile_fact deletes live in learner/service.py only; extend the static
   single-writer scan with `delete(Observation`, `delete(Dispute`, `delete(ProfileFact`.
  Privacy/logging: ids, counts, sizes only. Never fact values, transcript text, file names of exports in logs.
Out of scope: UI (T-030); retention setting in profile/settings UI; `scripts/backup`; opus; new migrations;
             deleting coach audio (none stored); log-file wiping.
Validity:    conftest temp data dir only; settings via load_settings().model_copy(update=...); TestClient as in
             T-018; no models, no network; every wait bounded.
Verify:      `export PATH="$HOME/.local/bin:$PATH" UV_PYTHON="$HOME/.local/bin/python3.12"` then
             `timeout 180 uv run pytest -q -p no:cacheprovider` (436 + new green, 1 skipped) and
             `uv run ruff check .`; `pgrep -af pytest` empty. Tests cover: export zip has data.json with
             format/profile/sessions/turns/observations/review, tombstoned fact absent, live fact present, audio
             member bytes equal the WAV, missing file counted, older export removed; session delete removes turns,
             review, observations, disputes, its analyze job row and audio dir, leaves another session intact;
             404; 409 active / live WS / queued job; stuck "analyzing" without live job deletable; delete-all wipes
             personal tables + audio + exports, keeps concepts, runner works afterwards (enqueue → done), 409 with
             live WS, 422 wrong confirm; retention: days=0 clears analyzed audio + nulls audio_path, days=90 keeps
             recent, null no-op, active session untouched; single-writer scan incl. deletes.
Depends on:  T-018, T-019, T-025     Risks: large exports block a worker thread (owner data small in P1);
             VACUUM needs free disk ≈ DB size; WAL may hold old pages until checkpoint (VACUUM rewrites).
Done:        Export, per-session delete and delete-all work end-to-end from tests; AC-7 data part testable.
```

### Brief — T-026 Frontend scaffold (static export, FastAPI serve, token, API client)
```
T-026 Frontend scaffold
What:        A Next.js static export in frontend/ that FastAPI serves on the same loopback port, with the per-launch
             token injected into HTML, and a typed REST client. One home page proves the path: it shows GET /api/health
             (no token) and GET /api/profile (token) results. No real screens (T-027+).
Requirements: NFR-001, NFR-011, doc 11 §1 (token, Host)     Decisions/ADRs: D-11, ADR-014, ADR-001, D-10,
             DECISIONS 2026-11-13 T-026 planning
Docs to read: DECISIONS ADR-014 + 2026-11-13 T-026 entry; .cursor/rules/frontend-nextjs.mdc; doc 10 §5 T-018 as-built
             (error envelope, X-Coach-Token, Host/Origin); backend/app/main.py; backend/app/api/{security,schemas}.py;
             backend/app/core/config.py; backend/tests/unit/test_api_rest.py (client/settings helpers)
Workflow:    coach-implement, Agent mode; implementer = composer-2.5 (D-10); reviewer runs coach-verify +
             coach-docs-handoff. Implementer does not edit TASKS/STATUS/HANDOFF/DECISIONS/docs.
Files:       NEW frontend/{package.json, pnpm-lock.yaml, next.config.ts, tsconfig.json, vitest.config.ts,
             .npmrc (optional), src/app/{layout.tsx,page.tsx,globals.css}, src/api/{client.ts,types.ts,token.ts},
             src/api/client.test.ts}; NEW backend/app/api/static_ui.py; backend/app/main.py (register last);
             backend/app/core/config.py + config/app.yaml (`frontend_dir` only); NEW backend/tests/unit/test_static_ui.py;
             .gitignore (only if a new build artefact needs it, e.g. frontend/next-env.d.ts is fine to commit)
Rules:
  Frontend
   - pnpm; exact versions in package.json (no ^/~); commit pnpm-lock.yaml. Next.js App Router, React, TypeScript
     strict, Vitest + Testing Library + jsdom. No other runtime deps (no state lib, no UI kit, no CSS framework).
   - next.config.ts: output 'export', trailingSlash true, images.unoptimized true, no rewrites/headers/redirects.
     Scripts: "build" = next build (out/ is the export), "test" = vitest run, "typecheck" = tsc --noEmit,
     "lint" only if it needs no extra network config. All scripts run with NEXT_TELEMETRY_DISABLED=1 (set it in
     the script or via .npmrc/env; document how in package.json "scripts").
   - No next/font/google, no remote fonts/images/CDN, no analytics. System font stack in globals.css.
   - layout.tsx <head> has exactly `<meta name="coach-token" content="__COACH_TOKEN__" />`, lang="en".
   - src/api/token.ts: readToken(doc = document) → string; throws a typed error if the meta is missing or still
     "__COACH_TOKEN__" (UI not served by the backend).
   - src/api/client.ts: same-origin relative URLs only ("/api/..."); `apiGet/apiPost/apiPatch/apiDelete` (or one
     `request`) adding `X-Coach-Token` on every call except GET /api/health; JSON in/out; non-2xx → `ApiError`
     {status, code, message, retryable} parsed from the backend envelope {"error":{code,message,retryable}},
     falling back to code "HTTP_<status>" if the body is not that shape; network failure → ApiError code
     "NETWORK". Typed helpers getHealth() and getProfile() only (others come with their screens).
     Export a `wsProtocols(token)` → ["coach.v1", `coach.token.${token}`] helper for T-028 (no socket code here).
   - src/api/types.ts: HealthResponse and ProfileResponse mirroring backend/app/api/schemas.py field-for-field.
   - page.tsx ('use client'): on mount calls getHealth then getProfile; renders status text for each (loading /
     ok with a few fields / error code + message). Plain, labelled, keyboard-accessible; no colour-only status.
  Backend
   - Settings.frontend_dir: Path, default <repo>/frontend/out, expanduser; app.yaml documents it.
   - backend/app/api/static_ui.py: a router/handler registered AFTER api and ws routers, GET only, for "/" and
     "/{path:path}" not starting with "api/" or "ws/" (those must keep their own 404/405 behaviour).
     * Host check with security.check_host_header (same rules as /api) → 403 JSON envelope on failure.
       Apply to every static response (HTML and assets).
     * Resolve the file under frontend_dir: "" → index.html; "x/" → x/index.html; "x" → x if it is a file,
       else x/index.html, else x.html; then 404.html with status 404 if present, else plain 404. Reject anything
       that resolves outside frontend_dir (resolve() + is_relative_to) and any path with NUL → 404.
     * .html responses: read text, replace every "__COACH_TOKEN__" with html.escape(app.state.api_token,
       quote=True), Content-Type text/html; charset=utf-8, Cache-Control: no-store. Never log the token or HTML.
     * Other files: FileResponse with a correct media type (mimetypes; ensure .js → text/javascript, .css,
       .json, .svg, .woff2, .txt). /_next/static/ files may get Cache-Control: public, max-age=31536000,
       immutable; everything else no-cache.
     * frontend_dir/index.html missing → 503 text/html "UI not built: run `cd frontend && pnpm install &&
       pnpm build`" (no token in it). /api/* unaffected.
     * Security headers on HTML: X-Content-Type-Options: nosniff, Referrer-Policy: no-referrer,
       X-Frame-Options: DENY. (CSP is out of scope — Next inline scripts need nonces/hashes; log as follow-up.)
   - No change to ApiSecurityMiddleware semantics for /api. No CORS middleware.
Out of scope: real screens and navigation (T-027–T-030); WebSocket/audio code (T-028); `next dev` against the
             backend; CSP; scripts/run and bootstrap wiring of pnpm (T-031); serving the UI on another port.
Validity:    backend tests use a tmp frontend_dir with hand-written index.html / asset files (never the real build);
             settings via load_settings().model_copy(update=...); TestClient as in test_api_rest.py; no network.
Verify:      `export PATH="$HOME/.local/bin:$PATH" UV_PYTHON="$HOME/.local/bin/python3.12"` then
             `timeout 180 uv run pytest -q -p no:cacheprovider` (442 + new green, 1 skipped), `uv run ruff check .`,
             `pgrep -af pytest` empty. In frontend/: `pnpm install --frozen-lockfile` (after first install),
             `pnpm typecheck`, `pnpm test`, `pnpm build` → out/index.html contains `__COACH_TOKEN__` exactly once
             and no `fonts.googleapis`/`fonts.gstatic` string. Backend tests cover: GET / injects the app token
             (escaped) with no-store + nosniff; nested route x/ → x/index.html; asset served with right type and
             no injection; traversal (../, encoded %2e%2e, absolute) → 404; bad Host → 403 for HTML and asset;
             missing build → 503 without token; /api/health and /api/profile unchanged (token still required);
             unknown /api/x stays the API 404; /ws path not swallowed. Frontend tests cover: token read ok /
             missing / placeholder; token header present on getProfile, absent on getHealth; error envelope
             → ApiError fields; non-envelope 500 → HTTP_500; fetch rejection → NETWORK; wsProtocols shape.
             Manual (reviewer): build, run the app, open http://127.0.0.1:8765/ → both statuses ok.
Depends on:  T-018     Risks: pnpm install needs network once (dev-time, same as bootstrap; never at runtime);
             Next version drift — pin exact; lockfile size must stay < 1 MB (pre-commit hook).
Done:        Browser at http://127.0.0.1:8765/ loads the static UI, which calls an authenticated endpoint with the
             injected token; T-027 can add screens on top.
```

### Brief — T-027 Setup/Health + Onboarding UI
```
T-027 Setup/Health + Onboarding UI
What:        Replace the T-026 connectivity page with Setup/Health (offline badge, model roles from GET /health,
             mic record + playback) and an Onboarding page that PUTs the D-02 profile fields. L1 and goal required;
             accent, level, minutes/day, interests skippable. No intro conversation (T-028).
Requirements: FR-003, J1 (setup + profile steps only; FR-002 intro talk is T-028)
             Decisions/ADRs: D-02, D-11, ADR-014, D-10 (in-session; no composer subagent)
Docs to read: doc 06 §2–3 (J1, screens 1–2), doc 06 §9; D-02; frontend-nextjs.mdc; api schemas Profile*;
             GET/PUT /profile and GET /health as built in rest.py
Workflow:    coach-implement in this chat (owner 2026-11-19). Then coach-verify + coach-docs-handoff.
Files:       frontend/src/app/{page.tsx,onboarding/page.tsx,globals.css};
             frontend/src/components/{SetupScreen,MicTest,OnboardingForm}.tsx + tests;
             frontend/src/api/{client,types}.ts + client.test.ts; frontend/vitest.config.ts (allow *.test.tsx)
Out of scope: WebSocket, AudioWorklet, live captions (T-028); Today/Review/Settings (T-029–030);
             GET /models or warm endpoints; writing learner observations; changing profile schema.
Verify:      frontend: pnpm typecheck && pnpm test && pnpm build.
             Backend untouched except docs. Browser: open / and /onboarding/ via FastAPI after build.
Depends on:  T-026     Risks: mic permission is a user gesture; jsdom has no real audio.
Done:        Setup shows offline + model roles + mic test; onboarding saves L1 and goal via PUT /profile.
```

### Brief — T-028 Conversation live UI
```
T-028 Conversation live UI
What:        A /talk/ screen that starts a conversation session, streams mic audio to the existing WebSocket,
             shows both captions and the server state, and plays coach audio. Hands-free is the default;
             push-to-talk and a typed fallback are available. A latency toggle shows the last metrics frame.
             No grammar or corrections on this screen.
Requirements: FR-010, FR-020, AC-1 (display the instrument; do not claim a measured p50)
             Decisions/ADRs: D-04 (headphones, no barge-in), D-11, ADR-009, ADR-014, D-10
Docs to read: doc 06 §3 screen 4 and §4; doc 10 §6 (as-built T-021 and T-022 paragraphs);
             frontend-nextjs.mdc; backend/app/voice/events.py; backend/app/api/ws_schemas.py;
             frontend/src/api/client.ts (wsProtocols, token). Do not load other docs.
Workflow:    coach-implement by composer-2.5 (this session is not a Cursor model). Then the parent
             reviews, runs coach-verify on the diff, and coach-docs-handoff.
Files:       frontend/src/app/talk/page.tsx;
             frontend/src/components/{TalkScreen.tsx,TalkScreen.test.tsx,SetupScreen.tsx};
             frontend/src/audio/{pcm.ts,pcm.test.ts};
             frontend/public/pcm-capture-worklet.js;
             frontend/src/api/{client.ts,types.ts,client.test.ts};
             frontend/src/app/globals.css (only styles this screen needs)
Out of scope: backend, config, new npm dependencies, Review/History (T-029), Settings (T-030),
             mission chip, barge-in, AEC, Opus, changing the WS frame contract, real Ollama,
             claiming an AC-1 measurement.
Behaviour:
  - SetupScreen: when L1 and a goal are saved, add a link "Start conversation" to /talk/.
    Keep the existing onboarding link. Trailing slash matches next.config.
  - Talk page is 'use client'. On mount it does not open the mic. A "Start" button
    (user gesture) calls POST /api/sessions with {"mode":"conversation"} via a new
    createSession() helper. Response is {id, ws_url} where ws_url is "/ws/session/{id}".
  - Open one WebSocket to the same host: ws: or wss: matching location.protocol, path = ws_url.
    Protocols: wsProtocols(readToken()). Do not put the token in the URL or in logs.
  - After the socket opens, send {"t":"mode","handsfree":true}. Default matches config/app.yaml.
  - Mic: getUserMedia({audio:{echoCancellation:true, channelCount:1}}). Capture in
    public/pcm-capture-worklet.js (copied into the static export). The worklet posts Float32
    chunks to the main thread. pcm.ts owns resampling to 16 kHz mono PCM16 and slicing into
    20 ms frames (640 bytes). Send each frame as a binary WebSocket message.
    Server accepts 2–3200 even-length bytes (turn_policy.validate_frame); stay at 640.
  - Hold the uplink whenever coach audio is queued or playing, and while state is
    "thinking" or "speaking". The server returns to "listening" as soon as audio is sent
    (doc 10 §6); resume capture only after the local playback queue is empty AND the latest
    state is "listening". Headphones notice stays visible (D-04). No barge-in.
  - Hands-free / push-to-talk is a labelled toggle. Switching sends {"t":"mode","handsfree":bool}.
    In PTT, send {"t":"ptt","on":true} on press and {"t":"ptt","on":false} on release
    (button pointer events and Space while the button is focused). Do not send ptt frames
    in hands-free mode.
  - Typed fallback: a labelled text field and Send button. Submit sends {"t":"text","text":...}
    (trim; ignore empty; max 4000). If getUserMedia fails, show the error in text and keep
    the typed path usable. Do not auto-request the mic.
  - Captions: learner lines from {"t":"asr"} (final text only, one line per turn index).
    Coach lines append {"t":"coach"} deltas for that turn and close on {"t":"coach_done"}.
    Render the server state word (listening, transcribing, thinking, speaking, idle) as text,
    large, with a text label — not colour alone. No correction, grammar, or score UI.
  - Playback: a binary frame belongs to the immediately previous {"t":"audio","turn", "sr"}
    tag (Kokoro is 24 kHz PCM16). Play chunks in order. If {"t":"error","code":"TTS_FAILED"}
    arrives, keep captions and skip waiting for audio.
  - End button sends {"t":"end"}, stops capture, and shows {"t":"analysis"} progress as text
    (0–100%). On a normal close after progress 1, say the review is next (do not build Review).
    Show error code + message for error frames and for close codes (4409 busy, 4404 missing,
    1013 model unavailable, 1011 analysis failed). One socket only; closing the page closes it.
  - Latency debug: a checkbox, off by default. When on, show the latest metrics frame:
    asr_ms, llm_first_ms, tts_first_ms (label this "time to first audio"), total_ms.
    Nulls render as "—". This is a display, not an AC-1 measurement.
  - Keyboard: every control is a real button or checkbox with a visible name and focus.
    Live region (aria-live="polite") for state and the latest caption line.
Tests (Vitest + Testing Library; jsdom has no mic or AudioWorklet — fake them):
  - pcm.test.ts: resampling/framing produces 640-byte frames from a known Float32 buffer;
    a playback-gate helper stays closed while audio is queued and while state is thinking
    or speaking, and opens only when the queue is empty and state is listening.
  - TalkScreen.test.tsx with a fake WebSocket and fake createSession: Start posts
    mode conversation and connects with protocols ["coach.v1", "coach.token.<token>"];
    asr and coach deltas render; mode toggle sends mode frames; PTT press/release sends
    ptt; typed send sends text; end sends end; analysis progress renders; latency toggle
    reveals tts_first_ms; no node text matches /grammar|correction|mastery/i.
  - client.test.ts covers createSession path, method, and JSON body.
  - Update SetupScreen.test.tsx so the new link is asserted when the profile is ready.
Verify:      cd frontend && pnpm typecheck && pnpm test && pnpm build.
             out/talk/index.html exists; out/pcm-capture-worklet.js exists;
             built HTML has no fonts.googleapis or fonts.gstatic.
             Do not run the backend test suite (backend untouched).
             Commit with git-workflow.mdc (type feat, scope ui, why = live conversation
             screen, task T-028). Stage only files from this task. Never --no-verify.
Depends on:  T-027, T-022
Risks:       jsdom cannot prove real mic or speaker timing; owner smoke is still required
             for AC-1. Worklet must be a static file under public/, not a bundled module.
Done:        /talk/ starts a session, shows captions and state, sends PCM or typed text,
             plays tagged TTS, and can end into an analysis-progress message.
```

### Brief — T-029 Review + History + dispute UI
```
T-029 Review + History + dispute UI
What:        Static pages that list past sessions and render one Review from the existing API,
             including own-audio playback and a dispute action. A finished talk links here.
             Practice stays a disabled control.
Requirements: FR-025 (show analysis status, including a failed job), FR-028 (saved sessions
             are listed; do not rebuild autosave), AC-3 (dispute is recorded via the API).
             FR-023 is already the talk screen: this screen is where corrections appear.
             Decisions/ADRs: D-11, ADR-009, ADR-014, D-10
Docs to read: doc 06 §3 screen 5 only; doc 10 §5 as-built review/dispute/audio/jobs lines;
             frontend-nextjs.mdc; backend/app/api/schemas.py (Session*, ReviewResponse,
             ObservationDispute*); backend/app/analysis/review.py content dict (review.v1);
             frontend/src/api/{client,types}.ts. Do not load other docs.
Workflow:    coach-implement by composer-2.5 (this session is not a Cursor model).
             Parent reviews, then coach-verify and coach-docs-handoff.
Files:       frontend/src/app/{history,review}/page.tsx;
             frontend/src/components/{HistoryScreen,ReviewScreen}.tsx + tests;
             frontend/src/components/TalkScreen.tsx + TalkScreen.test.tsx;
             frontend/src/components/SetupScreen.tsx + SetupScreen.test.tsx;
             frontend/src/api/{client,types}.ts + client.test.ts;
             frontend/src/app/globals.css (only styles these screens need)
Out of scope: backend, config, new npm dependencies, Settings (T-030), Practice routes,
             Today plan, Progress charts, changing review.v1, real Ollama.
Routes:      output: 'export' cannot know session ids. Use static pages only:
             /history/ and /review/?session=<id>&job=<id>. Read the query on the client
             from window.location.search. No app/review/[id] route.
Behaviour:
  - SetupScreen: add a "History" link to /history/. Keep existing links.
  - History: GET /api/sessions?limit=50&offset=0 via listSessions(). Render each row as
    a link to /review/?session=<id> with mode, status, and started_at as text.
    Empty list: "No sessions yet." Errors use the existing status-error pattern.
  - TalkScreen: keep the analysis job id from {"t":"analysis","job":...}. When reviewNext
    is true, replace the plain sentence with a link "Open review" to
    /review/?session=<id>&job=<id> (omit job if unknown). Keep the End button.
  - Review page reads session id. Missing/invalid id: say which query is required.
    GET /api/sessions/{id}/review. 200: render content.version review.v1.
    404 with error.code REVIEW_NOT_READY: show status from the JSON body (top-level
    status, often "analyzing") and poll the review every 2s until 200, navigation away,
    or a failed job. If job= is present, also GET /api/jobs/{id}. status "failed" or
    "cancelled": stop polling and show job.error (or the status word). Do not spin forever.
  - Header from content.session: duration_ms as minutes (one decimal), words, and
    fluency.this.speech_rate_wpm as "words per minute" when it is a number, else "—".
  - Summary: content.summary.text. If source is "template", add the word "template"
    next to it so the learner can see it was not model-written.
  - Focus: up to the items in content.focus. Each card shows label, count, why,
    and each example: sentence, corrected (label "What's different"), and a Play
    button only when example.audio is true. Fetch GET /api/audio/{turn_id} with the
    token header, then play an object URL. Revoke the URL when the clip ends or the
    page unmounts. Do not put the token in the audio src.
  - "Practise this" is a disabled button with accessible name "Practise this" and
    visible text that practice is not in this version. Do not navigate.
  - Did well: content.positives[].text. Fluency strip: this vs baseline for
    speech_rate_wpm, pauses_per_min, fillers_per_100w, mean_length_of_run.
    Baseline null renders "—". Say how many baseline_sessions were used.
  - New words: content.vocab.new_words[].word, or "None" when empty/missing.
  - Also noticed: a collapsed <details> of content.also_noticed labels and counts.
  - Notices: map grammar_skipped, grammar_partial, reduced_precision, no_learner_speech
    to one short sentence each. Unknown notice strings are shown as-is.
  - Dispute: each focus example with an observation_id has a button "Not an error?"
    that opens four choices: not_an_error, did_not_say, asr_wrong, other
    (visible labels: "Not an error", "I didn't say that", "Speech recognition was wrong",
    "Other"). Optional note, max 500. POST /api/observations/{id}/dispute
    {reason, note}. On 200, show "Recorded" and disable that example's control.
    Show ApiError.message on failure (including already disputed).
  - Keyboard: real buttons, labels, visible focus. No colour-only status.
Tests:       Vitest + Testing Library. Fake fetch. No backend.
  - client.test.ts: listSessions, getReview, getJob, disputeObservation paths and bodies.
  - HistoryScreen: two sessions render links; empty state.
  - ReviewScreen: fixture review.v1 renders summary, one focus why, one positive,
    a new word, and fluency "—"; Practise this is disabled; dispute click posts the
    chosen reason; 404 REVIEW_NOT_READY shows analyzing; job failed stops and shows error.
  - TalkScreen: when the analysis frame has progress 1 and a job id, the review link
    contains the session id and job id. Existing tests still pass.
  - SetupScreen: History link is present.
Verify:      cd frontend && pnpm typecheck && pnpm test && pnpm build.
             out/history/index.html and out/review/index.html exist.
             Built HTML has no fonts.googleapis or fonts.gstatic.
             Do not run the backend suite. Commit with git-workflow.mdc
             (feat(ui): ..., task T-029). Stage only this task's files. Never --no-verify.
Depends on:  T-028, T-025
Risks:       Audio element cannot send X-Coach-Token; blob fetch is required.
             A failed analyze job leaves the session "analyzing" — the job poll is the
             only stop condition when job= is in the URL.
Done:        History lists sessions; Review shows focus, audio, fluency, and records a dispute.
```

### Brief — T-030 Settings / Data UI
```
T-030 Settings / Data UI
What:        A static /settings/ page for personal facts, a data export download, per-session
             delete, and delete-all. Models, coach voice, audio retention, and live correction
             are explained as they are today. Nothing new is stored and no engine behaviour changes.
Requirements: FR-045 (add, edit, delete facts), FR-081 (export, per-session delete, delete-all
             with typed confirm — backend is T-035; this is the screen), FR-082 (show models,
             voice, retention, and that correction during talk stays off).
             Decisions/ADRs: D-11, ADR-009, ADR-010, ADR-014, D-10
Docs to read: doc 06 §3 screen 8 (one line); doc 10 §5 as-built export/delete/facts/profile lines;
             doc 11 §2 retention + delete-all confirm; frontend-nextjs.mdc;
             backend/app/api/schemas.py (ProfileFact*, DeleteDataRequest);
             frontend/src/api/{client,types}.ts. Do not load other docs.
Workflow:    coach-implement by composer-2.5 (this session is not a Cursor model).
             Implementer does not edit TASKS/STATUS/HANDOFF/DECISIONS/docs.
             Parent reviews, then coach-verify and coach-docs-handoff.
Files:       frontend/src/app/settings/page.tsx;
             frontend/src/components/SettingsScreen.tsx + SettingsScreen.test.tsx;
             frontend/src/components/SetupScreen.tsx + SetupScreen.test.tsx;
             frontend/src/api/{client,types}.ts + client.test.ts;
             frontend/src/app/globals.css (only styles this screen needs)
Out of scope: backend, config, new npm dependencies, changing TTS voice (conversation reads
             models.yaml only — T-022), writing audio_retention_days (config only — T-035),
             a correction toggle (ADR-009: no corrections on the talk screen), microphone
             device selection, Practice, Today, Progress. Do not invent a settings API.
Routes:      /settings/ only. output: 'export'. No dynamic route.
Behaviour:
  - SetupScreen: add a "Settings" link to /settings/. Keep History, Talk, and profile links.
  - Settings header: links "Setup" (/) and "History" (/history/).
  - Models: GET /api/health. List each key in models.roles with "loaded" or "not loaded"
    from the loaded boolean. Missing roles: "No model roles reported." Errors use the
    existing status-error pattern (ApiError.message).
  - Voice (read-only paragraph): the coach voice is the Kokoro default in the server model
    config, and this screen cannot change it.
  - Retention (read-only paragraph): learner audio follows the server setting (default 90
    days; 0 means after analysis; forever is allowed). Observations stay when audio is
    removed. This screen cannot change the number.
  - Correction (read-only paragraph): corrections stay off during conversation and appear
    in Review. There is no toggle.
  - Facts: GET /api/profile/facts. Each row shows key, value, and "Pinned" when pinned.
    Empty list: "No facts yet."
    Add: key (max 60), value (max 300), pinned checkbox. POST /api/profile/facts
    {key, value, pinned} (omit source_turn_id; confidence stays the server default).
    On 201, append the returned fact and clear the form.
    Edit: a control that replaces value (and pinned) via PATCH /api/profile/facts/{id}
    {value, pinned}. Key stays as shown.
    Delete: DELETE /api/profile/facts/{id}. On 204, remove the row.
    Reject empty key or value in the form before calling the API. Show ApiError.message
    on failure.
  - Export: button "Download my data". GET /api/export with X-Coach-Token (not in the URL).
    On 200, save the blob with an <a download> using the filename from Content-Disposition
    when it is a simple name (english_coach_export_….zip); otherwise
    "english_coach_export.zip". Revoke the object URL after the click. Do not parse the
    zip as JSON. Show ApiError.message on failure.
  - Sessions: GET /api/sessions?limit=50&offset=0. Each row shows id, mode, status, and
    started_at as text, plus "Delete session". Empty: "No sessions yet."
    Activate "Delete session" once, then a second control "Confirm delete" calls
    DELETE /api/sessions/{id}. On 204, remove the row. On 409 or other errors, show
    ApiError.message and leave the row.
  - Delete all: a text field and a button "Delete all data" that stays disabled until the
    field value is exactly DELETE. Then DELETE /api/data with JSON {"confirm":"DELETE"}.
    On 204, show "All personal data deleted", clear facts and sessions, and clear the
    field. On 409 or other errors, show ApiError.message. Say in visible text that this
    removes sessions, audio, facts, and the profile.
  - Keyboard: real buttons, labels, visible focus. No colour-only status.
Client:      Extend apiDelete only if needed so a JSON body can be sent. Add
             listFacts, createFact, patchFact, deleteFact, downloadExport (Blob plus
             filename), deleteSession, deleteAllData. 204 with an empty body is success
             (null), not an error. downloadExport must not use the JSON parser.
Tests:       Vitest + Testing Library. Fake fetch. No backend.
  - client.test.ts: fact list/create/patch/delete paths and bodies; deleteSession path;
    deleteAllData sends {"confirm":"DELETE"} and accepts 204; downloadExport sends the
    token header and returns a blob (does not JSON.parse the body).
  - SettingsScreen: facts render; add posts key/value/pinned; delete-all stays disabled
    until the field is DELETE, then posts and shows the success sentence; a session
    row's confirm control calls delete; export button calls GET /api/export;
    models line shows loaded or not loaded; the three read-only paragraphs are present
    (voice, retention, correction).
  - SetupScreen: Settings link href is /settings/. Existing assertions still pass.
Verify:      cd frontend && pnpm typecheck && pnpm test && pnpm build.
             out/settings/index.html exists.
             Built HTML has no fonts.googleapis or fonts.gstatic.
             Do not run the backend suite. Commit with git-workflow.mdc
             (feat(ui): ..., task T-030). Stage only files from this task. Never --no-verify.
Depends on:  T-029, T-035
Risks:       jsdom does not prove a real file download. Delete-all is irreversible; the
             typed DELETE gate is the only guard. Changing voice or retention still needs
             a design decision (no API today).
Done:        /settings/ edits facts, downloads the export zip, deletes one session, and
             deletes all data after the word DELETE. Voice, retention, and correction are
             visible and not editable.
```

### Brief — T-034 Phase 1 exit verification
```
T-034 P1 exit verification
What:        Run coach-verify: AC-1 offline 10-min conversation p50≤6s; AC-2 review ≤10 min; AC-3 dispute persistence; AC-7 security checklist; owner ≥85% confirmed-flag audit over 1 week (owner).
Requirements: AC-1, AC-2, AC-3, AC-7, NFR-001–009     Decisions/ADRs: D-13, D-04
Docs to read: doc 04 §4, doc 12 §4, ROADMAP P1 exit
Workflow:    coach-verify + coach-docs-handoff; code fixes via delegated composer if gaps
Files:       docs only unless blocking bugs; evals/reports/
Out of scope: P2 practice, phoneme flags
Validity:    network disabled during AC-1; label measurements [M] with date
Verify:      checklist in doc 12; pytest e2e green; docs_check clean
Depends on:  T-032, T-033, owner week     Risks: AC-1 fail triggers D-04 re-plan talk
Done:        ROADMAP P1 exit criteria met or gaps logged with owner approval
```

### Brief — T-031 One-command start
```
T-031 One-command start
What:        `scripts/run` starts the app in the foreground after local preflight.
             `scripts/bootstrap` also installs the adopted speech models and builds
             the static UI. A root README states the two-command path.
Requirements: NFR-011 (one setup command, then one start command). Checksums stay
             out of scope: config/models.yaml has no sha256 fields, and doc 11's
             hash registry is not invented here.
             Decisions/ADRs: D-01, D-10, D-11, ADR-001, ADR-014, doc 07 §6
Docs to read: doc 07 §6 only; scripts/bootstrap; backend/app/main.py run();
             config/app.yaml host/port/frontend_dir; scripts/fetch_speech_models --only
             choices. Do not load other docs.
Workflow:    coach-implement by composer-2.5 (this session is not a Cursor model).
             Implementer does not edit TASKS/STATUS/HANDOFF/DECISIONS/docs except
             the new README.md. Parent reviews, then coach-verify and coach-docs-handoff.
Files:       scripts/run (new); scripts/bootstrap; README.md (new).
             Do not edit Python, frontend, config, or fetch_speech_models.
Out of scope: starting `ollama serve`; downloading models or running pnpm from
             scripts/run; SHA-256; moving models out of spikes/out/models;
             fetching whisper, moonshine, piper, wav2vec-phone, wav2vec-large;
             next dev; a second port; daemonizing; systemd units.
Behaviour:
  scripts/run (bash, set -euo pipefail):
  - cd to the repo root (directory above scripts/).
  - export PATH="$HOME/.local/bin:$PATH".
  - Preflight, in order, and exit 1 with one clear line on the first failure:
    1. `uv` is on PATH.
    2. `curl -fs -m 3 http://127.0.0.1:11434/api/version` succeeds. On failure say
       to start Ollama with `ollama serve` in another terminal. This is the only
       network call, and it is loopback. Do not start Ollama.
    3. `frontend/out/index.html` exists. On failure say to run `./scripts/bootstrap`
       (or `cd frontend && pnpm install && pnpm build`). Do not build here.
  - Print `http://127.0.0.1:8765/` (the config/app.yaml default). The process
    itself uses `uv run python -m backend.app.main`, which reads host and port
    from config. Do not pass a different host or port.
  - `--check` runs preflight and prints the URL, then exits 0. It does not start
    uvicorn.
  - With no flag, exec that uv command in the foreground (Ctrl-C stops it).
  - Unknown flags: usage on stderr and exit 2.
  scripts/bootstrap (keep idempotent; still the only non-loopback network entry):
  - After the existing LLM pulls, run, via `uv run python`, fetch_speech_models
    once each for `--only kokoro`, `parakeet`, `silero`, `wav2vec-asr`. Stop on
    the first non-zero exit. Do not pass `--only all`.
  - Then require `pnpm` on PATH. If it is missing, print that pnpm is required
    and exit 1. Do not install Node or pnpm.
  - `cd frontend && pnpm install --frozen-lockfile && pnpm build`.
  - Replace the stale "Later (T-011)" comment. Keep the "only place that touches
    the network" comment, and note the Ollama version check is loopback.
  README.md (short): what the app is (offline local English coach); data stays in
  ~/.local/share/english_coach/; prerequisites are filled by bootstrap except
  Ollama and pnpm, which must already be installed; commands are `./scripts/bootstrap`
  then `ollama serve` if it is not running, then `./scripts/run`; open
  http://127.0.0.1:8765/; `./scripts/run --check` is preflight only.
Verify:      `bash -n scripts/run scripts/bootstrap`.
             `./scripts/run --check` exits 0 when Ollama answers on 127.0.0.1:11434
             and frontend/out/index.html exists, and it does not leave a python
             or uvicorn process behind (`pgrep -af 'backend.app.main'` empty).
             `./scripts/run --nope` exits 2.
             Do not start the real server. Do not run pytest. Do not re-fetch models
             if they are already present (bootstrap may be skipped if a full
             bootstrap would pull weights; say so).
             Commit with git-workflow.mdc: `feat(scripts): one-command start (T-031)`.
             Stage only scripts/run, scripts/bootstrap, README.md. Never --no-verify.
Depends on:  T-030
Risks:       bootstrap's pnpm install needs network once. A missing pnpm or a
             stopped Ollama is a hard stop, by design. Model SHA-256 is still absent.
Done:        `./scripts/bootstrap` then `./scripts/run` is the documented path.
             Run refuses to start without a built UI and a live local Ollama,
             and it does not download anything.
```

### Brief — T-032 Offline integration tests
```
T-032 Offline integration tests
What:        Prove the running app blocks non-loopback sockets, refuses a
             non-loopback bind, and that the repo and the test suite hold no
             personal data. Tests only. No production behaviour change.
Requirements: NFR-001, NFR-003 (doc 11 §4 items: loopback bind, egress guard,
             no wav/sqlite in the repo). Doc 12 §1 Offline row is the namespace
             E2E; this task is the in-process guard, not docker.
             Decisions/ADRs: D-01, D-07, D-10, ADR-015
Docs to read: doc 11 §4 only; doc 12 §1 Offline + Security rows; 
             backend/app/core/offline.py; backend/app/core/config.py host
             validator + load_settings; backend/app/main.py lifespan (guard
             install/uninstall) and run(); backend/tests/conftest.py;
             backend/tests/unit/test_offline.py and test_main.py (do not
             duplicate those unit cases; call them from the app lifespan).
Workflow:    coach-implement by composer-2.5 (this session is not a Cursor
             model). Implementer does not edit TASKS/STATUS/HANDOFF/DECISIONS
             or docs. Parent reviews, then coach-verify and coach-docs-handoff.
Files:       backend/tests/integration/test_offline_runtime.py (new);
             backend/tests/integration/test_repo_privacy.py (new).
             No __init__.py required. Do not edit production code, pyproject,
             config, frontend, or scripts. If a test cannot pass without a
             production change, stop and report; do not patch.
Out of scope: docker / network namespaces; SHA-256 at load; pickle audit;
             pip-audit / npm audit; Playwright; real Ollama; real mic;
             starting scripts/run; an allow-LAN flag; changing the guard.
Behaviour:
  test_offline_runtime.py
  - Build the app with load_settings().model_copy so data_dir is tmp_path and
    offline_guard stays True (the default). Use
    TestClient(app, base_url="http://127.0.0.1:8765") inside `with` so the
    lifespan installs the guard. No models, no sleeps > 0.05 s.
  - While the client is open: socket.connect and socket.create_connection to
    203.0.113.1 port 80 raise OfflineViolation; a real connect to 127.0.0.1
    on an ephemeral listening socket succeeds; GET /api/health returns 200
    with offline true. Import OfflineViolation from backend.app.core.errors.
  - After the client closes, offline_guard_active() is False.
  - A temp YAML copy of config/app.yaml with host: 0.0.0.0 (and data_dir set
    to tmp_path) makes load_settings raise ConfigError whose message mentions
    loopback. Do not add a bypass flag. Do not bind that host.
  - Patch uvicorn.run, call backend.app.main.run() against the real
    config/app.yaml (ENGLISH_COACH_DATA_DIR already points at tmp via
    conftest). Assert the host argument is a loopback address
    (127.0.0.0/8, ::1, or localhost) and the factory is create_app. The
    server must not actually start.
  test_repo_privacy.py
  - `git ls-files -z` from the repo root. Fail if any tracked path ends with
    .wav .flac .opus .mp3 .m4a .ogg .webm .sqlite .sqlite-wal .sqlite-shm
    .gguf .onnx .pt .pth .ckpt .safetensors, or contains a `data/` or
    `audio/` path segment, except paths under `frontend/src/audio/`.
  - With the app built the same way as above, app.state.settings.data_dir
    (or the resolved settings data_dir before create_app, whichever the
    factory stores) must resolve under tmp_path and must not be
    ~/.local/share/english_coach. Do not open or write that real directory.
    The session autouse guard in conftest already fails the suite if tests
    mutate it; do not weaken it.
Validity:    pytest uses the conftest temp data dir. No network except the
             loopback socket pair inside the test. No owner audio, DB, or
             transcripts. Tests stay unmarked (they are not `live`).
Verify:      `timeout 180 uv run pytest -q -p no:cacheprovider` then
             `pgrep -af pytest` empty. `uv run ruff check backend/tests/integration`.
             Commit only the two new test files:
             `test(backend): offline integration guards (T-032)`.
             Never --no-verify. If the hook fails, fix and make a new commit.
Depends on:  T-031
Risks:       connect() to a non-loopback address must be rejected by the
             guard before a real SYN. After uninstall, do not wait on a
             remote connect; only assert the guard flag is clear.
Done:        Lifespan installs and removes the egress guard; non-loopback
             config cannot load; run() is asked to bind loopback only;
             git tracks no personal-data or model-weight paths.
```

### Brief — T-033 P1 eval harness
```
T-033 P1 eval harness
What:        `scripts/run_evals` writes a short markdown report plus JSON under
             `evals/reports/`. It regression-checks two locked P0 measurements.
             It does not call a model unless `--live` is passed.
Requirements: NFR-007, FR-030, FR-012, doc 12 §1 AI-eval row, doc 12 §2.
             Decisions/ADRs: D-13, ADR-004, D-10. No new decision.
Docs to read: doc 12 §1–2; doc 08 §3 item 6 and §4.1 and §9; evals/README.md;
             spikes/gec_metrics.py (import, do not copy); the two locked report
             paths named below. Do not load other docs.
Workflow:    coach-implement by composer-2.5 (this session is not a Cursor
             model). Implementer does not edit TASKS/STATUS/HANDOFF/DECISIONS
             or docs 01–13. Parent reviews, then coach-verify and
             coach-docs-handoff.
Files:       evals/harness.py (new); scripts/run_evals (new, executable, calls
             `uv run python -m evals.harness` with the same argv); evals/__init__.py
             only if the import needs it; tests/evals/test_harness.py (new).
             README one-liner in evals/README.md (how to run; ≤8 added lines).
             Do not edit spikes/, backend/, config, frontend, gold JSONL, or
             the locked spike reports.
Out of scope: pronunciation / S5 (D-13: no phoneme flags); conversation blind
             ratings; a new gold split; retuning asr_conf_floor; re-decoding
             owner wavs; docker; starting `ollama serve`; a full 150-row live
             GEC run (tens of minutes). The 0.40 confidence floor stays
             unmeasured: the locked S2 JSON has aggregates only
             (`owner_aggregate_only_no_transcripts`) and no word confidences.
Behaviour:
  Default (no flags) is offline. Exit 0 when both gates pass, 1 when a gate
  fails, 2 when a required input file is missing or the JSON shape is not the
  one named here. No network. No reads under ~/.local/share/english_coach.
  GEC gate — file
  spikes/reports/S3-gec-2026-11-11T12-01-54.411533+00-00.json
  Find the results entry whose model is qwen3:4b-instruct. Read
  metrics.edit_strict_confirmed_tier.precision and .recall.
  Gate: precision >= 0.85 (NFR-007). Recall is printed and is not a gate.
  Label the numbers [M] 2026-11-11 locked (T-007g), not a new measurement.
  The gold file has 150 rows (120 agent_synthetic_v0, 30 owner_reviewed_v1).
  The locked bar is on that full set after the owner_reviewed_v1 label fixes.
  Do not re-score a 30-row subset and call it the bar.
  S2 gate — file
  spikes/reports/S2-fidelity-owner-2026-11-11T11-50-47.948667+00-00.json
  For each results entry, read aggregate.filtered.a_b_surfacing_rate and
  aggregate.filtered.false_candidate_rate, and the engine name.
  Gate: every engine's filtered surfacing rate is >= 0.70 (doc 12 planted-error
  bar). Print each false-candidate rate. Do not fail on it (D-13 conditional;
  P0 measured about 0.54–0.67). Label [M] 2026-11-11 locked.
  Report: evals/reports/p1-eval-<utc timestamp>.md and a sibling .json with the
  same stem. Markdown ≤40 lines: gates, the two precisions/rates, engine names,
  pass/fail, and one line that live GEC and the confidence floor were not run.
  JSON holds the same numbers. No sentence text, no transcripts, no audio paths.
  --live: optional. If Ollama is not already answering on 127.0.0.1:11434,
  exit 2 and do not start it. If it is up, score at most --limit rows (default
  2, hard cap 5) by calling the product corrector→diff→confirmed path with a
  fake-or-real LLM behind an injected callable. Tests use the fake only.
  A live smoke writes a separate evals/reports/p1-eval-live-*.json marked
  smoke, not a gate, and must not change the offline exit code of a later
  default run. Do not import torch. Loopback only.
  Metric helpers: import spikes.gec_metrics for any edit scoring in the live
  smoke. Do not reimplement precision.
Tests:       tests/evals/test_harness.py. Temp copies of trimmed JSON fixtures
             (not the full spike reports). Assert: precision 0.88 passes and
             0.80 fails; one engine at surfacing 0.69 fails; false-candidate
             0.66 does not fail; missing file exits 2; report files contain no
             raw sentence from the gold set; default path does not open a
             socket (patch socket and fail the test if connect is called).
             Live path: fake LLM returns a known correction; limit above 5 is
             rejected; no test calls Ollama.
Verify:      `export PATH="$HOME/.local/bin:$PATH" UV_PYTHON="$HOME/.local/bin/python3.12"`
             then `timeout 180 uv run pytest tests/evals -q -p no:cacheprovider`
             and `uv run ruff check evals tests/evals scripts/run_evals`.
             Then one real offline run:
             `uv run python -m evals.harness` writes the report and exits 0.
             `pgrep -af pytest` empty afterwards.
             Commit only harness files, the script, the evals README lines,
             and the new report pair if it is aggregates only (no sentences):
             `feat(evals): P1 regression harness (T-033)`.
             Never --no-verify. If the hook fails, fix and make a new commit.
Depends on:  T-025 (grammar path exists); locked S2 and S3 reports already
             in spikes/reports/.
Risks:       A full live re-run would load qwen3:4b and take a long time;
             this task does not do that. The confidence-floor remeasure still
             needs owner audio, which is personal data and stays out.
Done:        `scripts/run_evals` exits 0 on the locked gates, exits 1 on a
             planted-error or precision miss, and writes evals/reports without
             personal data. Live scoring exists behind --live and is tested
             with a fake LLM only.
```

### Brief — T-036 Hands-free thinking pause

```
T-036 Hands-free endpoint: one silence timer, longer hangover
Status: done
Goal: A pause while the learner is still composing must not end the hands-free
      turn. Today a short silence commits the utterance, the loop leaves
      "listening", and the mic stays closed until the coach finishes (D-04,
      no barge-in). Owner Talk 2026-11-19: fragments ("So I just", "Yeah, I
      get so.") became full coach replies.
Cause: vad.hangover_ms is 700. SileroVadProvider passes that same value to
       sherpa min_silence_duration AND to VadSegmentTracker. Sherpa's
       is_speech_detected() stays true until its own silence timer, then the
       tracker waits another full hangover, so the real wait is about twice
       the config [E]. The tracker also leaves _hangover_ms at 0 on the
       speech_start frame, so the next silence frame can end the segment
       immediately.
Fix:
  1. hangover_ms is the only end-of-speech silence. Set it to 2000 in
     config/models.yaml, VadConfig default, VadRoleConfig default, and the
     models.yaml fallback in models_config.py. Comment: [E] 2026-11-19 owner
     session; above fluency long_pause_ms 1000 so a one-second pause stays
     inside the turn. Do not claim this was measured.
  2. Sherpa min_silence_duration = 0.1 s (a short flag, not a second timer).
     min_speech_duration stays 0.25. Tracker hangover stays config.hangover_ms.
  3. Arm _hangover_ms = hangover_ms on the frame that emits speech_start,
     before returning, so the first silence frame cannot end the turn.
  4. Tests: speech_start then silence shorter than hangover does not emit
     speech_end; silence that covers hangover does; a speech frame in
     between resets the full hangover. Update the roles assertion that
     expects hangover_ms == 700. Existing tests that already add an extra
     speech frame after start must still pass.
Out of scope: barge-in, AEC, uplink-gate changes, coach prompt changes,
              PTT behaviour, latency measurements, PROJECT_STATUS.md, HANDOFF.md.
Docs: docs/03 §2.3 and §4 end-of-speech row, docs/08 §2 mermaid hangover note:
      one timer, 2000 ms [E]. Say the old ~700 ms figure (and the doubled
      wait) cut off thinking pauses. DECISIONS.md section C: one
      ACCEPTED-AGENT bullet dated 2026-11-19, owner may veto. Mark this task
      done in the P1 table with the pytest count.
Verify: export PATH="$HOME/.local/bin:$PATH" UV_PYTHON="$HOME/.local/bin/python3.12"
        timeout 180 uv run pytest -q -p no:cacheprovider
        uv run ruff check backend/app/providers/vad_silero.py backend/app/providers/vad_segment.py backend/app/providers/models_config.py
        pgrep -af pytest empty afterwards.
        Commit (D-12) after tests pass:
        fix(voice): keep listening through a thinking pause (T-036)
        Body: why (one silence timer, 2000 ms [E], no barge-in).
        Never --no-verify. Explicit paths only. No personal data.
```

## Phase PL — Platform (several clients, deployed backend, swappable providers)
> D-14 (owner 2026-12-06). Order follows ROADMAP PL. Code tasks: implementer **Cursor model** (`composer-2.5`, D-10). `local-offline` behaviour and all P1 tests must stay green after every task. One `doing` at a time. T-034 is owner-closed (2026-12-10).

| ID | Task | Req/Decision | Owner | Depends | Status |
|---|---|---|---|---|---|
| T-037 | Platform design pass: DECISIONS D-14…17 + ADR-016…019; doc 04 NFR scope + NFR-014…018, FR-083; docs 07–12 PL sections; ROADMAP PL; rules/skills profile-scoped; PL task list | D-14 | agent (docs) | — | **done** 2026-12-06 |
| T-038 | Settings v2: deployment `profile` field + env overrides (`ENGLISH_COACH_*`), loopback check only in `local-offline`, configurable `models.yaml` path, secrets by env reference | NFR-015, D-14 | agent (`composer-2.5`) | T-037 | **done** 2026-12-07 — `4d471ab`; ruff clean, **504** passed + 1 skipped |
| T-039 | `models.yaml` v2 role schema + typed loader (Pydantic); remove raw YAML reads in `conversation/engine.py`, `analysis/grammar.py`, `models_config.py`; same values, no behaviour change | NFR-016, ADR-016 | agent (`composer-2.5`) | T-038 | **done** 2026-12-07 — `b388030`; **512** passed + 1 skipped; ruff clean; run_evals locked S2/S3 PASS |
| T-040 | Provider registry: providers built from injected role config; entry key (provider, model, endpoint) — `analysis_llm` honours its own model; capability declarations for current local providers | NFR-016, ADR-016 | agent (`composer-2.5`) | T-039 | **done** 2026-12-07 — provider_registry + entry keys; **519** passed + 1 skipped `[M]`; ruff clean |
| T-041 | Neutral LLM contract: `LLMOptions` + `extra`, `Usage`, optional `prewarm`, structured-output abstraction; Ollama adapter; engine/grammar/review read capabilities, not Ollama fields | NFR-016, ADR-016, ADR-004 | agent (`composer-2.5`) | T-040 | **done** 2026-12-07 — neutral LLMOptions/Usage; engines use capabilities; **521** passed + 1 skipped `[M]`; ruff clean; locked evals replay PASS |
| T-042 | Egress policy: offline guard → allow-list from configured providers; `local-offline` stays loopback-only; `/health` reports profile + provider per role instead of `offline=True` | NFR-001, NFR-003, D-14 | agent (`composer-2.5`) | T-040 | **done** 2026-12-07 — egress allow-list + health profile/providers; **529** passed + 1 skipped `[M]`; ruff clean; frontend **71** tests |
| T-043 | ModelManager split: local pool (budget/LRU) + remote clients (limits, timeout, retry, breaker); remove process-wide `use_profile`; VAD instance per stream | ADR-019, ADR-005 | agent (`composer-2.5`) | T-041 | **done** 2026-12-07 — `72eab67`, `b3ee0af`; **532** passed + 1 skipped `[M]`; ruff clean |
| T-044 | First remote LLM provider behind optional dep group `cloud` (vendor chosen at brief time); conformance tests on recorded responses; no live paid calls in CI | NFR-016, NFR-002 | agent (`composer-2.5`) | T-042, T-043 | **done** 2026-12-07 — `278c3ee`; OpenAI chat from role config; **542** passed + 1 skipped `[M]`; ruff clean |
| T-045 | Evals per provider (`run_evals --role --provider`) + analysis capability fallbacks (doc 08 §10) recorded in checkpoints | NFR-007, NFR-016 | agent (`composer-2.5`) | T-044 | **done** 2026-12-07 — `613f4e1`; locked pairs only; **547** passed + 1 skipped `[M]`; ruff clean |
| T-046 | Per-user data: migration 003 (`user`, `user_id` everywhere), scoped Learner/recurrence/retention/export/delete queries, local auto-user; two-user isolation tests | NFR-017, ADR-018, FR-083 | agent (`composer-2.5`) | T-043 | **done** 2026-12-07 — `61485e8`; migration 003; **551** passed + 1 skipped `[M]`; ruff clean |
| T-047 | Auth for `hosted`: sign-in, access/refresh tokens, WS ticket, per-resource checks, configurable Host/Origin/CORS, rate limits | NFR-003, NFR-018, FR-083 | agent (`composer-2.5`) | T-046, D-17 ✓ | **done** 2026-12-07 — `ddc42d0`, `11a6a0d` (559 passed + 1 skipped) |
| T-048 | API v1 + WS v1: `/api/v1`, `/meta`, OpenAPI + WS schema snapshot test, `hello`/resume, codec negotiation, idempotency keys, absolute URLs; generated TS/Dart clients | NFR-014, ADR-017 | agent (`composer-2.5`) | T-046 | **done** 2026-12-07 — `addc2a6`; **572** passed + 1 skipped `[M]`; ruff clean |
| T-049 | Turn audio upload over HTTP + decode at ingest; blob-store interface (files / object storage) | NFR-014, ADR-017, D-16 | agent (`composer-2.5`) | T-048 | **done** (`f86154b`, **581** passed + **1** skipped `[M]`) |
| T-050 | Runtime split: worker entrypoint, per-user live slot, scheduled retention, migration CLI step | ADR-019, NFR-015 | agent (`composer-2.5`) | T-046 | **done** 2026-12-07 — `a26ef8c`, `dc0440b`; **589** passed + 1 skipped `[M]`; ruff clean |
| T-051 | Hosted S3-compatible audio store (Postgres + `tsvector` already shipped in T-056) | D-16, NFR-015 | agent (`composer-2.5`) | T-050, D-16 ✓ | **done** — **598** passed + **1** skipped `[M]`; ruff clean |
| T-052 | Web client on v1 + auth; web UI served apart from the API in `hosted`; token injection kept for `local-offline` only | NFR-014, ADR-017 | agent (`composer-2.5`) | T-047, T-048 | done (599 pytest) |
| T-053 | Hosted Compose: one image, API + worker + Postgres + MinIO + Caddy, env-only secrets, migrate-then-ready smoke | NFR-015, D-15 | agent (`composer-2.5`) | T-050, T-051, D-15 ✓ | **done** 2026-12-07 — `b9f712a`; `bash scripts/compose_smoke` exit 0 `[M]` |
| T-058 | Encrypted Postgres backup, least-privilege DB role, CI image build, deploy runbook (TLS publish, key rotation) | NFR-015, doc 11 §6 | agent (`composer-2.5`) | T-053 | **done** 2026-12-08 — `33c87e9`; `compose_smoke` exit 0 `[M]`; `scripts/backup` decrypt contains `alembic_version` `[M]`; ruff clean |
| T-054 | Flutter Android client skeleton (`mobile/`): generated Dart client, sign-in, Talk (PCM capture/playback, resume), Review, account deletion | NFR-014, FR-083 | agent (`composer-2.5`) | T-048, T-049, T-047 | **done** 2026-12-08 — `2ba98ca`, `049989e`; `flutter test` 14 passed `[M]`; OpenAPI client pytest + ruff clean. Token memory-only amended by D-20 / T-106 |
| T-106 | Flutter: persist refresh in OS keystore; restore session on cold start | FR-083, NFR-014, D-20 | agent (`composer-2.5`) | T-054, T-102, D-20 | **done** 2026-12-17 — keystore `coach.refresh`; restore on cold start; 401 clears vault, 5xx keeps it; `flutter test` **44** `[M]`; no device run |
| T-107 | Wire Google Sign-In (web + Flutter); JWKS verify; local-offline `/auth/google` | FR-083, NFR-014, D-21 | agent (`composer-2.5`) | T-047, T-102, D-21 | **done** 2026-12-17 — HMAC+RS256 JWKS v1 certs; local-offline google 401 not 404; Flutter `google_sign_in` 6.3 + baked local API/Web client defaults + `web/` GIS meta; pytest auth/offline/jwks **37** `[M]`; flutter **50**; frontend **105** Vitest; ruff clean; no live Google |
| T-108 | GET/PATCH `/me` + `POST /auth/password`; local-offline GET/PATCH `/me`; OpenAPI clients | FR-084, D-22, ADR-032 | agent (`composer-2.5`) | T-102, T-107, D-22 | **done** |
| T-109 | Flutter Settings: You + Learning + existing sign-out/delete | FR-001, FR-084, NFR-014 | agent (`composer-2.5`) | T-108 | **done** 2026-12-17 — You + Learning on Settings; `flutter test` **57** `[M]`; no device run |
| T-110 | Web Settings: You + Learning on `/settings/` | FR-001, FR-084, NFR-014 | agent (`composer-2.5`) | T-108 | **done** 2026-12-17 — You + Learning above facts/models/export/delete; frontend **109** Vitest + typecheck + build `[M]` |
| T-111 | Flutter logout stays on login (no Google silent re-auth) | FR-083, NFR-014 | agent (`composer-2.5`) | T-107, T-109 | **done** 2026-12-17 — shared GIS instance + `AppState.logOut`; `flutter test` **65** `[M]` |
| T-112 | Flutter web Talk: Web Audio playback + mic (no flutter_pcm_sound crash) | NFR-014, FR-010 | agent (in-session Cursor model) | T-054, T-107 | **done** 2026-12-18 — `WebPcmPlayback`; `record` echoCancel; Permissions-Policy; `flutter test` **67** `[M]` |
| T-113 | Review live-use: refresh on fetchReview; deleted report without Retry; analysis % on Review | FR-026, NFR-014 | agent (`composer-2.5`) | T-029, T-054, T-112 | **done** |
| T-114 | Practice run UX: Leave ends and leaves; resume in-progress run; typed Continue; Previous before first attempt | FR-051, NFR-014 | agent (`composer-2.5`) | T-080, T-079, T-075 | **done** |
| T-115 | Session handoff: pause / Continue / Start this instead (abandon) so a leftover active session does not block Talk, scenarios, or practice | FR-085, NFR-014, D-23, ADR-033 | agent (`composer-2.5`) | T-114 | **done** 2026-12-18 — `bc7ca4a`; 409 SESSION_ACTIVE extras; replace_active=abandon; POST /sessions/{id}/abandon; web + Flutter sheet |
| T-116 | Flutter MCQ Continue posts the selected choice (T-114 controller regression); widget + Vitest coverage | FR-051, NFR-014 | agent (`composer-2.5`) | T-114 | **done** 2026-12-18 — `_submitItem` uses `_answer` when `choices` non-empty; **12** Flutter `[M]` + **2** Vitest MCQ cases; web unchanged |
| T-117 | Practice item step shows error-spot sentence + instructions; ladder hint on retry (not leaked on GET next) | FR-051, NFR-014 | agent (`composer-2.5`) | T-116 | **done** |
| T-118 | Practice typed items: show transform source sentence; retry keeps Submit (do not wipe a correct retry) | FR-051, NFR-014 | agent (`composer-2.5`) | T-117 | **done** 2026-12-19 |
| T-120 | Spoken practice: typed JSON submits while ASR-B is up (no 409 audio-required) | FR-052, D-24 | agent (`composer-2.5`) | T-118 | **done** 2026-12-19 — typed `speak_guided` uses `score_spoken_transcripts`; typed `speak_free` no observation; **13** practice spoken pytest `[M]` |
| T-121 | Speak-guided form clues + G4 hints; empty hint never shown | FR-053 | agent (`composer-2.5`) | T-120 | **done** 2026-12-19 — form-clue ladder; G4 speak_guided hints; empty hint fallback; **37** engine/guard pytest `[M]` |
| T-122 | HTTP `create_run` loads personal error-spot items (FR-056) | FR-056 | agent (`composer-2.5`) | T-073 | **done** 2026-12-19 — resolve from review `personal_item` + source observation; **44** engine/API pytest `[M]` |
| T-123 | LLM propose unique practice items at create_run; seeds fallback | FR-086, ADR-034, D-25 | agent (`composer-2.5`) | T-121, T-122 | **done** 2026-12-19 — `PracticeProposer` at create_run, wired in `create_app`; fail closed to seeds; **80** pytest slice `[M]` |
| T-056 | `local-offline` on PostgreSQL (D-18): URL from env, psycopg driver, dialect-safe storage code, `tsvector` search instead of FTS5, Alembic on Postgres, tests on per-test Postgres schemas, docs + README | D-18, NFR-001, NFR-008 | agent (`composer-2.5`) | T-037 | **done** 2026-12-06 — `0cd3cda`, `3b9bda7`, `44275b2`; ruff clean, **479** passed + 1 skipped `[M]`; app boot on default URL: `/api/health` 200, DB at 002. `app.sqlite` untouched, not migrated. Review fixed: test teardown killed all DB connections; missing trailing newlines; misleading FTS5 warning |
| T-055 | PL exit verify: evals per provider set, latency over mobile network, isolation/security review, load test, Play Store checklist | PL exit, NFR-014…018 | agent+owner | T-051…T-054, T-058 | **open** — evidence `evals/reports/t055-pl-exit-2026-12-08.md`. Exit not closed. Code gaps closed through T-063. No load-test script (no concurrency NFR). Still owner: device/TLS, live Compose smoke, Play Store. |
| T-059 | Privacy allow-list: `mobile/lib/audio/*.dart` is source (T-054) and fails `test_git_tracks_no_personal_or_model_artifacts`. Allow that prefix only. | doc 11 §4 | agent (`composer-2.5`) | T-054 | **done** 2026-12-08 — `_MOBILE_AUDIO_UI_PREFIX` `mobile/lib/audio/` in `test_repo_privacy.py`. **599** passed + **1** skipped `[M]`; ruff clean. |
| T-060 | Pytest for hosted `DELETE /api/me`: 204, other user kept, refresh revoked, live session 409, `local-offline` 404 | FR-083, doc 11 §6 | agent (`composer-2.5`) | T-047, T-050 | **done** 2026-12-08 — `test_auth.py` **14** passed `[M]`; ruff clean. No product change. |
| T-061 | Two-user HTTP tests for review, jobs, audio, turn upload, and facts. Scope a handler only when its new test shows a leak | NFR-017, ADR-018 | agent (`composer-2.5`) | T-060 | **done** 2026-12-08 — `test_user_a_cross_user_review_jobs_audio_turns_facts` in `test_auth.py`. **15** passed `[M]`; ruff clean. Product: `GET /jobs/{id}` passes `user_id` into `JobRunner.get`. |
| T-062 | Smoke `fake` LLM+TTS and one scripted text turn in `compose_smoke` (no `end`) | NFR-015, ADR-020 | agent (`composer-2.5`) | T-053 | **done** 2026-12-08 — fake provider + `deploy/models.smoke.yaml`; `compose_smoke` sets smoke env; `scripts/compose_smoke_ws.py`; **4** unit tests + ruff green `[M]`; Compose not run (Docker down) |
| T-063 | Hosted `usage` rows, 600 s session cap, `GET /api/v1/me/usage` alert | NFR-018, ADR-021 | agent (`composer-2.5`) | T-062 | **done** 2026-12-08 — migration 006 `usage`; hosted non-loopback `Usage` rows from conversation LLM; session cap (default 600 s, env `ENGLISH_COACH_SESSION_CAP_S`, 0 off); `GET /api/v1/me/usage` bearer + alert log once; **8** tests `test_usage_cap.py` + ruff green `[M]`. Compose smoke not re-run (Docker down). |
| T-064 | GitHub shows only ahmedasif11. New commits drop the Cursor co-author trailer. `.cursor/` stays on disk and leaves the published tree | D-12 | owner + agent | — | **done** 2026-12-08 — exact-line hook missed later `Grok Build` trailer; T-119 |
| T-119 | New commits never carry `cursoragent@cursor.com` (any display name). GitHub attribution policy in coach-commit + git-workflow. No history rewrite | D-12 | agent (`composer-2.5`) | T-064 | **done** 2026-12-19 — hook matches any display name; `test_commit_msg_hook.py` **4** passed `[M]`. GitHub history not rewritten |
| T-065 | Optional catalog topic on a conversation: `session.topic_id`, `POST /sessions`, one `TOPIC:` line in the brief | FR-020, ADR-022 | agent (`composer-2.5`) | T-063 | **done** 2026-12-08 — migration 007, `content/topics/packs.yaml`, brief TOPIC line; no UI |

### Later — not in the current sequence
> Do not start these before the one-week Play Store submission. Not part of the T-038…T-055 order.

| ID | Task | Req/Decision | Owner | Depends | Status |
|---|---|---|---|---|---|
| T-057 | Evaluate LangChain or LiteLLM so any LLM (Ollama, OpenAI, Anthropic/Claude, others) swaps by config without a custom client per vendor. **Now:** `LLMProvider` in `backend/providers/base.py`, Ollama in `llm_ollama.py`, OpenAI-compatible in `llm_openai.py`, selected by `ENGLISH_COACH_LLM_PROVIDER`. **Why:** less custom code per vendor, many vendors already supported. **Tradeoff:** a new dependency, and its HTTP stack may bypass or fight the offline guard in `backend/core/offline.py`. | NFR-016, ADR-016 | agent | after Play Store submission (T-055) | **todo** — deferred; do not start until after the one-week Play Store submission |

### Brief — T-038 Settings v2 (profile + env)
```
T-038 Settings v2
What:        Settings gain `profile: local-offline | hosted` and env overrides; the loopback host rule applies only in local-offline. Behaviour in local-offline unchanged.
Requirements: NFR-015, NFR-001, NFR-003     Decisions/ADRs: D-14, ADR-016
Docs to read: doc 07 §9; doc 10 §7, §10 (config sketch); doc 11 §4, §6
Workflow:    coach-implement, Agent mode; coach-verify after
Files/components touched: backend/app/core/config.py, backend/app/providers/util.py (models_yaml_path), config/app.yaml, backend/tests/unit/test_config.py, backend/tests/integration/test_offline_runtime.py (assert local-offline still rejects 0.0.0.0)
Out of scope: models.yaml schema (T-039), egress allow-list (T-042), auth, any route change
Verify:      uv run pytest -q && uv run ruff check . — all green; new tests: hosted allows 0.0.0.0, local-offline still raises; ENGLISH_COACH_MODELS_CONFIG and ENGLISH_COACH_PROFILE overrides work; secrets only as env-var names, never values in YAML
Depends on:  T-037        Risks: silently loosening the loopback rule — default must stay local-offline
```

### Brief — T-039 models.yaml v2 + typed loader
```
T-039 models.yaml v2
What:        Per-role `{provider, model, endpoint, credentials_env, options, fallback}` validated by Pydantic; one loader used by registry, engine, grammar, review. P0 notes move to comments or docs/research.
Requirements: NFR-016     Decisions/ADRs: ADR-016, ADR-013 (num_ctx/keep_alive move to options)
Docs to read: doc 10 §10; doc 08 §7, §10
Workflow:    coach-implement, Agent mode
Files/components touched: config/models.yaml, backend/app/providers/models_config.py, backend/app/models_mgr/registry.py (load_manager_yaml), backend/app/conversation/engine.py (_conversation_num_ctx), backend/app/analysis/grammar.py (load_grammar_runtime) + tests
Out of scope: provider construction (T-040); changing any model, threshold or prompt
Verify:      pytest + ruff green; test that v2 YAML yields the same effective values as today (num_ctx 4096, keep_alive 30m, voice af_sarah, temperatures [0.0,0.5,0.5]); no module other than the loader opens models.yaml (grep test)
Depends on:  T-038        Risks: S3 eval numbers depend on unchanged LLM options — run scripts/run_evals (locked gates) after
```

### Brief — T-040 Provider registry
```
T-040 Provider registry
What:        Replace `_default_create` with a name → factory registry; providers receive their role config (no load_models_roles() in constructors); entry key from (provider, model, endpoint) so analysis_llm uses its own configured model; local providers declare capabilities.
Requirements: NFR-016, NFR-010     Decisions/ADRs: ADR-016, ADR-005
Docs to read: doc 10 §2, §10; doc 08 §7, §10
Workflow:    coach-implement, Agent mode
Files/components touched: backend/app/models_mgr/registry.py, backend/app/providers/{base,llm_ollama,asr_parakeet,tts_kokoro,vad_silero,asr_wav2vec2}.py, backend/app/models_mgr/workers/client.py, tests (test_model_manager, test_providers_adapters)
Out of scope: LLMOptions changes (T-041); remote providers (T-044); ModelManager split (T-043)
Verify:      pytest + ruff green; test registering a fake provider by name via config only, with no edit to routes/engine; test analysis_llm with a different model gets a different entry; same model shares one entry (RAM charge once)
Depends on:  T-039        Risks: two Ollama entries for one runner would double-charge RAM — share by endpoint+model
```

### Brief — T-041 Neutral LLM contract
```
T-041 Neutral LLM contract
What:        LLMOptions = temperature, max_tokens, seed?, stop?, extra; normalised Usage replaces last_stream_stats; prewarm optional by capability; structured output via provider (schema or prompt+parse). Ollama maps num_ctx/keep_alive/think from extra/options.
Requirements: NFR-016, NFR-007     Decisions/ADRs: ADR-016, ADR-004, ADR-013
Docs to read: doc 08 §2, §4.1, §10; doc 10 §2, §10
Workflow:    coach-implement, Agent mode; coach-verify (evals) after
Files/components touched: backend/app/providers/{base,llm_ollama,fakes}.py, backend/app/conversation/engine.py, backend/app/analysis/{grammar,review}.py + tests
Out of scope: new vendors; prompt text changes
Verify:      pytest + ruff green; scripts/run_evals locked gates unchanged (GEC precision ≥ 0.85); engine/grammar/review import no Ollama-specific names (grep test); fake provider without seed/prewarm runs the full analyze pipeline with fallbacks recorded
Depends on:  T-040        Risks: latency regression if prewarm stops firing for Ollama — check per-turn prompt_eval_count in a short local session
```

### Brief — T-042 Egress allow-list
```
T-042 Egress allow-list
What:        The socket guard allows outbound TCP only to loopback plus hostnames taken from configured provider endpoints. `local-offline` refuses any non-loopback host at startup and installs the guard with an empty extra list. `GET /api/health` reports the deployment profile and the effective provider name per role, and drops `offline`.
Requirements: NFR-001, NFR-003     Decisions/ADRs: D-14, ADR-016
Docs to read: doc 07 §9 (network row); doc 10 §5 health row, §8, §10; doc 11 §4, §6; doc 04 NFR-001/003
Workflow:    coach-implement, Agent mode; implementer `composer-2.5` (D-10). A non-Composer session does not write this code. coach-verify, then coach-docs-handoff.
Files/components touched:
  backend/core/offline.py — add egress host collection; do not change the socket patch (connect, connect_ex, create_connection, AF_UNIX passthrough, DNS expand of extra hosts)
  backend/main.py — install the guard from that list, not from a bare llm_egress_hosts() call
  backend/providers/llm_select.py — llm_egress_hosts() stays the OpenAI hostname helper; only the new collector calls it, and only in `hosted`
  backend/api/schemas.py, backend/api/rest.py — HealthResponse
  frontend/src/api/types.ts, client.test.ts, components/SetupScreen.tsx, SetupScreen.test.tsx, SettingsScreen.test.tsx — drop `offline`; badge reads profile
  tests: backend/tests/unit/test_offline.py, test_llm_select.py, test_main.py, test_api_rest.py; backend/tests/integration/test_offline_runtime.py
Out of scope:
  ModelManager split, remote retry/breaker (T-043); a new vendor adapter (T-044); auth, CORS, TLS (T-047, T-053)
  network-namespace / `docker --network none` E2E (doc 12; still unbuilt)
  database host check (already loopback, D-18); changing shipped models.yaml values
  ASR worker (`install_offline_guard()` with no extras — local weights only)
  backend/app/ (stale tree)
Allow-list (no new mechanism):
  Hosts = urlparse.hostname of each role endpoint, plus the OpenAI base host when profile is `hosted` and ENGLISH_COACH_LLM_PROVIDER=openai. Missing endpoint adds nothing. Loopback (localhost, ::1, ipaddress.is_loopback) is already allowed by the guard and is not an extra host.
  `local-offline`: any non-loopback host → ConfigError before install; extra_hosts=(). This includes ENGLISH_COACH_LLM_PROVIDER=openai and a non-loopback role endpoint. Today main.py passes llm_egress_hosts() in every profile — that must stop.
  `hosted`: extra_hosts = those non-loopback names only. Every other destination still raises OfflineViolation.
Health (do not reuse models.profile — that field is the RAM profile `live`/`analysis`):
  Remove `offline`. Add top-level `profile`: settings.profile (`local-offline` | `hosted`). Add `providers`: {role → effective provider name}, the same names `_effective_provider_name` already uses (env override for the two LLM roles, else YAML `provider`). `version`, `models`, `jobs` unchanged.
  Setup badge: `local-offline` → "Offline ready"; `hosted` → "Hosted". Same section; no layout change.
Verify:      `uv run pytest -q` and `uv run ruff check .` green. In `frontend/`: `pnpm typecheck && pnpm test`. New cases: shipped `local-offline` blocks 203.0.113.1 and allows 127.0.0.1; health.profile is `local-offline`, providers.conversation_llm is `ollama`, no `offline` key. `local-offline` + openai env, and `local-offline` + a non-loopback endpoint, each raise ConfigError and do not widen the guard. `hosted` + one non-loopback endpoint allows that host and still blocks 203.0.113.1. No live paid call.
Depends on:  T-038, T-040        Risks: leaving llm_egress_hosts() on the local-offline path; naming the deployment profile `models.profile` (that key is the RAM profile)
```

### Brief — T-043 ModelManager split
```
T-043 ModelManager split
What:        One ModelManager. Local models stay in a RAM pool (budget + LRU). A role whose endpoint host is not loopback is a remote client (limit, timeout, one retry, breaker) and is not charged against that budget. `use_profile` is gone, so analysis no longer blocks a held live role. Each `acquire("vad")` gets its own VAD instance.
Requirements: NFR-005, NFR-006, NFR-016     Decisions/ADRs: ADR-019, ADR-005, D-14
Docs to read: DECISIONS ADR-019; doc 07 §9 (local pool / remote clients); doc 08 §7 and §10 (VAD local only); doc 10 §2 VAD note, §8 retry-once; backend/models_mgr/{manager,registry}.py; backend/core/offline.py loopback rule
Workflow:    coach-implement, Agent mode; implementer `composer-2.5` (D-10). A non-Composer session does not write this code. coach-verify, then coach-docs-handoff.
Files/components touched:
  backend/models_mgr/manager.py — drop the profile gate and `use_profile`; local pool; VAD instances; health
  backend/models_mgr/remote.py — new RemotePolicy + wrapper (new file)
  backend/core/offline.py — only if the loopback helper must be called from the manager (no second definition)
  backend/jobs/analyze.py, backend/analysis/grammar.py, backend/analysis/review.py — delete use_profile save/restore; keep acquire/release
  tests: backend/tests/unit/test_model_manager.py, test_asr_worker.py, test_review_stage.py
  Do not edit backend/app/ (stale tree).
Out of scope:
  a new vendor, the `cloud` extra, live paid calls, a `fallback:` YAML key (T-044)
  per-user data (T-046); worker process split, migrations-as-deploy, retention schedule (T-050)
  lifting the one-live-socket limit (doc 10 §6 SESSION_BUSY stays; T-050 owns multi-user live slots)
  changing shipped models.yaml values, budgets, or entry keys
  WS, REST, or frontend
Rules:
  Local vs remote. A role is remote only when `endpoint` is set and its hostname fails the T-042 loopback rule (localhost, ::1, ipaddress.is_loopback). No endpoint, or a loopback endpoint (shipped Ollama), stays in the local pool. A remote `vad` role raises ConfigError when the manager is built (doc 08 §10). Shipped YAML is all loopback, so `local-offline` never builds a remote client.
  Local pool. One ceiling: budgets_mb["live"] (`live_stack_target`, 6500). `analysis_sequential_max` stays in the YAML and is not a second gate. Any role may be acquired while another is held. Idle loaded entries are LRU-evicted until the new entry fits; an entry with refcount > 0 is never evicted. If it still does not fit → ModelUnavailable with retryable=True. Same entry key (the shared Ollama LLM) is one RSS charge. `initial_profile` may stay on the constructor and must be ignored (no gate, no error).
  health(). Keep the `profile` key so GET /api/health still has models.profile; set it to the constant "unscoped" (it is not the deployment profile and not live/analysis). Per role add `placement`: "local" | "remote". Remote roles contribute 0 to charged_mb. `budget_mb` is the live ceiling.
  Remote client (backend/models_mgr/remote.py). Defaults live on one dataclass so tests inject them. Labelled [E] because ADR-019 names the mechanisms and gives no numbers: max_in_flight 2, max_retries 1 (doc 10 §8 retry once; two attempts total), backoff_s 0.5, breaker_failures 3, breaker_reset_s 30. Retry only ProviderTimeout and ProviderUnavailable. Other exceptions propagate. Consecutive failures are per entry key. While the breaker is open, the call raises ProviderUnavailable and does not touch the provider; after breaker_reset_s one trial is allowed; a success closes it. Tests pass backoff_s=0. No HTTP. No fallback route.
  VAD. `acquire("vad")` calls the factory once per acquire and returns that instance. Two held handles do not share segment state (feed on one does not move the other). Charge est_rss_mb once per loaded instance. Other roles still share one provider object per entry key. Releasing the last handle does not unload; eviction and shutdown do, as today.
  Call sites. jobs/analyze.py, analysis/grammar.py, analysis/review.py drop every use_profile and the health()["profile"] save/restore. Acquire failure stays ModelUnavailable / ProviderUnavailable and the existing skip/template paths stay. Do not change job retry counts.
  Tests to rewrite, not keep green by leaving use_profile:
    test_model_manager.py — delete profile-switch cases. Add: held asr_a does not stop acquire("analysis_llm") when the shared LLM entry fits; a held local entry is not evicted when a new role does not fit (ModelUnavailable retryable=True); an idle local entry is evicted when the new role needs the room; two vad acquires are different objects.
    test_asr_worker.py — the "switch to live unloads the worker" case becomes: release asr_b, then acquire a local role whose est_rss does not fit beside it, and assert the child pid is gone.
    test_review_stage.py test_review_unavailable_profile_uses_template — fail acquire("analysis_llm") with ModelUnavailable and still expect summary_source "template".
    New test_remote_client.py (fakes only): a non-loopback endpoint is placement "remote" and charged_mb stays 0; the third concurrent call waits; one ProviderTimeout then success performs two attempts; three failures open the breaker and the next call does not hit the provider.
Verify:      `uv run pytest -q` and `uv run ruff check .` green. No live paid call. Grep of backend/ (excluding backend/app/) finds no `use_profile`. Shipped local-offline still shares one LLM entry and still evicts an idle model that does not fit.
Depends on:  T-041        Risks: charging a remote role against the 6500 MB ceiling; leaving a use_profile call that blocks asr_a; sharing one VAD instance across handles; treating models.profile as the deployment profile
```

### Brief — T-044 First remote LLM (OpenAI chat)
```
T-044 First remote LLM (OpenAI chat)
What:        A hosted role with provider openai is built from that role's model, endpoint, and credentials_env, and it passes the LLM protocol on a recorded HTTP response. No new package. No live paid call. local-offline still refuses a non-loopback host.
Requirements: NFR-016, NFR-002     Decisions/ADRs: ADR-016, D-14
Docs to read: ADR-016; doc 08 §10 (LLM role may be a chat API); doc 10 §10 role sketch; doc 12 provider-conformance row; backend/providers/{llm_openai,llm_select,provider_registry}.py
Workflow:    coach-implement, Agent mode; implementer `composer-2.5` (D-10). A non-Composer session does not write this code. coach-verify, then coach-docs-handoff.
Vendor (chosen here): OpenAI Chat Completions, provider name `openai`, client `OpenAICompatibleLlmProvider` (already in the tree, httpx). Not Gemini, not Anthropic, not the official `openai` package. A second HTTP stack can bypass the socket guard (T-057). httpx stays a core dependency because Ollama uses it.
Files/components touched:
  backend/providers/llm_select.py — effective provider and entry key
  backend/providers/provider_registry.py — `_factory_openai` reads the role
  backend/providers/llm_openai.py — only if a recorded-response case needs a small gap filled
  backend/tests/unit/test_llm_openai.py, test_llm_select.py, test_provider_registry.py
  pyproject.toml — optional group `cloud` (see Rules). Do not edit uv.lock unless the group forces it.
  Do not edit backend/app/. Do not stage `Untitled`.
Out of scope:
  per-provider eval gates (T-045); a `fallback:` route; Gemini/Anthropic; LangChain/LiteLLM (T-057)
  changing shipped config/models.yaml (it stays ollama on loopback)
  engines, grammar prompts, WS, REST, frontend
  scripts/run and scripts/bootstrap must not gain `--group cloud`
Rules:
  Selection. `ENGLISH_COACH_LLM_PROVIDER`, when set, still wins for both LLM roles (ollama or openai only). When it is unset, the role's own `provider` is used. Shipped YAML is ollama, so the unset path stays ollama.
  Construction. The provider class does not read the environment. The factory passes model, endpoint, and api key in.
    Env override openai: model from ENGLISH_COACH_LLM_MODEL or OPENAI_MODEL, else gpt-4o-mini; endpoint from OPENAI_BASE_URL, else https://api.openai.com/v1; key from OPENAI_API_KEY. Do not send the YAML Ollama model name to OpenAI.
    YAML provider openai (env unset): model and endpoint come from the role. Empty endpoint is ConfigError. Key comes from the env var named by credentials_env, else OPENAI_API_KEY. Missing key is ConfigError at build, not at import.
  Entry key for an openai role is provider_entry_key("openai", that model, that endpoint). Do not run parse_ollama_model on it.
  local-offline. A non-loopback endpoint, and ENGLISH_COACH_LLM_PROVIDER=openai, still raise ConfigError before the guard installs (T-042). Do not weaken those tests.
  cloud group. Add `cloud = []` under [dependency-groups] with a comment that the OpenAI client uses core httpx and the group is intentionally empty. If `uv lock` rejects an empty group, delete the group and do not add a package.
  Conformance (recorded only, httpx.MockTransport or a fixture body). No socket to api.openai.com. Cover: non-stream text; stream deltas then [DONE]; json_schema response_format; seed and stop copied onto the body; vendor keys such as num_ctx are not sent; usage prompt_tokens/completion_tokens land on Usage; timeout raises ProviderTimeout; HTTP error raises ProviderUnavailable; prewarm sends max_tokens 1. Existing tests that already assert these stay; do not duplicate them.
Verify:      `uv run pytest -q` and `uv run ruff check .` green. A test builds an openai role from YAML fields without ENGLISH_COACH_LLM_PROVIDER and without a network call. Grep shows no `import openai` and no live api.openai.com client in tests (MockTransport is fine).
Depends on:  T-042, T-043        Risks: effective_llm_provider_name ignoring the YAML provider, so a hosted openai role still builds Ollama; putting the official SDK on the default install
```

### Brief — T-045 Evals per provider
```
T-045 Evals per provider
What:        `scripts/run_evals --role --provider` replays the locked gate that belongs to that pair, and refuses a pair that has no locked gate, without calling a model. Analysis records a missing ASR `verbatim` or `word_confidence` capability in the job checkpoint and follows doc 08 §10.
Requirements: NFR-007, NFR-016     Decisions/ADRs: ADR-016, ADR-004, D-13
Docs to read: doc 08 §10 capability table; doc 12 §1 provider-conformance row and §2 as-built; evals/harness.py parse_args; backend/jobs/analyze.py stage 2; backend/analysis/grammar.py provider_fallbacks
Workflow:    coach-implement, Agent mode; implementer `composer-2.5` (D-10). A non-Composer session does not write this code. coach-verify, then coach-docs-handoff.
Files/components touched:
  evals/harness.py, tests/evals/test_harness.py, evals/README.md (≤8 added lines)
  backend/jobs/analyze.py — stage 2 fallback list and the verbatim skip
  backend/analysis/pipeline.py — copy provider_fallbacks onto the stage 3 result
  backend/analysis/grammar.py — cap findings when word_confidence is listed
  backend/tests/unit/test_divergence_gate.py or test_grammar_stages.py — one test each
  Do not edit backend/app/. Do not stage Untitled. Do not edit the locked spike JSON files.
Out of scope:
  a new gold run, a live OpenAI or Ollama call, retuning thresholds, pronunciation
  LLM fallbacks already stored as stage-4 provider_fallbacks (seed, structured_output, prewarm) — leave that code
  the YAML fallback: key (not this task)
Rules:
  Default CLI (no --role and no --provider) is unchanged: both locked gates, exit 0 on the current files, no socket. Existing harness tests stay green.
  --role and --provider are accepted only together. One without the other exits 2.
  Pairs that replay locked evidence, and nothing else:
    analysis_llm + ollama → the S3 confirmed-edit precision gate only (the locked file is qwen3:4b-instruct). Recall printed, not a gate.
    asr_a + parakeet → the S2 filtered surfacing gate for engine sherpa-parakeet-tdt-0.6b-v2-int8 only (≥ 0.70). False-candidate rate printed, not a gate.
  Any other pair (including analysis_llm + openai, asr_b + wav2vec2_worker, conversation_llm + ollama) exits 1 with a line "no locked eval" and does not open a socket and does not start Ollama.
  The report names the role and provider when the flags are set. No sentence text, no transcripts.
  ASR checkpoint. Read asr_b capabilities from the provider registry (shipped wav2vec2_worker declares verbatim and word_confidence, so the list is empty and stage 2 still acquires the worker).
    Missing verbatim: do not acquire asr_b. Every turn uses the existing skipped row with skip_reason no_verbatim. Stage 2 result includes provider_fallbacks: ["verbatim"].
    Missing word_confidence: still transcribe. provider_fallbacks includes "word_confidence". Stage 6 sets every finding tier to suspected and appends word_confidence to demoted_by, even when span confidence is high.
    Stage 3 copies provider_fallbacks from stage 2.
  Tests monkeypatch or inject the capability lookup. No torch, no model files, no network.
Verify:      `uv run pytest -q` and `uv run ruff check .` green. `uv run python -m evals.harness` exits 0. `uv run python -m evals.harness --role analysis_llm --provider openai` exits 1 and does not contact the network. `uv run python -m evals.harness --role analysis_llm --provider ollama` exits 0.
Depends on:  T-044        Risks: changing the default harness so the locked replay fails; skipping ASR-B on the shipped wav2vec2 role, which declares verbatim
```

### Brief — T-046 Per-user data
```
T-046 Per-user data
What:        Every personal row belongs to a user. local-offline keeps a single auto-created user and needs no sign-in. A query for one user cannot read or delete another user's rows.
Requirements: NFR-017, FR-083     Decisions/ADRs: ADR-018, ADR-002, D-18
Docs to read: ADR-018; doc 09 §7 (migration 003 only); backend/storage/models.py; backend/learner/service.py promote_or_demote and delete_*; backend/storage/{export,retention}.py
Workflow:    coach-implement, Agent mode; implementer `composer-2.5` (D-10). A non-Composer session does not write this code. coach-verify, then coach-docs-handoff.
Files/components touched:
  backend/storage/migrations/versions/003_user_scope.py (new)
  backend/storage/models.py
  backend/learner/service.py, backend/storage/export.py, backend/storage/retention.py
  backend/api/rest.py — session start, export, session delete, delete-all use the auto-user
  backend/tests/unit/test_user_scope.py (new) plus existing tests that insert Profile(id=1)
  Do not edit backend/app/. Do not stage Untitled.
Out of scope:
  sign-in, tokens, CORS, rate limits (T-047)
  usage and refresh_token tables (doc 09 §7 lists them for later)
  object-storage keys, audio path layout (T-051)
  lifting the one-live-WebSocket limit (SESSION_BUSY stays; T-050)
  changing concept or model_asset (they stay global)
Rules:
  Migration 003, Postgres. New table user(id, created_at, display_email nullable, auth_subject nullable UNIQUE, deleted_at nullable). The migration inserts one user even when every personal table is empty. Existing personal rows get that user's id. Drop profile CHECK (id = 1). profile.user_id is NOT NULL and UNIQUE (one profile per user). Add user_id NOT NULL plus an index to profile_fact, session, observation, dispute, review, job. app_setting primary key becomes (user_id, key). turn has no user_id; it reaches the user through session. concept and model_asset are unchanged. Foreign keys point at user.id.
  Auto-user. Lifespan ensures that user exists (the migration row, or insert one if a test DB skipped it) and that a profile row exists for that user. local-offline routes do not take a user id from the client. They use that single user. Profile.id is a normal key, not forced to 1.
  Scope. promote_or_demote, review recurrence reads, retention sweep, export, session delete, and delete-all personal rows filter by user_id. Learner Model remains the only writer of observations. Session delete of user A returns 404 when the session belongs to user B.
  One active session per user in the database: starting a second session while that user already has status active returns 409. Two users may each have an active session. Do not change the WebSocket one-socket rule.
  Delete-all on local-offline deletes that auto-user's personal rows and audio files, then ensures an empty profile for the same user. Do not delete the user row. Do not VACUUM.
  Tests. backend/tests/unit/test_user_scope.py creates two users. User A's recurrence promotion does not see user B's analyzed sessions. Export of A does not contain B's session or fact. Deleting A's session leaves B's session. Retention sweep for A does not remove B's audio. Fix existing Profile(id=1) fixtures so they use the auto-user; do not keep the single-row check.
Verify:      `uv run pytest -q` and `uv run ruff check .` green. A test upgrades a database that already has migration 002 and still reads the old profile after 003, now owned by the migration user.
Depends on:  T-043        Risks: a recurrence or export query that still scans every session; VACUUM on a shared Postgres; keeping CHECK (id = 1)
```

### Brief — T-047 Hosted sign-in
```
T-047 Hosted sign-in
What:        In `hosted`, a verified Google identity gets this app's access token, a rotating refresh token, and a 60-second WebSocket ticket. Each request runs as that user. `local-offline` keeps the per-launch token and the auto-user.
Requirements: NFR-003, NFR-018, FR-083     Decisions/ADRs: D-17, ADR-018
Docs to read: DECISIONS D-17; doc 11 §6 rows for accounts and web origin; doc 09 §7 refresh_token sentence; backend/api/security.py
Workflow:    coach-implement, Agent mode; implementer `composer-2.5` (D-10). A non-Composer session does not write this code. coach-verify, then coach-docs-handoff.
Files/components touched:
  backend/storage/migrations/versions/004_refresh_token.py (new)
  backend/storage/models.py — RefreshToken
  backend/auth/ (new: tokens, google verifier seam, routes)
  backend/api/security.py — hosted host allow-list, CORS allow-list, bearer vs launch token
  backend/api/rest.py — personal routes use the request user in hosted
  backend/api/ws.py — hosted accepts a WS ticket; one-socket rule stays
  backend/core/config.py — auth secret, Google client id, CORS origins, allowed hosts
  backend/tests/unit/test_auth.py (new)
  Do not edit backend/app/, frontend/, or Untitled.
Out of scope:
  /api/v1 and generated clients (T-048)
  the web sign-in screen (T-052) and the Flutter client (T-054)
  fetching Google's certificates, the google-auth package, PyJWT, or any live call to Google or a paid API
  usage metering and spend alerts (NFR-018 beyond the rate limit below)
  TLS termination (T-053)
Rules:
  local-offline is unchanged. Launch token header, loopback Host/Origin, auto-user, DELETE /data. POST /api/auth/google and DELETE /api/me return 404. No CORS headers are added. Auth env vars are not required to boot.
  hosted sign-in. POST /api/auth/google body {id_token}. A verifier on app.state checks it. The shipped verifier checks iss (accounts.google.com or https://accounts.google.com), aud equals ENGLISH_COACH_GOOGLE_CLIENT_ID, and exp is in the future, then checks an HMAC-SHA256 signature with a test/injected key (stdlib only). Tests sign tokens with that key. A bad audience, expired token, or bad signature is 401. No network. On success, find or create user by auth_subject = the token sub. Email may be stored in display_email. Never log the token or the email.
  Our tokens. HMAC-SHA256, secret ENGLISH_COACH_AUTH_SECRET, required only when profile is hosted. No new package. Access token lifetime 15 minutes [E]. Refresh token lifetime 30 days [E], stored as a hash only. POST /api/auth/refresh rotates: the old row is revoked and a new pair is issued. A revoked or unknown refresh token is 401 and does not issue a new token. POST /api/auth/logout revokes that refresh token.
  WS ticket. POST /api/auth/ws-ticket, bearer required, returns a ticket that expires in 60 seconds (doc 11 §6). The hosted WebSocket accepts it in the existing coach.token subprotocol. A launch token is not a ticket. local-offline WebSocket still uses the launch token. Do not lift the one-live-socket limit.
  Request user. In hosted, personal routes take user id from the access token, not from the auto-user. Missing or bad bearer is 401. User A's token gets 404 on user B's session delete. GET /api/health stays open. DELETE /api/me (hosted, bearer) deletes that user's personal rows, sets user.deleted_at, revokes refresh tokens, and does not VACUUM. local-offline DELETE /data is unchanged.
  Host and CORS. local-offline host and origin checks stay as they are. hosted allows the bind host plus ENGLISH_COACH_ALLOWED_HOSTS (comma-separated). CORS allow-list is ENGLISH_COACH_CORS_ORIGINS. No wildcard. A browser Origin not on the list is 403. A missing Origin (a native client) is allowed. Bearer tokens, no cookies.
  Rate limit, hosted only, in memory, numbers [E] because NFR-018 names the control and gives no figures: 10 sign-in calls per minute per client IP, 60 other calls per minute per user. Exceeding returns 429. Tests inject a limit of 2. local-offline is not limited.
Verify:      `uv run pytest -q` and `uv run ruff check .` green. Tests cover: bad Google signature 401; refresh rotation and reuse 401; WS ticket older than 60s rejected; user A cannot delete user B's session; local-offline still accepts the launch token and rejects a non-loopback host; no test opens a socket to Google.
Depends on:  T-046, D-17        Risks: applying the bearer check to local-offline; logging the ID token; a CORS wildcard
```

### Brief — T-048 API v1 + WS v1
```
T-048 API v1 + WS v1
What:        The existing REST resources are also mounted at /api/v1. GET /api/v1/meta, absolute ws_url, Idempotency-Key on v1 create/end, /ws/v1/session/{id} (hello, codec pick, text resume), and a checked-in OpenAPI + WS contract with generated TS and Dart clients. Unversioned /api and /ws/session/{id} stay as they are.
Requirements: NFR-014     Decisions/ADRs: ADR-017, D-14, T-047 auth rules
Docs to read: ADR-017; doc 10 §5, §6, §10 (API v1 and WS v1 paragraphs only); doc 04 NFR-014; backend/api/{rest,ws,security}.py; backend/auth/routes.py
Workflow:    coach-implement, Agent mode, implementer composer-2.5 (D-10); coach-verify after; coach-docs-handoff
Files/components touched: backend/api/{rest,ws,security,schemas}.py; backend/main.py (mount the same routers at /api/v1 and /ws/v1); backend/auth/routes.py (same auth routes also at /api/v1/auth and /api/v1/me); contracts/openapi.v1.json; contracts/ws.v1.json; contracts/ws.v1.md; scripts/gen_api_clients.py; clients/ts/api_v1.ts; clients/dart/api_v1.dart; backend/tests/unit/test_api_v1.py
Out of scope: HTTP turn upload and signed audio URLs (T-049); switching the Next.js app onto v1 or moving static hosting (T-052); the Flutter app (T-054); new tables or migrations; an opus encoder; any change to /ws/session/{id} frames or to the relative ws_url from unversioned POST /api/sessions; lifting the one-live-socket limit; new packages; editing backend/app/ (stale copy)
Rules:
  Mount. One route table served at /api and at /api/v1. Auth routes likewise: /api/auth/* and /api/me keep working, and the same handlers answer /api/v1/auth/* and /api/v1/me. Security classifies a path by its suffix after an optional /v1 (health open, local-offline auth and me are 404, hosted bearer and CORS unchanged). Do not add CORS on local-offline.
  Meta. GET /api/v1/meta is open in both profiles (no launch token, no bearer), same Host/Origin rules as health. Body: protocol 1, min_client_version "1.0.0", audio_in ["pcm16_16k"], audio_out ["pcm16_24k"], voices from the tts_coach role option voice (shipped: ["af_sarah"]), features {practice: false, pronunciation: false}. No /api/meta.
  Absolute URL. POST /api/v1/sessions returns ws_url absolute: ws or wss from the request scheme, host from the already-checked Host header, path /ws/v1/session/{id}. Unversioned POST /api/sessions still returns /ws/session/{id}.
  Idempotency. Header Idempotency-Key (1–64 visible ASCII chars) on POST /api/v1/sessions and POST /api/v1/sessions/{id}/end only. Missing header behaves as today. Same user + key + path + same JSON body returns the stored status and body and does not create a second session or job. Same key with a different body is 409. Store on app.state (process memory). No new table. Unversioned routes ignore the header. A second process will not see the key; that wait is T-050.
  WS v1. /ws/v1/session/{id}. Auth matches today's socket: local-offline launch token in the subprotocol; hosted accepts only the 60s ticket. One live socket shared with /ws/session/{id}. First client text frame must be {"t":"hello","v":1,"audio_in":"pcm16_16k","audio_out":["pcm16_24k"] or a list containing it,"resume_after":int|null}. Any other frame before hello is error BAD_MESSAGE and the socket stays open. v other than 1 → error UNSUPPORTED_VERSION and close 1003. audio_in other than pcm16_16k, or audio_out with no pcm16_24k → error UNSUPPORTED_CODEC and close 1003. Server picks audio_out "pcm16_24k" only (no opus encode). Then {"t":"hello_ok","audio_out":"pcm16_24k","session_state":{"status":<session status>}}. resume_after null replays nothing. An int replays each coach turn with idx greater than it, as one {"t":"coach","delta":<full text>,"turn":idx} plus {"t":"coach_done","turn":idx}, text only, ascending idx. No audio replay. After hello_ok the existing client frames (binary PCM16 16 kHz, ptt, mode, text, end) work as on /ws/session/{id}. Server TTS audio on v1 is one binary message: 1 byte codec (1 = pcm16_24k), uint32 big-endian turn, uint32 big-endian seq starting at 0, then PCM16 bytes. No preceding {"t":"audio"} tag on v1. Disconnect without end leaves the session active.
  Contract. contracts/openapi.v1.json is app.openapi() pretty-printed. contracts/ws.v1.json lists the hello, hello_ok, error codes, and the binary header above. contracts/ws.v1.md is that protocol in prose (the written WS doc). A test fails if the OpenAPI dump or the WS JSON drifts. scripts/gen_api_clients.py (stdlib only) reads the OpenAPI snapshot and writes clients/ts/api_v1.ts and clients/dart/api_v1.dart (path constants and response field types). The test runs the script and checks the committed files match. Do not import those clients from frontend/.
Verify:      uv run pytest -q and uv run ruff check . green. Tests: v1 health and meta; unversioned session create still returns a relative /ws/session URL; v1 create returns an absolute /ws/v1 URL; repeating Idempotency-Key does not create a second session; a different body with the same key is 409; hello_ok picks pcm16_24k; opus-only offer closes 1003; resume_after replays coach text and not audio; local-offline still accepts the launch token on /ws/session and rejects a non-loopback host; no new dependency in pyproject.toml or frontend/package.json.
Depends on:  T-046, T-047        Risks: applying v1 auth rules to unversioned routes; a second live-socket counter; logging tokens
```

### Brief — T-056 local-offline on PostgreSQL
```
T-056 local-offline on PostgreSQL
What:        The running local-offline app opens Postgres (ENGLISH_COACH_DATABASE_URL, default postgresql+psycopg://coach:coach@127.0.0.1:5433/english_coach) instead of app.sqlite. Only the DB engine changes.
Requirements: NFR-001, NFR-003, NFR-008     Decisions/ADRs: D-18 (supersedes D-16 SQLite clause, ADR-008 for local), ADR-002
Docs to read: DECISIONS D-18; doc 09 §2–3, §5; doc 11 §4; README run section
Workflow:    coach-implement, Agent mode, implementer composer-2.5 (D-10); coach-verify after
Files/components touched: pyproject.toml/uv.lock (psycopg[binary]); backend/app/core/config.py (database_url + loopback-host check); backend/app/storage/{db,retention,__init__,models}.py; backend/app/storage/migrations/env.py; migrations 001 (FTS5 only on sqlite) + new 002 (turn.text_search tsvector GENERATED + GIN, postgres only); backend/app/api/rest.py (FTS rebuild/delete gated; VACUUM via AUTOCOMMIT); scripts/run preflight; backend/tests/conftest.py (per-test Postgres schema, real-DB guard) + tests that use sqlite URLs/pragmas/sqlite_master; README, docs 07 §6/§9, 09, 04 NFR-008 wording
Out of scope: auth, Flutter, hosted deploy, user_id migration (now 003), copying app.sqlite data, audio storage changes
Verify:      Postgres container up on 127.0.0.1:5433; uv run pytest -q and uv run ruff check . green; tests never touch the real english_coach `public` schema or ~/.local/share/english_coach; no product-path test asserts sqlite_master; app boots against Postgres and /api/health is 200
Depends on:  T-037        Risks: NULL ordering/type strictness differences surface as test failures; migrations per test slow the suite
```

### Brief — T-049 HTTP turn upload
```
T-049 HTTP turn upload + blob store
What:        POST /api/v1/sessions/{id}/turns accepts one recorded clip, decodes it to 16 kHz mono WAV, and stores it through a blob-store interface. Hosted GET /audio/{turn_id} returns a short-lived signed URL. The live WebSocket voice loop is unchanged.
Requirements: NFR-014                 Decisions/ADRs: ADR-017, D-16, D-14, D-18
Docs to read: ADR-017; doc 10 §10 API v1 paragraph; doc 09 §3 and §7 storage paragraph; doc 11 §6 signed-URL sentence; backend/voice/persist.py; backend/storage/audio_store.py; backend/api/rest.py get_turn_audio; backend/api/security.py path strip
Workflow:    coach-implement, Agent mode, implementer composer-2.5 (D-10); coach-verify after; coach-docs-handoff
Files/components touched: backend/storage/blobs.py (new); backend/audio/ingest.py (new); backend/core/errors.py (four subclasses); backend/api/rest.py; backend/api/security.py (signed file route exempt from bearer only); backend/main.py (app.state.blobs); contracts/openapi.v1.json; clients/ts/api_v1.ts; clients/dart/api_v1.dart; backend/tests/unit/test_turn_upload.py; backend/tests/unit/test_blobs.py
Out of scope: running ASR, the conversation LLM, or TTS on the uploaded clip (the coach reply stays on the WebSocket); Flutter (T-054); moving the Next.js app to v1 (T-052); a real S3 client, new config keys, or network (T-051); new tables or migrations; changing WS PCM persist, retention, or export path layout; unversioned POST /api/sessions/{id}/turns; Idempotency-Key on this route; opus encode; editing backend/app/; new packages in pyproject.toml or frontend/package.json
Rules:
  Blob store. Protocol with put(key, data), get(key) -> bytes, delete(key) -> bool. FileBlobStore is rooted at data_dir, rejects keys that escape it, writes mode 0600 the way AudioStore does, and is what local-offline and hosted use until T-051. Keys for this upload are audio/<session_id>/<turn_idx>.wav (doc 09 §3). A MemoryBlobStore in tests only uses the hosted key shape audio/<user_id>/<session_id>/<turn_idx>.wav (doc 09 §7) and never touches disk or the network. Do not add signed_url on the store; vendor presign is T-051.
  Upload. v1 only: register the route so POST /api/sessions/{id}/turns is 404 and POST /api/v1/sessions/{id}/turns exists. Auth matches other session routes (local-offline launch token; hosted bearer; the user must own the session, else 404). Session status must be active, else 409. Multipart field name file. Missing file → 422. Body larger than 8 MiB → 413 PAYLOAD_TOO_LARGE before decode. Accepted types: audio/wav, audio/x-wav, audio/wave, audio/ogg, audio/opus, application/ogg, audio/mp4, audio/m4a, audio/aac, audio/x-m4a. Anything else → 415 UNSUPPORTED_AUDIO. Decode to 16 kHz mono PCM16 WAV. A WAV that is already that format is stored without ffmpeg. Every other accepted input goes through ffmpeg reading a temp file under the data dir (no URLs, content-type not placed on the command line). ffmpeg missing or failing → 503 DECODER_UNAVAILABLE. Duration from the stored WAV header; longer than 30.0 s → 422 AUDIO_TOO_LONG and nothing is stored. Insert one learner turn the same way voice/persist.py does (next idx, speaker learner, audio_path = the key, text_display null, no asr_info beyond {}). 201 {id, idx, duration_ms, audio_path}. Do not log bytes or transcripts.
  Playback. local-offline GET /api/audio/{turn_id} and GET /api/v1/audio/{turn_id} still return the WAV bytes with the launch token (today's FileResponse). hosted GET on both prefixes returns 200 JSON {url, expires_in: 120} and not the bytes. url is absolute (scheme from the request, host from the checked Host header) and points at GET /api/v1/audio/{turn_id}/file?exp=&sig=. sig is HMAC-SHA256 hex of "{turn_id}.{exp}" using auth_secret (hosted already requires it). exp is unix seconds, lifetime 120. The file route checks sig and exp with compare_digest, then returns the WAV. It skips the bearer and the launch token; Host and Origin checks stay. Bad or expired sig → 401. local-offline GET of the file route → 404. Another user's turn → 404 on both the JSON route and the file route.
  Contract. Regenerate contracts/openapi.v1.json from app.openapi() and regenerate the TS/Dart clients with scripts/gen_api_clients.py. Do not import those clients from frontend/.
Verify:      uv run pytest -q and uv run ruff check . green. Tests: 16 kHz mono WAV upload stores a learner turn and returns 201; stereo or 48 kHz WAV and a tiny ogg/opus or m4a fixture decode to 16 kHz mono when ffmpeg is on PATH, else that one test skips; >30 s and >8 MiB are rejected and store nothing; wrong type is 415; ended session is 409; other user is 404; unversioned POST is 404; local-offline GET /audio/{id} is still bytes; hosted GET returns a signed URL that fetches the WAV once and 401s after exp; no new dependency in pyproject.toml.
Depends on:  T-048        Risks: ffmpeg absent in CI (skip the compressed fixture, do not skip the WAV path); signed file route accidentally public without a valid sig; upload path calling the conversation engine
```

### Brief — T-050 Runtime split
```
T-050 Runtime split
What:        The analysis job loop can run in its own process. A second user can hold a live WebSocket while the first is connected. Retention also runs on a timer. Migrations have a CLI step. Hosted does not migrate during app start. Idempotency keys are visible to a second process (the wait T-048 left here).
Requirements: NFR-015, NFR-014     Decisions/ADRs: ADR-019, ADR-018, ADR-017, D-14
Docs to read: ADR-019; doc 07 §9 process row; doc 10 §6 SESSION_BUSY sentence and §10 idempotency sentence; doc 09 §3 retention paragraph and §7; NFR-015; backend/main.py lifespan; backend/jobs/runner.py; backend/api/{ws,idempotency,security}.py; backend/storage/{db,retention}.py
Workflow:    coach-implement, Agent mode, implementer composer-2.5 (D-10). coach-verify after. Do not edit PROJECT_STATUS.md, HANDOFF.md, DECISIONS.md, or docs/*. The parent session updates those. Do update this task's status cell when verify passes.
Files/components touched:
  backend/migrate.py (new) — python -m backend.migrate
  backend/worker.py (new) — python -m backend.worker
  backend/jobs/wiring.py (new) — move _register_analyze_handler here; main and worker both call it
  backend/jobs/runner.py — SKIP LOCKED claim; retention loop
  backend/main.py — embed flag; hosted skips migrate
  backend/storage/db.py — open_database(migrate=); schema_at_head()
  backend/storage/models.py — IdempotencyRecord, LiveSlot
  backend/storage/migrations/versions/005_runtime_split.py (new)
  backend/api/live_slot.py (new)
  backend/api/{ws,rest,idempotency,security,schemas}.py
  backend/core/config.py — embed_worker, retention_interval_s from env
  contracts/openapi.v1.json, clients/ts/api_v1.ts, clients/dart/api_v1.dart
  tests: backend/tests/unit/test_runtime_split.py (new); fix tests that set app.state.live_ws_session_id; hosted create_app callers call run_migrations first
  Do not edit backend/app/. Do not stage Untitled, evals/reports/, or personal data.
Out of scope:
  containers, compose, TLS, backups, CI image (T-053)
  Postgres object storage and a second database (T-051)
  moving the Next.js app to v1 (T-052)
  changing scripts/run or scripts/bootstrap (local-offline stays one process)
  new packages
  a retention-days settings API
  changing SESSION_BUSY close code 4409 or the error code string
  lifting the one-active-session-per-user DB rule (409 stays)
Rules:
  Worker. `python -m backend.worker` loads settings, installs the same offline guard as the API when offline_guard is on, opens the database, refuses to start (exit 1, stderr line `migrations`) when the schema is not at Alembic head, and does not run migrations itself. It registers the analyze handler, starts JobRunner, sweeps retention once, then waits until SIGINT/SIGTERM. It does not call uvicorn. Unknown job types stay an error. Two workers must not claim the same queued row: `_claim_next` uses `SELECT … FOR UPDATE SKIP LOCKED` inside the transaction that sets status to running.
  Embed. Settings.embed_worker from ENGLISH_COACH_EMBED_WORKER. Default true when unset. `0`, `false`, and `no` (any case) are false. When true, lifespan starts the runner as today (local-offline and current tests stay one process). When false, lifespan does not start or stop a runner and does not sweep at startup; enqueue still inserts Job rows. `restart_job_runner` is unchanged for the embed-true delete-all path. Worker and API must not both be required for local-offline `scripts/run`.
  Migrations. `python -m backend.migrate` calls the existing run_migrations and exits 0. local-offline `open_database` still migrates on start. hosted `open_database` does not. Hosted tests that call create_app (`_hosted_client`, the hosted case in test_offline_runtime.py, and any other hosted create_app) call run_migrations(settings) before create_app. Add schema_at_head(settings) -> bool (alembic_version matches the script head; missing table is false).
  Readiness (NFR-015). GET /api/health and GET /api/v1/health stay as they are, including when the schema is behind. New GET /api/health/ready and GET /api/v1/health/ready are open in both profiles (no launch token, no bearer), same Host/Origin rules as health. 200 `{"ready": true}` when schema_at_head. 503 `{"ready": false, "reason": "migrations"}` otherwise. Add `/api/health/ready` to the security open set next to `/api/health`. Regenerate the OpenAPI snapshot and the TS/Dart clients. Do not import those clients from frontend/.
  Live slot. One live socket per user, not per process (ADR-018, ADR-019). A second socket for the same user still gets error SESSION_BUSY and close 4409, including a second socket on the same session. Two users may both be connected. Hold a dedicated DB connection for the socket lifetime (do not return it to the pool). On it: pg_try_advisory_lock(8401, user_id). If it returns false, SESSION_BUSY and do not keep the connection. If true, upsert live_slot(user_id PK, session_id NOT NULL, acquired_at text) and commit, then leave the connection open so the lock stays. Release on the way out (delete the row, pg_advisory_unlock, close), including hello failure and start failure. Process death drops the connection and the lock. REST treats a user as live only when that advisory lock is granted; a leftover row with no lock is not live. DELETE /data and DELETE /me conflict only when that user is live. DELETE /sessions/{id} conflicts only when that session is the granted live session. Remove app.state.live_ws_session_id. Tests that assigned it call the live-slot helper or open a real socket. Migration 005 creates live_slot. user_id fits in int4 (the two-argument advisory lock).
  Idempotency. Replace the process-memory dict. Migration 005 creates idempotency_record(user_id, idem_key, method, path, body_hash, status_code, body_json, created_at) with primary key (user_id, idem_key, method, path). Same rules as T-048: header only on v1 session create and end; missing header unchanged; same user+key+path+body replays the stored status and body and does not create a second session or job; different body is 409; unversioned routes ignore the header. No TTL. A test uses two session factories on the same database URL and shows the second sees the first's key. Delete-all and hosted account delete remove that user's idempotency rows. Export does not include this table. Do not log keys or bodies.
  Retention. Keep the sweep after a successful analyze_session (retention_days 0 still deletes then). Settings.retention_interval_s from ENGLISH_COACH_RETENTION_INTERVAL_S, default 86400 [E], minimum 1. The runner's loop waits that many seconds, then sweep_audio(..., user_id=None) for every user, and repeats until stop. Stop cancels the wait. The loop does not fire at t=0 (startup sweep stays the one immediate pass). Startup sweep runs only in the process that starts the runner (lifespan when embed_worker, worker entrypoint when not). Default 86400 must not fire during pytest.
  local-offline behaviour that must stay: launch token, loopback guard, auto-user, one process via scripts/run, migrate on API start, jobs run inside the API, one live socket for that single user, DELETE /data.
Verify:      uv run pytest -q and uv run ruff check . green. Tests: SKIP LOCKED claim leaves the second worker a different row or none; two users can hold live slots and the same user gets SESSION_BUSY; hosted create_app without a prior migrate leaves /api/health 200 and /api/health/ready 503, and python -m backend.migrate then makes ready 200; idempotency replay works across two engines; embed_worker false does not start the runner loop; worker exits 1 when the schema is behind and does not listen on a port. No new dependency in pyproject.toml.
Depends on:  T-046, T-048, T-049        Risks: hosted tests that relied on create_app to migrate; a live-slot check that still reads a process-global id; advisory lock returned to the pool so a later request inherits it; retention loop firing inside the suite
```

### Brief — T-051 Hosted object storage
```
T-051 Hosted S3-compatible audio store
What:        When profile is hosted and blob env is set, learner audio from POST /api/v1/sessions/{id}/turns is stored in an S3-compatible bucket and GET /audio/{turn_id} returns a presigned GET URL. local-offline stays on files. Postgres and turn text search are already done (T-056, migration 002, backend/storage/search.py); do not add a second database or rewrite search.
Requirements: NFR-015, NFR-001, NFR-003     Decisions/ADRs: D-16, D-18, D-14, ADR-017
Docs to read: D-16 and D-18 in DECISIONS.md; doc 09 §3 and §7 storage paragraph; doc 07 §9 storage row; doc 11 §6 stored-data row; backend/storage/blobs.py; backend/api/rest.py audio + upload handlers; backend/core/offline.py resolve_egress_extra_hosts; backend/core/config.py
Workflow:    coach-implement, Agent mode, implementer composer-2.5 (D-10). coach-verify after. Do not edit PROJECT_STATUS.md, HANDOFF.md, DECISIONS.md, or docs/*. The parent session updates those. Do update this task's status cell when verify passes.
Files/components touched:
  backend/storage/s3blob.py (new) — path-style S3 client on httpx (already a dependency)
  backend/storage/blobs.py — leave FileBlobStore and MemoryBlobStore; do not add signed_url to FileBlobStore
  backend/core/config.py — blob settings from env
  backend/core/offline.py — blob endpoint host joins the hosted allow-list; local-offline rejects a non-loopback blob host
  backend/main.py — choose the store; pass the blob endpoint into resolve_egress_extra_hosts
  backend/worker.py — same egress inputs if it installs the guard
  backend/api/rest.py — hosted key + presign when the store can presign
  backend/tests/unit/test_s3blob.py (new)
  backend/tests/unit/test_turn_upload.py — one hosted case with a fake S3 transport
  Do not edit backend/app/. Do not stage Untitled, evals/reports/, or personal data. No new package in pyproject.toml (cloud group stays empty).
Out of scope:
  a second database, SQLite, or a new text-search interface (T-056)
  containers, MinIO, compose, TLS (T-053)
  moving WebSocket PCM persist, retention, export, or session delete off AudioStore / the data-dir files (live Talk stays files)
  changing the HMAC /file route used when the store cannot presign (T-049 hosted tests)
  the Next.js client (T-052) and Flutter (T-054)
  new tables or migrations
  logging keys, audio bytes, or secrets
Rules:
  Config. Read only from the environment, never from YAML. ENGLISH_COACH_BLOB_ENDPOINT, ENGLISH_COACH_BLOB_BUCKET, ENGLISH_COACH_BLOB_REGION (default us-east-1), ENGLISH_COACH_BLOB_ACCESS_KEY_ID, ENGLISH_COACH_BLOB_SECRET_ACCESS_KEY. Unset endpoint means "no object storage". Hosted with an endpoint requires bucket and both keys, else ConfigError. local-offline always uses FileBlobStore. local-offline with a blob endpoint whose host is not loopback raises ConfigError before the guard installs (same shape as the LLM rule). A loopback blob endpoint in local-offline is ignored (files only) and is not an error. Hosted with no endpoint keeps FileBlobStore so existing hosted tests stay valid.
  Store. S3BlobStore speaks path-style only: {endpoint}/{bucket}/{key}. put, get, delete match BlobStore. signed_url(key, expires_in) -> str is a presigned GET (query auth), default lifetime 120 seconds. Sign with AWS SigV4 (service s3) using the stdlib hmac/hashlib. Use httpx; no boto3. Keys that fail the existing blob key rules are CoachError and are not sent. Do not follow redirects. Timeout 30s [E].
  Egress. Hosted adds the blob endpoint hostname to the socket-guard allow-list (non-loopback only). local-offline allow-list stays empty. Tests do not open a socket to a real cloud bucket: inject httpx.MockTransport or a client factory. A recorded PUT/GET/DELETE is enough.
  Upload and playback. FileBlobStore upload keys stay audio/<session_id>/<turn_idx>.wav. When the app store has signed_url, the upload key is audio/<user_id>/<session_id>/<turn_idx>.wav (doc 09 §7) and GET /api/audio/{turn_id} and GET /api/v1/audio/{turn_id} return 200 JSON {url, expires_in: 120} where url is that presigned URL (not the app /file URL). The /file route stays for the FileBlobStore hosted path. local-offline GET still returns WAV bytes.
  Secrets. Never write access keys into config YAML, logs, OpenAPI, or the client packages. Do not regenerate clients unless the response schema changes (it should not).
Verify:      uv run pytest -q and uv run ruff check . green. Tests: put/get/delete against a mock transport use path-style URLs and a signed Authorization header; signed_url contains the key and an expiry and does not contain the secret; local-offline plus a non-loopback blob endpoint raises ConfigError; hosted with endpoint and missing key raises ConfigError; hosted upload with the mock store writes audio/<user_id>/<session_id>/<idx>.wav and GET returns that presigned URL; local-offline upload key and byte GET are unchanged; no new dependency in pyproject.toml.
Depends on:  T-049, T-050, D-16        Risks: presign used on local-offline; secret logged; hosted tests that assumed every hosted GET uses the HMAC /file route when no blob endpoint is set (those must keep working)
```

### Brief — T-052 Web client on v1
```
T-052 Web client on v1 + hosted sign-in
What:        The Next.js app calls `/api/v1` and `/ws/v1` (hello + v1 TTS header). `local-offline` still serves the static UI and injects the launch token. `hosted` does not serve the UI. A separate build talks to an API origin with bearer tokens. The unversioned API stays.
Requirements: NFR-014, NFR-001, NFR-003     Decisions/ADRs: ADR-017, D-14, D-17, ADR-014
Docs to read: ADR-017; doc 07 §9 clients row; doc 10 §10 API v1 and WS v1 paragraphs; doc 11 §6 sign-in and web-origin rows; contracts/ws.v1.md; frontend/src/api/{client,token}.ts; frontend/src/components/TalkScreen.tsx; backend/api/static_ui.py; clients/ts/api_v1.ts
Workflow:    coach-implement, Agent mode, implementer composer-2.5 (D-10). coach-verify after. Do not edit PROJECT_STATUS.md, HANDOFF.md, DECISIONS.md, ROADMAP.md, or docs/*. The parent session updates those. Do update this task's status cell when verify passes. Commit per D-12 after tests pass (explicit paths, never --no-verify). Leave unrelated dirty files unstaged.
Files/components touched:
  frontend/src/api/client.ts, token.ts, types.ts, client.test.ts
  frontend/src/components/TalkScreen.tsx, TalkScreen.test.tsx
  frontend/src/components/ReviewScreen.tsx (audio URL when JSON)
  frontend/src/components/SettingsScreen.tsx + test (account delete only on the hosted build)
  frontend/src/components/SignInScreen.tsx + test (new)
  frontend/src/app/page.tsx (gate)
  frontend/next.config.ts only if a public env needs declaring (no new dependency)
  .cursor/rules/frontend-nextjs.mdc — one paragraph: v1 paths; launch token only when the API base is empty; hosted build uses the bearer and does not call Google
  backend/api/static_ui.py — skip serving when profile is hosted
  backend/tests/unit/test_static_ui.py — hosted returns 404 and does not inject a token
  Do not edit backend/app/. Do not stage Untitled, evals/reports/, or personal data. No new package in frontend/package.json or pyproject.toml.
Out of scope:
  containers, TLS, compose (T-053)
  Flutter (T-054)
  loading Google's script, accounts.google.com, or any origin other than the API base
  changing unversioned /api or /ws/session/{id}
  changing auth, CORS, or token lifetimes on the server
  HTTP turn upload from the browser
  regenerating OpenAPI or the generated clients
Rules:
  Paths. REST paths in frontend/src/api/client.ts are the PATH_* constants imported from clients/ts/api_v1.ts (fill {id} in code). Do not copy those path strings. Do not import the generated file from a second copy. WS URL is the absolute ws_url from POST /api/v1/sessions. Send Idempotency-Key (16–64 visible ASCII, new value per click) on that create. GET /api/v1/health and GET /api/v1/meta send no token.
  Two builds, one export. NEXT_PUBLIC_API_BASE empty (default, local-offline): fetch and WebSocket stay same-origin relative paths; X-Coach-Token from the coach-token meta (placeholder __COACH_TOKEN__ still means "not served by the backend"). NEXT_PUBLIC_API_BASE set (hosted UI, baked at build): prefix every REST and WS URL with that origin (no trailing slash). No launch token. Authorization: Bearer <access>. Missing or 401 on a personal route shows the sign-in screen. Do not call any host other than that origin (presigned audio URLs returned by the API may be fetched as returned; do not add other origins).
  Sign-in (hosted build only). A form with one field, the Google-shaped ID token, posted as JSON {id_token} to /api/v1/auth/google. No Google JS, no popup, no accounts.google.com. Access token stays in memory. Refresh token stays in sessionStorage under coach.refresh (not a cookie, not localStorage). On 401, POST /api/v1/auth/refresh once with {refresh_token} and retry the original call once. A failed refresh clears storage and shows sign-in. Logout calls POST /api/v1/auth/logout then clears storage. Never log tokens. local-offline build has no sign-in screen and still 404s /api/auth if someone calls it.
  Talk. After the socket opens, the first client text frame is {"t":"hello","v":1,"audio_in":"pcm16_16k","audio_out":["pcm16_24k"],"resume_after":null}. Send mode only after hello_ok. Hosted socket auth: POST /api/v1/auth/ws-ticket and put that ticket in coach.token.<ticket>. local-offline still uses the launch token in that subprotocol. Server TTS on v1 is one binary message: 1 byte codec (1 = pcm16_24k), uint32 BE turn, uint32 BE seq, then PCM16. Play the PCM after those 9 bytes. Do not wait for {"t":"audio"}. resume_after stays null (no reconnect replay in this task).
  Audio in Review. local-offline GET /api/v1/audio/{id} is still WAV bytes. Hosted GET is JSON {url, expires_in}. When the body is JSON, fetch url with no Authorization and no X-Coach-Token and play that response. A non-OK url fetch is the existing audio error.
  Settings. local-offline build keeps typed delete-all (DELETE /api/v1/data). Hosted build hides delete-all and offers typed account deletion (DELETE /api/v1/me, bearer). Do not add a voice or retention editor.
  Static files. local-offline still mounts the UI, injects the launch token into HTML, and 503s when frontend/out is missing. hosted does not serve HTML, JS, or the token. GET / on a hosted app is 404. /api/v1/health still answers. Existing local-offline static tests stay green.
  Tests use fake fetch / a fake WebSocket. No live Google call, no real model, no browser against a running server required for the suite.
Verify:      uv run pytest -q and uv run ruff check . green. In frontend/: pnpm typecheck && pnpm test && pnpm build green. Tests: client calls /api/v1 not /api; Talk sends hello before mode and plays PCM from a 9-byte-header binary; hosted static GET / is 404 and the HTML placeholder is absent; local-offline still injects a real token and GET /api/health behaviour on the unversioned path is unchanged; sign-in stores the refresh token only in sessionStorage; no new dependency in package.json or pyproject.toml.
Depends on:  T-047, T-048        Risks: sending the launch token to a hosted API; serving injected HTML from hosted; treating v1 binary audio as the old JSON-tagged PCM and dropping every chunk; a Google script that leaves the machine
```

### Brief — T-053 Hosted Compose
```
T-053 Hosted Compose
What:        `docker compose` brings up a hosted stack (API, worker, Postgres, MinIO, Caddy) from env secrets. A smoke script migrates, then checks `/api/v1/health` and `/api/v1/health/ready` on loopback HTTP and on the Caddy HTTPS port. No application code change.
Requirements: NFR-015                 Decisions/ADRs: D-15, D-16, D-18, ADR-019, D-14
Docs to read: D-15 and D-18; doc 07 §9 hosting row; doc 10 §7 database_url sentence; doc 11 §6 stored-data and API-key rows; doc 12 deploy-smoke row; backend/core/config.py `_validate_database_url`; backend/main.py lifespan
Workflow:    coach-implement, Agent mode, implementer composer-2.5 (D-10). coach-verify after. Do not edit PROJECT_STATUS.md, HANDOFF.md, DECISIONS.md, ROADMAP.md, or docs/*. The parent session updates those. Do update this task's status cell when the smoke passes. Commit per D-12 after the smoke exits 0 (explicit paths, never --no-verify).
Files/components touched:
  deploy/Dockerfile
  deploy/compose.yaml
  deploy/Caddyfile
  deploy/env.example
  scripts/compose_smoke
  Do not edit backend/, frontend/, pyproject.toml, or uv.lock. Do not stage Untitled, evals/reports/, personal data, or a real env file.
Out of scope:
  encrypted backup, least-privilege DB role, CI workflow, and the VM runbook (T-058)
  Flutter (T-054)
  an Ollama or speech-model container (D-15 optional; not this slice)
  a scripted Talk session (doc 12's fake-provider session stays at T-055; there is no production fake-provider switch)
  publishing 443 on 0.0.0.0
  changing the loopback database rule, the offline guard, or hosted auth
Rules:
  Loopback database. `_validate_database_url` rejects any host other than loopback in both profiles (D-18, doc 10 §7). Do not relax it. API, worker, migrate, and Caddy use `network_mode: host` and dial `127.0.0.1`. Postgres and MinIO stay on the Compose bridge and publish only on `127.0.0.1`.
  Ports (avoid the dev stack). Postgres `127.0.0.1:5434:5432` (dev `english-coach-pg` owns 5433). MinIO API `127.0.0.1:9000:9000`, console `127.0.0.1:9001:9001`. API `ENGLISH_COACH_HOST=127.0.0.1` and `ENGLISH_COACH_PORT=8765`. Caddy `https://127.0.0.1:8443` with `tls internal`, reverse_proxy to `127.0.0.1:8765`, and `header_up Host 127.0.0.1:8765` so the hosted Host check passes. WebSocket upgrade must pass through. Project name `english-coach-hosted`. Container names must not be `english-coach-pg`. The smoke script must not stop, remove, or exec into `english-coach-pg`.
  Processes. One image. API command `python -m backend.main` with `ENGLISH_COACH_PROFILE=hosted` and `ENGLISH_COACH_EMBED_WORKER=0`. Worker command `python -m backend.worker`. Migrate is a one-shot `python -m backend.migrate` that exits 0; API and worker `depends_on` it with `service_completed_successfully`. Postgres has a healthcheck (`pg_isready`) before migrate. Named volume for `ENGLISH_COACH_DATA_DIR`. No speech weights in the image.
  Image. `python:3.12-slim-bookworm`. Copy `uv` from `ghcr.io/astral-sh/uv:0.13.7`. `uv sync --frozen --no-dev` and omit groups `speech` and `pron`. Copy only what runtime imports: `pyproject.toml`, `uv.lock`, `backend/`, `config/`, `content/`. Non-root user. No ffmpeg, no torch, no frontend.
  Secrets. `deploy/env.example` holds smoke placeholders only (`coach` / `coach` for Postgres, matching the documented dev default; `auth_secret` and blob keys are obvious placeholders such as `smoke-auth-secret`, never `sk-` or `AKIA` prefixes). Compose reads `--env-file`. Do not commit `deploy/env` or any `.env` file. List every variable the stack needs: profile, host, port, database URL (port 5434), embed worker, auth secret, google client id, data dir, blob endpoint/bucket/region/keys. CORS may be empty.
  Smoke. `scripts/compose_smoke` builds and starts the stack, waits until migrate has exited 0, then requires HTTP 200 from `http://127.0.0.1:8765/api/v1/health` (body profile `hosted`) and from `/api/v1/health/ready`, and the same two URLs via `curl --fail --insecure https://127.0.0.1:8443`. Then `docker compose down` without `-v`. If 5434, 8443, 8765, 9000, or 9001 is already bound, exit 1 and name the port. If the API process exits because a model is missing, stop and report; do not add a skip-models flag.
Verify:      `bash scripts/compose_smoke` exits 0. `uv run ruff check .` stays green because no Python changed. No new dependency in pyproject.toml.
Depends on:  T-050, T-051, D-15        Risks: binding 8765 while `scripts/run` is up; `compose down` hitting `english-coach-pg`; relaxing the loopback DB check to use a Compose DNS name; baking model weights into the image
```

### Brief — T-058 Backup, CI image, deploy runbook
```
T-058 Backup, CI image, deploy runbook
What:        The hosted stack gets an encrypted Postgres backup script, a non-superuser app role, a CI job that only builds the image, and a runbook for a fresh VM (secrets, public TLS, backup restore, key rotation).
Requirements: NFR-015                 Decisions/ADRs: D-15, D-16, D-18, doc 11 §6
Docs to read: T-053 brief; doc 11 §6 stored-data and API-key rows; doc 12 deploy-smoke row; deploy/compose.yaml; deploy/env.example
Workflow:    coach-implement, Agent mode, implementer composer-2.5 (D-10) for scripts, Compose, and CI. The runbook is markdown in this same task. coach-verify after. Do not edit PROJECT_STATUS.md, HANDOFF.md, DECISIONS.md, or ROADMAP.md. The parent session updates those. Update doc 11 §6 and doc 12 only with the as-built backup and CI lines. Commit per D-12 after verify (explicit paths, never --no-verify).
Files/components touched:
  scripts/backup
  deploy/initdb/01-app-role.sql
  deploy/compose.yaml (init script + app URL user only)
  deploy/env.example (backup passphrase name; app role password placeholder)
  .github/workflows/image.yml
  docs/deploy.md
  docs/11-security-privacy.md and docs/12-testing-strategy.md — one as-built sentence each
  Do not edit backend/ or frontend/. Do not stage dumps, env files, or personal data.
Out of scope:
  Flutter (T-054)
  a scripted Talk session (T-055)
  a container registry push or a live VM
  changing `_validate_database_url` (the app role still connects on 127.0.0.1)
Rules:
  App role. Init SQL creates a login role that is not a superuser and can use the application tables. Migrate still runs as the Postgres superuser created by the image, because Alembic needs DDL. The API and worker URLs use the app role. Passwords come from the env file, not from SQL committed with a real secret. `local-offline` and `english-coach-pg` are unchanged.
  Backup. `scripts/backup` runs `pg_dump` against the Compose Postgres (project `english-coach-hosted`, port 5434) and encrypts with `openssl enc -aes-256-cbc -pbkdf2`. The passphrase is `ENGLISH_COACH_BACKUP_PASSPHRASE` and is never written to the repo. Output path is an argument and must be outside the repo; the script exits 2 if the path is inside it. It does not dump `english-coach-pg`. A `--decrypt` mode decrypts to stdout. No new Python dependency.
  CI. `.github/workflows/image.yml` on pull_request and on push to `master` runs `docker build -f deploy/Dockerfile .` and does not push, does not `compose up`, and does not call a model.
  Runbook (`docs/deploy.md`). Fresh Linux VM: install Docker, create `deploy/env` from `deploy/env.example` with real secrets, how to switch Caddy from `127.0.0.1:8443` / `tls internal` to public 443 with a real certificate, migrate-then-ready, backup and restore, rotation of `ENGLISH_COACH_AUTH_SECRET` and the blob keys (restart API and worker; clients sign in again). State that disk encryption is the operator's volume setup, not something the image does.
Verify:      `bash scripts/compose_smoke` still exits 0 against the app role. `scripts/backup` writes a file outside the repo and `--decrypt` yields a dump containing `alembic_version`. `uv run ruff check .` green. Workflow YAML is valid enough to `docker build` locally. No new dependency in pyproject.toml.
Depends on:  T-053        Risks: the app role missing DDL grants so migrate works but the API cannot read; a backup script that dumps the dev database on 5433; committing a passphrase
```

### Brief — T-054 Flutter Android client
```
T-054 Flutter Android client skeleton
What:        An Android app in `mobile/` talks to a hosted API base with the generated Dart paths: sign-in, Talk (PCM in, PCM out, one resume), Review, and in-app account deletion. The server contract does not change.
Requirements: NFR-014, FR-083, NFR-009     Decisions/ADRs: D-14, D-17, ADR-017, ADR-018
Docs to read: ADR-017; D-17; doc 07 §9 clients row; doc 10 §5 (as-built T-028/T-029/T-030) and §6 client/server frames; doc 10 §10 API v1 and WS v1 paragraphs; doc 11 §6 sign-in paragraph; contracts/ws.v1.md; clients/dart/api_v1.dart; scripts/gen_api_clients.py `_emit_dart`; frontend/src/api/client.ts (bearer, refresh, deleteAccount); frontend/src/components/TalkScreen.tsx (hello, mode, 9-byte header); frontend/src/components/ReviewScreen.tsx and frontend/src/api/types.ts (review.v1 fields only)
Workflow:    coach-implement, Agent mode, implementer composer-2.5 (D-10). coach-verify after. Do not edit PROJECT_STATUS.md, HANDOFF.md, DECISIONS.md, ROADMAP.md, or docs/*. The parent session updates those. Update this task's status cell when verify passes. Commit per D-12 after tests pass (explicit paths, never --no-verify). If `flutter` is not on PATH, stop and report; do not download an SDK.
Files/components touched:
  scripts/gen_api_clients.py (`_emit_dart` only) and the regenerated clients/dart/api_v1.dart
  clients/dart/pubspec.yaml (path package so the app can import the generated file)
  mobile/ (Android only: `flutter create --platforms=android`)
  .gitignore — `mobile/build/`, `mobile/.dart_tool/`, `**/.flutter-plugins`, `**/.flutter-plugins-dependencies`
  Do not edit backend/, frontend/, contracts/openapi.v1.json, contracts/ws.v1.md, or clients/ts/. Do not stage personal data or secrets.
Out of scope:
  a Google Sign-In SDK, accounts.google.com, Firebase, or any change to how the server checks ID tokens (T-047 HMAC seam stands)
  iOS, web, or desktop Flutter targets
  HTTP turn upload (POST .../turns)
  Practice, onboarding, facts, export, voice or retention editors
  local-offline launch tokens and token injection
  custom TLS trust or a bad-certificate callback
  regenerating the TypeScript client or the OpenAPI snapshot
  Play Store listing, latency over a mobile network, and a scripted live Talk (T-055)
Rules:
  Generated Dart. The file on disk does not analyze: fields are emitted as `final required int id`, and nested schemas (ValidationError, MetaFeatures) are missing. Fix `_emit_dart` only. Field lines are `final Type name;` with no `required` on the field. Schema-required constructor params keep the `required` keyword. Optional fields are nullable (`Type?`) on the field and the constructor param. Emit the same schema set `_collect_ref_schemas` already uses for TypeScript, not response roots only. Keep path constant names. Regenerate by running the script; do not hand-edit the output. `clients/dart/pubspec.yaml` is a library package named `english_coach_api` with no dependencies. `mobile` depends on it by path (`../clients/dart`). The app imports path constants from that package and does not copy path strings.
  API base. `--dart-define=API_BASE` is required, with no trailing slash. Every REST and WS URL is that origin plus a generated path (fill `{id}` in code). `GET` health and `GET` meta send no token. Personal routes send `Authorization: Bearer`. Access and refresh tokens stay in memory only. On 401, `POST` refresh once with `{refresh_token}` and retry the original call once. A failed refresh clears memory and shows sign-in. Never write tokens to disk, logs, or the repo. An empty API base shows an error; it does not call loopback or send `X-Coach-Token`.
  Sign-in. One text field, the Google-shaped ID token, posted as JSON `{id_token}` to `pathAuthGoogle`. No Google plugin. Logout calls `pathAuthLogout` then clears memory. This matches the hosted web build. Real Google Sign-In waits until the server verifies Google certificates.
  Talk. `POST` sessions with mode `conversation` and a new `Idempotency-Key` (16–64 visible ASCII). Open `ws_url` with subprotocols `coach.v1` and `coach.token.<ticket>` from `pathAuthWsTicket`. The first client text frame is `{"t":"hello","v":1,"audio_in":"pcm16_16k","audio_out":["pcm16_24k"],"resume_after":null}` on a fresh socket. Send `{"t":"mode","handsfree":true}` only after `hello_ok`. Capture is PCM16 mono 16 kHz in 20 ms frames (640 bytes) after `hello_ok`. Do not send capture while the server state is `speaking` or local playback is still queued. Server audio is one binary message: 1 byte codec (`1` = pcm16_24k), uint32 BE turn, uint32 BE seq, then PCM16 at 24 kHz. Play only the bytes after the 9-byte header. Show `asr` and `coach` captions. No correction UI on this screen. Headphones notice. Mic permission only after a user action. If capture is unavailable, send `{"t":"text"}` instead. `{"t":"end"}` then show analysis progress (`analysis` frames or `GET` job). A PTT control may send `{"t":"mode","handsfree":false}` and `{"t":"ptt","on":true|false}`.
  Resume. Remember the highest `turn` on a `coach` frame. If the socket closes and the user did not end (and the close is not 1000, 4409, 1003, or 1008), take one new ticket and send hello with `resume_after` set to that turn. Show the replayed coach text. Do not play audio for the replay. A second failure stays on the error. Do not loop.
  Review. `GET` sessions, then `GET` that session's review. `404` `REVIEW_NOT_READY` polls until ready or the job is `failed` or `cancelled`. Render `review.v1` the way the web screen does: `summary.text`, focus example sentences, positives. Dispute reasons are `not_an_error`, `did_not_say`, `asr_wrong`, `other`, posted to the generated dispute path. Learner audio: a WAV body plays as returned; a JSON `{url}` is fetched with no `Authorization` and no coach token. A non-OK url fetch is an audio error.
  Account deletion. The button stays disabled until the field is exactly `DELETE`. Then `DELETE` `pathMe` with the bearer and no body. `204` clears tokens and shows sign-in. `409` shows that a live session is in progress and does not clear tokens.
  Audio plugins. One capture plugin and one playback plugin, wired behind interfaces the tests replace. They may only record and play PCM on the device. Do not add speech-to-text, cloud TTS, analytics, or Firebase. Name the plugins in the commit body.
  Tests use fakes. No live API, no model, no emulator required for `flutter test`.
Verify:      `uv run pytest backend/tests/unit/test_api_v1.py::test_generated_clients_match_openapi -q` and `uv run ruff check scripts/gen_api_clients.py` green. `cd mobile && flutter test` green, and `dart analyze` on `clients/dart` and `mobile` exits 0. Tests must show: path constants come from the generated library; hello is the first text frame and mode follows `hello_ok`; a 9-byte header is stripped and the rest plays at 24 kHz; outbound capture frames are 640 bytes and are not sent during playback; after coach turn 3 and an unexpected close, the next hello has `resume_after` 3 and is not repeated after a second failure; sign-in posts only to the API base; refresh runs once; account delete is not called until the field is `DELETE`. No new Python dependency. Backend suite stays untouched.
Depends on:  T-048, T-049, T-047        Risks: importing the generated file before it analyzes; a Google SDK whose tokens the HMAC seam will reject; sending PCM during coach playback; a resume loop; disabling TLS checks to reach Caddy
```

### Brief — T-055 PL exit verify
```
T-055 PL exit verify
What:        Record evidence against the PL exit criteria. This task does not add features. A gate with no existing check stays open and is named as a follow-up, not built here.
Requirements: NFR-014, NFR-015, NFR-016, NFR-017, NFR-018, FR-083     Decisions/ADRs: D-14, D-15, D-16, D-17, ADR-016, ADR-017, ADR-018, ADR-019
Docs to read: ROADMAP PL exit criteria; doc 04 NFR-014…018 and FR-083; doc 11 §4 and §6; doc 12 §1 PL rows and §3; docs/deploy.md; contracts/ws.v1.md
Workflow:    coach-verify, Agent mode. No application code (D-10). A gap that needs code is a later task for composer-2.5, not this brief. coach-docs-handoff after the evidence is written. Commit the brief and the evidence report per D-12.
Files/components touched:
  TASKS.md, PROJECT_STATUS.md, HANDOFF.md, ROADMAP.md progress note
  evals/reports/t055-pl-exit-2026-12-08.md (evidence only)
  Do not edit backend/, frontend/, mobile/, clients/, deploy/, or config/.
Out of scope:
  a phone or emulator, latency over a mobile network, and the Play Store submission
  a live paid-API call, a new provider, or switching the shipped YAML to OpenAI
  writing a scripted Talk session, a load-test tool, usage metering, or spend alerts
  the P1 owner week (T-034): 20-flag audit and delete-all
  T-057 (LangChain / LiteLLM)
Verify (on this machine; label [M] with the date):
  uv run pytest -q
  uv run ruff check .
  uv run python -m evals.harness
  uv run python -m evals.harness --role analysis_llm --provider ollama
  uv run python -m evals.harness --role asr_a --provider parakeet
  uv run python -m evals.harness --role analysis_llm --provider openai   (expect exit 1, no locked eval, no model call)
  cd frontend && pnpm test
  Flutter: /home/ahmed-asif/develop/flutter/bin/flutter test in mobile/ (skip and record if the SDK is missing)
  python3 scripts/docs_check.py
  Re-read doc 11 §4 and §6 against the existing tests. Do not mark a checkbox that this run did not exercise.
  bash scripts/compose_smoke only if Docker is already usable; if it fails or Docker is down, record that and do not change deploy/.
Exit reading (do not close T-055 unless every line has evidence):
  local-offline tests and the locked eval replay still pass
  a paid role is config-only in the recorded-response tests already in the suite; a live paid switch is owner-run
  analysis on an unlocked provider stays disabled (harness exit 1)
  two-user tests in test_user_scope.py and test_auth.py pass
  web and Flutter unit tests pass; Talk → Review over TLS on a device does not
  account deletion: Flutter delete test and the web settings fake client; server DELETE /api/me has no pytest (found in this verify); a device run does not
  NFR-018 rate limits are the in-memory 10/min and 60/min checks; session caps, usage rows, and spend alerts are not in the product (T-047 left them out) and stay an open exit gap
  scripted Talk on compose (doc 12) and a load test do not exist; name them as open
  Play Store checklist is written in the evidence report from doc 11 §6; submission stays with the owner
Depends on:  T-051, T-052, T-053, T-054, T-058        Risks: marking the phase done because the suite is green while mobile, load, scripted Talk, and cost metering were never run
```

### Brief — T-059 Privacy allow-list for mobile audio source
```
T-059 Privacy allow-list for mobile audio source
What:        `test_git_tracks_no_personal_or_model_artifacts` allows `mobile/lib/audio/` Dart sources the same way it allows `frontend/src/audio/`. Recordings and model weights stay banned.
Requirements: doc 11 §4          Decisions/ADRs: D-14
Docs to read: backend/tests/integration/test_repo_privacy.py; evals/reports/t055-pl-exit-2026-12-08.md
Workflow:    coach-implement, Agent mode, implementer composer-2.5 (D-10). Then coach-verify. No product behaviour change.
Files/components touched: backend/tests/integration/test_repo_privacy.py only
Out of scope: moving the Dart files, weakening the `*.wav` / model-weight suffix ban, T-055's other open gates
Verify:      `uv run pytest backend/tests/integration/test_repo_privacy.py -q` and `uv run pytest -q` green. A tracked `mobile/lib/audio/clip.wav` would still fail (do not add one).
Depends on:  T-054        Risks: allowing every path that contains the segment `audio`, including a future recordings directory
```

### Brief — T-060 Hosted account-delete pytest
```
T-060 Hosted account-delete pytest
What:        Prove the existing hosted DELETE /api/me behaviour with pytest. The route already exists (T-047). This task adds tests only.
Requirements: FR-083, doc 11 §6     Decisions/ADRs: D-14, D-17, ADR-018
Docs to read: doc 11 §6 sign-in paragraph; TASKS T-047 brief (DELETE /api/me bullets); backend/api/rest.py delete_me and _delete_hosted_account_sync
Workflow:    coach-implement, Agent mode, implementer composer-2.5 (D-10). Tests in backend/tests/unit/test_auth.py using _hosted_client. Then coach-verify and coach-docs-handoff. Do not mark T-055 done.
Files/components touched: backend/tests/unit/test_auth.py only
Out of scope: changing delete semantics, VACUUM, client UI, device runs, cross-user reads (T-061), metering, Compose, load tests
Verify:      uv run pytest backend/tests/unit/test_auth.py -q and uv run ruff check backend/tests/unit/test_auth.py green. Assertions, all on the existing route:
             hosted bearer DELETE /api/me and /api/v1/me → 204; that user's personal rows are gone; user.deleted_at is set; the user row remains; refresh for that user → 401; the access token is not required to fail before it expires (doc 11); the other user's session row is still there; no VACUUM call.
             Same user with a live slot → 409 and the rows remain.
             Missing or bad bearer → 401. local-offline DELETE /api/me and /api/v1/me → 404 (launch token does not make it succeed).
Depends on:  T-047, T-050        Risks: a test that deletes the other user's rows, or one that treats a still-valid access token as a product bug
```

### Brief — T-061 Cross-user HTTP tests for the routes T-055 named
```
T-061 Cross-user HTTP tests for the routes T-055 named
What:        User A's bearer must not read or change user B's review, job, audio, uploaded turn, or profile facts. Where a handler already returns 404 for a foreign id, add the test. Where the test shows A's token receives B's row, scope that existing read or write by user_id and return 404, matching DELETE /sessions/{id}.
Requirements: NFR-017          Decisions/ADRs: ADR-018
Docs to read: doc 04 NFR-017; doc 11 §6 (another user's session is 404); evals/reports/t055-pl-exit-2026-12-08.md "Two-user isolation"; backend/tests/unit/test_auth.py test_user_a_cannot_delete_user_b_session; backend/jobs/runner.py JobRunner.get
Workflow:    coach-implement, Agent mode, implementer composer-2.5 (D-10). Tests first in test_auth.py. A product edit is allowed only for a route whose new test returns B's data to A. Then coach-verify and coach-docs-handoff. Do not mark T-055 done.
Files/components touched:
  backend/tests/unit/test_auth.py
  only if a new test fails open: the handler that leaked (known candidate: JobRunner.get and GET /jobs/{job_id}, which load by id and do not check user_id)
Out of scope:
  new tables, new error codes, 403 instead of 404, WebSocket, disputes, session list/get/end (session delete already has a two-user test)
  GET /audio/{id}/file (signature query, not bearer)
  export, retention, recurrence (already in test_user_scope.py)
  scripted Talk, load test, metering, device, Play Store
Verify:      uv run pytest backend/tests/unit/test_auth.py -q && uv run ruff check . green. With two hosted users and B's rows inserted in the database, A's bearer gets:
             GET /api/sessions/{B}/review → 404, and B's review row unchanged
             GET /api/jobs/{B} → 404, and the job row unchanged
             GET /api/audio/{B turn} → 404, and the body contains no url
             POST /api/v1/sessions/{B}/turns → 404, and B's session gains no turn
             GET /api/profile/facts lists none of B's facts
             PATCH and DELETE /api/profile/facts/{B} → 404, and B's fact row is unchanged
             B's own bearer still reads B's job and fact.
Depends on:  T-060        Risks: "fixing" a leak by hiding the id in the client, or widening the edit past the one handler the test names. JobRunner.get is unscoped today; a 404 there is the expected product fix, not a new design.
```

### Brief — T-062 Smoke fake providers and one scripted turn
```
T-062 Smoke fake providers and one scripted turn
What:        Hosted Compose can finish one coach reply with no speech models and no network. `compose_smoke` performs that turn after the existing health checks.
Requirements: NFR-015          Decisions/ADRs: ADR-020, ADR-016, D-14
Docs to read: ADR-020; doc 12 deploy-smoke row; T-053 brief (ports, host networking, no speech in the image); backend/providers/base.py LLMProvider and TTSProvider; backend/providers/provider_registry.py; backend/api/ws.py text-turn path
Workflow:    coach-implement, Agent mode, implementer composer-2.5 (D-10). Tests first. Then coach-verify and coach-docs-handoff. Do not mark T-055 done. Do not start T-063.
Files/components touched:
  backend/providers/fake_smoke.py (new)
  backend/providers/provider_registry.py
  backend/core/config.py or the existing profile check that already raises ConfigError — only the fake gate
  deploy/models.smoke.yaml (new; conversation_llm and tts provider fake; other roles unchanged names so the file still loads)
  scripts/compose_smoke
  backend/tests/unit/test_fake_smoke.py (new)
  Do not edit shipped config/models.yaml. Do not edit frontend/, mobile/, or backend/app/.
Out of scope:
  analysis, GEC, ASR, VAD, sending WS end, Review becoming ready
  usage rows and the session cap (T-063)
  a load-test script
  device, Play Store, switching the shipped YAML to OpenAI
Rules:
  fake is registered as a provider name. The factory runs only when profile is hosted and ENGLISH_COACH_SMOKE_FAKES=1. Otherwise ConfigError, including local-offline with the env set, and hosted YAML that names fake while the env is unset.
  fake must not be accepted for analysis_llm or asr_b.
  LLM chat returns one fixed sentence "Smoke coach reply." and does not open a socket. TTS yields one PCM16 chunk at the sample rate the live WebSocket path already expects. Capabilities: no prewarm, no seed, no structured output, no network.
  The scripted check signs in with the existing HMAC Google seam (smoke auth secret and google client id already in deploy/env.example), creates a conversation session, opens /ws/v1, sends hello then mode then one text frame "hello", and requires a coach text frame containing "Smoke coach reply." plus one binary audio frame. Then it stops. It does not send end.
  compose_smoke sets ENGLISH_COACH_SMOKE_FAKES=1 and ENGLISH_COACH_MODELS_CONFIG to deploy/models.smoke.yaml for the api service only. The worker may use the same file. Do not bake a second image.
  Unit test covers the gate (local-offline rejects; hosted without the env rejects; hosted with the env returns the fixed sentence) and one in-process WebSocket text turn. No Docker in pytest.
Verify:      uv run pytest backend/tests/unit/test_fake_smoke.py -q and uv run ruff check . green. bash scripts/compose_smoke if docker info works. If Docker is down, record that in the handoff and do not claim a Compose pass. python3 scripts/docs_check.py after doc edits.
Depends on:  T-053        Risks: a fake that stays on when the env is unset; sending end and starting analysis without models; editing shipped models.yaml
```

### Brief — T-063 Hosted usage meter and session cap
```
T-063 Hosted usage meter and session cap
What:        A hosted paid (non-loopback) provider call stores a usage row. A learner turn after 600 s is refused. The user can read whether today's tokens crossed the alert line.
Requirements: NFR-018          Decisions/ADRs: ADR-021, ADR-018, D-14
Docs to read: ADR-021; doc 09 usage sentence; backend/providers/base.py Usage; the LLM call site that already receives Usage
Workflow:    coach-implement, Agent mode, implementer composer-2.5 (D-10). Tests first. Then coach-verify and coach-docs-handoff. Do not mark T-055 done. Do not start until T-062 is done.
Files/components touched:
  backend/storage/migrations/versions/006_usage.py (new)
  backend/storage/models.py
  the one call site that already handles LLM Usage (write the row there for hosted non-loopback only)
  the HTTP turn route and the WS learner-turn path (cap check)
  GET /api/v1/me/usage
  backend/tests/unit/test_usage_cap.py (new)
Out of scope:
  email, webhooks, new egress, dollar prices, blocking the user at the token threshold
  local-offline behaviour change other than 404 on the new route
  fake provider (T-062), load tests, device, Play Store
Rules:
  usage(user_id, ts, role, provider, units, unit_kind). units = input_tokens + output_tokens. unit_kind = tokens. Scoped by user_id.
  Cap uses session start wall clock. Default 600. Env ENGLISH_COACH_SESSION_CAP_S. 0 disables. Over the cap: HTTP turn upload 409, WS learner turn gets an error frame, session row unchanged. Coach playback already in flight is not cut.
  GET /api/v1/me/usage bearer only. Body includes tokens_today and alert (true when tokens_today exceeds ENGLISH_COACH_USAGE_ALERT_TOKENS, default 100000). One warning log when the threshold is crossed, not on every request. local-offline returns 404. Missing bearer on hosted is 401.
  Loopback providers write no row. The fake provider writes no row.
Verify:      uv run pytest backend/tests/unit/test_usage_cap.py -q and uv run ruff check . green. Tests use a hosted client and a non-loopback stub. No live paid API.
Depends on:  T-062        Risks: writing usage for local Ollama; a cap that applies to local-offline; an unauthenticated usage route
```

### Brief — T-064 GitHub shows only ahmedasif11
```
T-064 GitHub shows only ahmedasif11
What:        On GitHub, new work is attributed to the ahmedasif11 account only. The Cursor co-author line is gone from new commits, and the default branch file list no longer shows `.cursor/` or `.cursorignore`. Those files stay on this machine. Commits already on GitHub are not rewritten; they keep the Cursor co-author trailer.
Requirements: —          Decisions/ADRs: D-12
Docs to read: .cursor/rules/git-workflow.mdc; scripts/git-hooks/pre-commit (add a sibling hook, do not weaken this one); docs/13 §1 and §3 (the workflow stays; only GitHub publication changes)
Workflow:    coach-implement for the hook and ignore rules only. Implementer: composer-2.5 (D-10) because a git hook is a script. Owner turns off Cursor commit attribution in the IDE (agents cannot change that setting). Then coach-docs-handoff. Do not start while T-062 is doing. Do not mark T-055 done.
Files/components touched:
  scripts/git-hooks/commit-msg (new) — strip a trailer line that is exactly `Co-authored-by: Cursor <cursoragent@cursor.com>`
  the hook installer already used for pre-commit (same path; do not invent a second install step)
  .gitignore — ignore `.cursor/` and `.cursorignore`
  git index only: `git rm -r --cached` for those paths so the next commit stops publishing them
  TASKS.md, PROJECT_STATUS.md, HANDOFF.md when the work is done
Out of scope:
  Deleting or moving `.cursor/` on disk. Skills, rules, and agents stay where they are.
  Rewriting, rebasing, or force-pushing history. Commits already on GitHub keep the Cursor co-author. Say that in the handoff. A history rewrite is a separate owner decision.
  Changing git user.name, user.email, or the GitHub account. Local author stays `Ahmed Asif <ahmedasif2073@gmail.com>`; GitHub login is ahmedasif11.
  Uninstalling the Cursor GitHub App. If Settings → Integrations still shows a Cursor app after the trailer is gone, stop and tell the owner. Do not remove apps yourself.
  Product code, T-062, T-063.
Rules:
  Local check after the index change: `.cursor/skills/coach-implement/SKILL.md` still exists on disk, and `git ls-files .cursor .cursorignore` prints nothing.
  The hook edits the commit message file in place and leaves every other trailer and every other line alone.
  Do not use `git rm` without `--cached`. Do not use `git clean`, `git filter-branch`, or `--amend` of old commits.
  Commit attribution in Cursor (the IDE switch that appends the Cursor co-author) is the owner's step. The hook is the repo backstop when that switch is still on.
Verify:      A dry-run message that contains only the Cursor co-author line loses that line after the hook. A message with a different `Co-authored-by` is unchanged. `python3 scripts/docs_check.py` exits 0. `git status` shows `.cursor/` untracked or ignored, and the skill file is still readable on disk. `git log -1` on the commit that lands this task has no `cursoragent@cursor.com` line.
Depends on:  —        Risks: a hook that strips every co-author; `git rm` without `--cached` deleting the workflow; treating old GitHub commits as fixed when they are not
```

### Brief — T-065 Topic pack on the session (backend)
```
T-065 Topic pack on the session (backend)
What:        A learner can start a conversation on one catalog topic. The id is stored on the session and the coach brief gains one TOPIC line. Omitting the id keeps today's free conversation.
Requirements: FR-020          Decisions/ADRs: ADR-022
Docs to read: ADR-022; docs/09 session table (topic_id); backend/conversation/brief.py; backend/api/rest.py create_session; content/prompts/coach_conversation.yaml
Workflow:    coach-implement. Implementer: composer-2.5 (D-10). Then coach-docs-handoff. Do not mark T-055 or T-064 done.
Files/components touched:
  content/topics/packs.yaml (new) — version 1 and exactly these 10 packs (ids stable). Steer is one sentence. Agent-written; owner may edit later.
    workday / A normal workday / Stay on a normal workday. Ask what they do, who they talk to, and one specific moment. Do not quiz.
    interview / A job interview / Practise a friendly job interview. Ask one question at a time about experience and a short example. This is conversation practice, not a score.
    travel / A trip / Stay on a trip they took or want to take. Ask where, who with, and one thing that happened.
    food / Food / Stay on cooking, meals, or eating out. Ask what they like and how they make or order it.
    weekend / The weekend / Stay on last weekend or the coming weekend. Ask what they did or will do, and one detail.
    news / Something in the news / Stay on one news story they choose. Ask what happened and what they think. Do not lecture.
    explain / Explain something / Ask them to explain a process they know, one step at a time. Follow the steps they give.
    small_talk / Meeting someone / Stay on meeting someone new. Ask how they start a conversation and what they talk about.
    presentation / A short talk / Help them practise explaining one idea out loud. Ask them to start, then one follow-up about the main point.
    daily_life / Daily life / Stay on an ordinary day at home. Ask about morning, errands, and one small problem.
  backend/conversation/topics.py (new) — load the YAML with Pydantic; duplicate id or bad slug fails at load; lookup by id
  backend/conversation/brief.py — optional topic line after LEVEL; trim still drops facts, then interests, then goals, and never the TOPIC line
  backend/conversation/persist.py — SessionContext.topic_id
  backend/conversation/engine.py — pass the topic into build_brief only when the brief is first built
  backend/storage/models.py — Session.topic_id Text nullable
  backend/storage/migrations/versions/007_session_topic.py — revises 006; add session.topic_id
  backend/api/schemas.py — optional topic_id on SessionCreateRequest (max 32) and on SessionSummary
  backend/api/rest.py — store topic_id; unknown id is 422 (a small CoachError subclass is fine)
  contracts/openapi.v1.json and clients/ts/api_v1.ts and clients/dart/api_v1.dart regenerated from the app (do not hand-edit the clients)
  backend/tests/unit/test_topics.py (new) and extend test_conversation_brief.py
  docs/09 session sketch already names topic_id; leave other docs to the handoff
Out of scope:
  Web UI, Flutter UI, a topic list route, greeting text changes, role-play (FR-021), writing the topic into scenario, learner-model writes, new dependencies
Rules:
  Omitted topic_id and JSON null store NULL and the brief has no TOPIC line.
  A string of spaces or an unknown id is 422 and creates no session.
  scenario may still be sent; it still becomes PLAN (hidden) and does not replace TOPIC.
  The TOPIC line is byte-stable for the session because it is stored inside brief_json on first start.
  local-offline and hosted behave the same. No network.
Verify:      uv run pytest backend/tests/unit/test_topics.py backend/tests/unit/test_conversation_brief.py backend/tests/unit/test_api_v1.py::test_openapi_snapshot_matches_app backend/tests/unit/test_api_v1.py::test_generated_clients_match_openapi -q
             uv run ruff check on the touched Python files
             python3 scripts/docs_check.py exits 0
             Tests must show: known id stored and TOPIC line present; omitted id has no TOPIC line; unknown id is 422; TOPIC survives a tiny brief_token_cap that drops facts
Depends on:  T-063        Risks: a topic line that changes between turns (breaks the prefix cache); treating scenario as the pack id
```

## Phase P2 — Teach & Master (grammar)
> Owner approved for implementation 2026-12-10. Design is docs 07 §10, 08 §2.2/§4.2/§5, 09 P2 tables, 10 §3.1/§4/§11, 12 §1.1. Do not redesign. **ADR-023 (Gemini) is postponed: no task.** **T-055 stays open** and does not block these tasks. One `doing` at a time. Implementer for every code task: **`composer-2.5`** (D-10). This session plans only.
> **FR-029** ("do it again" retell) had no flow in docs 07–10 and moved to P4 (DECISIONS 2026-12-11; T-084, T-095).
> **Same files run in order:** conversation + coach prompt T-066 → T-067; learner + `config/mastery.yaml` T-068 → T-069; content T-070 → T-071; `analysis/` T-072 → T-073; `practice/` T-074 → T-077; `api/` + OpenAPI + clients T-075 → T-076 → T-078; `frontend/` T-076 → T-079. Migration **008** is T-066 only. Migration **009** is T-069 only (all P2 tables in that one migration, as doc 09). Later tasks do not add migrations.

| ID | Task | Req/Decision | Owner | Depends | Status |
|---|---|---|---|---|---|
| T-066 | `turn.text_live`: deterministic clean after ASR-A; migration 008; history and live caption read it; analysis/learner/review never do | ADR-025, FR-012 | agent (`composer-2.5`) | T-065 | **done** |
| T-067 | Reply rules: prompt `conv.v2`, repeat filter before TTS, nudge schedule from existing `plan_json` targets | ADR-025, FR-020, FR-024 | agent (`composer-2.5`) | T-066 | **done** |
| T-068 | Mastery fold pure function + `config/mastery.yaml` `practice:` (D-09 numbers unchanged) | FR-041, FR-055, AC-6, D-09 | agent (`composer-2.5`) | — | **done** (`624b0c0`) |
| T-069 | Migration 009 (all P2 tables) + Learner service writes: recompute, evidence, due probes, item outcome, detector uses | FR-041, FR-042, FR-043, ADR-002, ADR-018 | agent (`composer-2.5`) | T-068 | **done** (`b7c564a`) |
| T-070 | Content validator G1–G5 (`scripts/validate_content`) on fixtures | FR-050, doc 10 §11.2 | agent (`composer-2.5`) | — | **done** (`ff64e7c`) — 12 tests `[M]` 2026-12-10; good fixture exit 0; bad fixture exit 1 names G1 and G2 |
| T-071 | Eight grammar cards (`reviewed_by_owner: false`) + `gmap.v2` refine rules | FR-050, doc 10 §11.6 | agent (`composer-2.5`) | T-070 | **done** |
| T-072 | Analysis: concept refine, detector `correct_use`, nudge scaffold. Locked evals stay | FR-030, FR-024, ADR-025 | agent (`composer-2.5`) | T-067, T-069, T-071 | **done** |
| T-073 | Stage 10b personal-item guard + Review `practise` field | FR-056, doc 08 §4.2 | agent (`composer-2.5`) | T-072 | **done** 2026-12-10 — `practise` on each focus point (null when no card); `personal_item` after one temperature-0 corrector call; skip when the job is past 540 s. 17 review pytest + ruff `[M]` |
| T-074 | Practice stage machine, item load, text evaluator, ladder, verdict (no HTTP, no ASR) | FR-051, FR-052, FR-053, FR-054 | agent (`composer-2.5`) | T-069, T-071 | **done** |
| T-075 | Practice HTTP routes (JSON attempts) + session mode `practice` + OpenAPI/clients | FR-051, NFR-014, NFR-017 | agent (`composer-2.5`) | T-074 | **done** 2026-12-10 — 13 practice-api pytest + OpenAPI/client snapshot tests `[M]`; session mode `practice` without analyze job |
| T-076 | Temp learner audio until the job ends; existing archives deleted on the first sweep | ADR-024, FR-014 | agent (`composer-2.5`) | T-073 | **done** |
| T-077 | Spoken practice attempts (ASR-B check, clip deleted in the request) | FR-052, ADR-024, doc 08 §5 | agent (`composer-2.5`) | T-075, T-076 | **done** 2026-12-10 — `0ca883b`; spoken+engine+api pytest **37** passed `[M]`; ruff clean. Form check for non-`past_simple` cards compares detector spans to `correct_sentence` |
| T-078 | Planner + Today/mastery/metrics routes + simulated learner | FR-044, FR-042, FR-070, AC-5 | agent (`composer-2.5`) | T-069, T-075 | **done** 2026-12-10 — `d02bfdf`, `2384c28`; 11 planner pytest + 2 OpenAPI/client tests `[M]`; ruff clean. No LLM. Real-use half of AC-5 stays T-081 |
| T-079 | Web: Practice, Today, Progress; Review "Practise this" enabled | FR-044, FR-050, FR-070 | agent (`composer-2.5`) | T-076, T-078 | **done** 2026-12-10 — `046398b`, `655167d`; `pnpm typecheck && pnpm test && pnpm build` green (**86** Vitest) `[M]`. Accept on `open`; Skip on `open` or `accepted`. No browser pass (app not running). |
| T-080 | Flutter: same three screens; playback already hidden if T-076 removed it | FR-044, FR-070, NFR-014 | agent (`composer-2.5`) | T-079 | **done** 2026-12-10 — mobile `flutter test` 19 passed |
| T-081 | P2 exit: AC-4/5/6 evidence, owner card review, two weeks of use. No features | AC-4, AC-5, AC-6 | agent+owner | T-079, T-080 | **open** — evidence `evals/reports/t081-p2-exit-2026-12-10.md`. Exit not closed. AC-6 unit test and simulated learner passed `[M]` 2026-12-10. Eight cards still `reviewed_by_owner: false`. Two weeks of use and Playwright have no run. Suite: 2 failed, 759 passed, 1 skipped. |
| T-082 | Hosted app answers `/api/health/ready` when Alembic is not at head (lifespan must not select `concept.card_path` on revision 004) | NFR-015 | agent (`composer-2.5`) | T-069 | **done** 2026-12-11 — lifespan calls `sync_concepts` only when `schema_at_head`; `test_hosted_ready_requires_migrations` 1 passed `[M]`; ruff clean |
| T-083 | Single-writer scan matches doc 10: `Recommendation(` allowed in `planner/`, `PracticeRun(` allowed in `practice/`. Other learner tables stay in `learner/` | ADR-002, doc 10 §4, §11.1 | agent (`composer-2.5`) | T-081 | **done** 2026-12-10 — test only; `test_learner_single_writer.py` 1 passed; ruff clean. Owner: follow doc 10, do not move the inserts. |
| T-100 | Web spoken practice: mic → 16 kHz mono WAV → existing multipart attempt. Typed fallback stays | FR-052, ADR-024 | agent (`composer-2.5`) | T-077, T-079 | **done** 2026-12-11 — Record/Stop, 30 s cap releases the mic, Leave releases the mic. Frontend **96** Vitest + typecheck + build `[M]`. No browser mic pass. Flutter practice stays typed. |
| T-101 | Flutter spoken practice: existing `record` capture → 16 kHz mono WAV → existing multipart attempt. Typed fallback stays | FR-052, NFR-014, ADR-024 | agent (`composer-2.5`) | T-080, T-077 | **done** 2026-12-11 — Record/Stop, 30 s cap stops the mic, Leave and dispose stop the mic. `flutter test` **26** passed `[M]`. No device run. |

### Brief — T-066 Live text
```
T-066 Live text
What:        After ASR-A, code writes turn.text_live. Conversation history and the live caption read it. Analysis, Review, and the Learner Model keep reading text_display / text_verbatim.
Requirements: ADR-025, FR-012          Decisions/ADRs: ADR-025, ADR-003
Docs to read: doc 08 §2.2 clean rules; doc 09 turn.text_live and migration 008; doc 12 §1.1 "Live text split"
Workflow:    coach-implement, Agent mode, implementer composer-2.5 (D-10). Tests first. Then coach-verify and coach-docs-handoff. Do not mark T-055 done.
Files/components touched:
  backend/storage/migrations/versions/008_turn_text_live.py (revises 007; nullable text_live)
  backend/storage/models.py
  the voice path that persists ASR-A text (write text_live in the same turn row)
  backend/conversation/history.py (read text_live; NULL falls back to text_display)
  live asr caption payload (text_live)
  backend/tests/unit/test_text_live.py (new)
Out of scope:
  conv.v2, the repeat filter, nudges (T-067)
  any change to analysis, grammar, or review quote text
  a new model or dependency
Rules:
  Clean is doc 08 §2.2 rules (1)–(3) only. Never substitute, reorder, or change an inflection. Empty clean result stores the raw ASR-A text. A typed turn stores the typed text in both columns.
  Static test: no file under backend/analysis/, backend/learner/, or review builders reads text_live.
Verify:      uv run pytest backend/tests/unit/test_text_live.py -q and uv run ruff check on the touched files. Table cases: fillers dropped; "I I went" and "to the to the" collapsed; stutter prefix dropped; words on the real-word list kept; inflection unchanged.
Depends on:  T-065        Risks: analysis quoting cleaned text; a second migration for the same column
```

### Brief — T-067 Reply rules
```
T-067 Reply rules
What:        The coach prompt is conv.v2. A code filter drops repeated questions and repeated sentences before TTS. A nudge can be attached when the session already has probe targets.
Requirements: FR-020, FR-024          Decisions/ADRs: ADR-025, ADR-013, ADR-022
Docs to read: doc 08 §2.2 prompt, repeat filter, probe nudge; doc 10 §11.7 conversation.repeat_filter and conversation.nudge; doc 12 §1.1 "Reply rules"
Workflow:    coach-implement, Agent mode, implementer composer-2.5 (D-10). Tests first. Then coach-verify and coach-docs-handoff.
Files/components touched:
  content/prompts/coach_conversation.yaml (conv.v2; greeting template unchanged)
  config/app.yaml (repeat_filter 0.6 / 0.8 / 4 words; nudge turn ≥ 3, gap 4, ≤ 2 per target, ≥ 4 words — all [E])
  backend/conversation/engine.py (filter between chunker and TTS; nudge line)
  backend/conversation/history.py (stored coach text is the kept text; nudge bytes stable)
  backend/tests/unit/test_reply_rules.py (new)
Out of scope:
  the planner (T-078). If plan_json has no probe targets, send no nudge
  an LLM call to paraphrase feedback
  topic-pack behaviour (ADR-022 stays)
Rules:
  Jaccard thresholds come from config, not literals in the engine. If every sentence would be dropped, keep the reply unchanged. Dropped count goes to latency_json.rep_dropped. The coach row stores only kept sentences.
  Nudge text is the hidden line in doc 08 §2.2, ≤ 25 tokens, topic-only steer. Eligible only on the config gates. Store session.plan_json.nudges[] as {concept_id, coach_idx, due}. History rebuild with those nudges is byte-identical.
Verify:      uv run pytest backend/tests/unit/test_reply_rules.py backend/tests/unit/test_text_live.py -q and uv run ruff check on the touched files. Cases: a repeated question is dropped; a reply that would become empty is kept; a nudge is skipped before turn 3; history bytes match when nudges are present.
Depends on:  T-066        Risks: captions racing ahead of audio; a filter that empties the reply; a nudge that names the grammar rule
```

### Brief — T-068 Mastery fold
```
T-068 Mastery fold
What:        A pure function returns Unassessed, Needs practice, Improving, or Mastered from confirmed observations. Exercises alone never yield Mastered.
Requirements: FR-041, FR-055, AC-6          Decisions/ADRs: D-09, ADR-002
Docs to read: doc 10 §3.1; doc 05 §5 and §6 (numbers only, do not retune); config/mastery.yaml; doc 12 §1.1 "Mastery fold"
Workflow:    coach-implement, Agent mode, implementer composer-2.5 (D-10). Tests first. No I/O in the fold. Then coach-verify and coach-docs-handoff.
Files/components touched:
  backend/learner/mastery.py (new)
  config/mastery.yaml — add practice: with the adaptation numbers already written in doc 05 §7 (85%, 50%, queue cap 12, 3 rung-3 fails). Do not change D-09 thresholds.
  backend/tests/unit/test_mastery_fold.py (new)
Out of scope:
  database tables (T-069), HTTP, the planner, practice runs
Rules:
  Card-derived evidence counts only when the concept is reviewed_by_owner and detail.card_version matches. Rung 2 multiplies weight by 0.6. self_repair and gap are ignored. Regression: mastered plus ≥ 2 errors in the last 5 independent observations → Improving, regressed set.
Verify:      uv run pytest backend/tests/unit/test_mastery_fold.py -q and uv run ruff check on the touched files. Include a property test: any sequence of exercise observations stays at or below Improving. Each of criteria (a)–(e) must be able to change the state by itself. Decay, unreviewed-card exclusion, and the anchor rule for (d) are separate cases.
Depends on:  —        Risks: retuning a D-09 number; counting unreviewed card evidence
```

### Brief — T-069 Learner service P2 writes
```
T-069 Learner service P2 writes
What:        Migration 009 creates the P2 tables. The Learner service is the only writer of mastery, practice outcomes, and detector correct_use.
Requirements: FR-041, FR-042, FR-043          Decisions/ADRs: ADR-002, ADR-018, D-09
Docs to read: doc 09 P2 tables and the migration 009 sentence; doc 10 §3 P2 additions and §3.1; doc 05 §5 observation mapping
Workflow:    coach-implement, Agent mode, implementer composer-2.5 (D-10). Tests first. Then coach-verify and coach-docs-handoff.
Files/components touched:
  backend/storage/migrations/versions/009_p2_tables.py (revises 008)
  backend/storage/models.py
  backend/learner/service.py, backend/learner/evidence.py (new if needed)
  backend/tests/unit/test_learner_p2.py (new)
Out of scope:
  HTTP routes (T-075, T-078), analysis stage code (T-072), the practice engine (T-074)
  a second migration that splits these tables
Rules:
  One migration for every P2 table in doc 09 (mastery_state, mastery_history, practice_run, attempt, exercise_item, recommendation, concept.card_path) plus the (user_id, concept_id) indexes. Down-migration drops them and does not touch observations.
  recompute, mastery_map, evidence, due_probes, record_item_outcome, and insert_detector_uses take user_id and call the T-068 fold. record_item_outcome writes exactly one observation from the final rung (doc 05 §5). No other module writes these tables (extend the existing single-writer static test).
Verify:      uv run pytest backend/tests/unit/test_learner_p2.py backend/tests/unit/test_mastery_fold.py -q and uv run ruff check on the touched files. A second user cannot read the first user's mastery. rebuild_mastery recreates state from observations after a down/up.
Depends on:  T-068        Risks: a route or analysis job writing mastery tables directly; splitting 009 into later migrations
```

### Brief — T-070 Content validator
```
T-070 Content validator
What:        A script rejects a card item that fails guards G1–G5. Unit tests use fixtures and do not call a model.
Requirements: FR-050          Decisions/ADRs: doc 10 §11.2
Docs to read: doc 10 §11.2 and §11.6 card fields; doc 12 §1.1 "Item guards"
Workflow:    coach-implement, Agent mode, implementer composer-2.5 (D-10). Tests first. Then coach-verify and coach-docs-handoff.
Files/components touched:
  scripts/validate_content.py (new)
  backend/practice/items.py — guard checks only, imported by the script (no engine)
  backend/tests/unit/test_item_guards.py (new)
  one good and one bad fixture card under backend/tests/fixtures/cards/
Out of scope:
  the eight product cards (T-071)
  a live Ollama call in pytest. G2's model run is a script flag the owner can use later; the committed guard_json on fixtures is the test input
Rules:
  An item that fails is reported and not treated as servable. G4 runs on normalised text. G5 types are choose/error_spot S3, fill/transform S2, speak_guided S2, speak_free S1.
Verify:      uv run pytest backend/tests/unit/test_item_guards.py -q and uv run ruff check on the touched Python. The good fixture exits 0. The bad fixture exits non-zero and names the guard.
Depends on:  —        Risks: pytest calling the analysis model; a guard that accepts a leaked answer
```

### Brief — T-071 Eight grammar cards
```
T-071 Eight grammar cards
What:        Eight grammar cards and gmap.v2 refine rules exist on disk. Every card is reviewed_by_owner false. The validator accepts them.
Requirements: FR-050          Decisions/ADRs: D-02, doc 10 §11.6
Docs to read: doc 10 §11.6 concept ids; doc 08 §4.2 refine examples; content/concepts/grammar_map.yaml (P1 map, do not delete catch-alls)
Workflow:    coach-implement, Agent mode, implementer composer-2.5 (D-10). Then coach-verify and coach-docs-handoff. Agent-written cards; the owner reviews them in T-081.
Files/components touched:
  content/concepts/cards/<id>.yaml for the eight ids in doc 10 §11.6
  content/concepts/grammar_map.yaml — add gmap.v2 refine rules; keep P1 catch-alls
  concept index card_path values if the loader already reads the index
Out of scope:
  setting reviewed_by_owner true
  analysis code that applies the rules (T-072)
  new concept ids beyond the eight
Rules:
  Each card has explain, forms, contrast, examples with why, common mistakes, an L1 note for urdu plus default, detector.opportunity, probe_topics with no grammar terms, ladder.prompt, and ≥ 10 seed items that pass T-070. card_version is 1.
Verify:      python3 scripts/validate_content.py exits 0 on the eight cards. uv run pytest backend/tests/unit/test_item_guards.py -q. uv run ruff check if Python changed.
Depends on:  T-070        Risks: a card that names a concept outside the eight; marking a card owner-reviewed
```

### Brief — T-072 Analysis refine and correct use
```
T-072 Analysis refine and correct use
What:        Stage 6 can move a finding from a P1 catch-all onto one of the eight cards when a gmap.v2 rule matches. Stage 10 can write a confirmed correct_use. A nudge already stored on the session sets that turn's scaffold.
Requirements: FR-030, FR-024          Decisions/ADRs: ADR-025, DECISIONS 2026-11-13 (catch-alls stay)
Docs to read: doc 08 §4.2 first three bullets; doc 10 §3 insert_detector_uses; doc 12 §1.1 "Regression"
Workflow:    coach-implement, Agent mode, implementer composer-2.5 (D-10). Tests first. Then coach-verify and coach-docs-handoff. Replay locked evals; do not retune.
Files/components touched:
  backend/analysis/grammar.py (refine after the existing category map)
  backend/analysis/persist.py (stage 10 detector + nudge scaffold)
  backend/tests/unit tests for refine, correct_use, and scaffold
Out of scope:
  stage 10b and the Review practise field (T-073)
  rewriting old observations
  a new POS tagger or dependency
Rules:
  No refine match → the P1 catch-all. detail_json.category_id is still stored. correct_use is confirmed only when all three corrector samples left the span unchanged, ASR-A and ASR-B agree on the span, and no edit for that concept touches the sentence. Otherwise suspected, and suspected does not count. A nudge whose due flag is set → S0 delayed_probe on the next learner turn; a nudge that is not due → S1; every other conversation observation stays S0.
Verify:      uv run pytest on the new analysis tests -q, uv run ruff check on the touched files, and uv run python -m evals.harness (default locked gates still pass). Do not start a new model run beyond that replay.
Depends on:  T-067, T-069, T-071        Risks: rewriting P1 observations onto the new concepts; a refine rule that fires on the locked gold set and drops precision below 0.85
```

### Brief — T-073 Personal items and Review practise link
```
T-073 Personal items and Review practise link
What:        A Review focus point can seed a personal error-spot item only after one temperature-0 corrector call accepts the corrected sentence. review.v1 gains practise: {concept_id, observation_id} or null.
Requirements: FR-056          Decisions/ADRs: doc 08 §4.2 stage 10b; doc 10 §11.5 review.v1 additive fields
Docs to read: doc 08 §4.2 stage 10b; doc 10 §11.5 last paragraph
Workflow:    coach-implement, Agent mode, implementer composer-2.5 (D-10). Tests first. Then coach-verify and coach-docs-handoff.
Files/components touched:
  backend/analysis/review.py and the stage-10b hook in the analysis job
  backend/tests for 10b skip and the practise field
Out of scope:
  audio: false (T-076)
  the Practice button in the web UI (T-079)
  more than 3 corrector calls
Rules:
  Zero edits on corrected_text → the observation may seed an item. Any edit → it may not. If the job is already past 540 s, skip 10b and those focus points stay on curated items. practise is null when the concept has no card. Existing review fields stay.
Verify:      uv run pytest on the new review tests -q and uv run ruff check on the touched files. One case skips 10b when the clock is past 540 s. One case sets practise null when there is no card.
Depends on:  T-072        Risks: a 10b call that pushes a 579 s job over the 600 s NFR-006 bar; dropping existing review fields
```

### Brief — T-074 Practice engine
```
T-074 Practice engine
What:        A practice run moves diagnose → teach → noticing → controlled → guided → transfer → verdict, with the ladder and the adaptation rules. Text items are scored in code. No HTTP and no ASR in this task.
Requirements: FR-051, FR-052, FR-053, FR-054          Decisions/ADRs: doc 05 §7, doc 10 §11.1–11.3
Docs to read: doc 10 §11.1, §11.2, §11.3 text rules; doc 05 §5 and §7; doc 12 §1.1 "Practice stage machine"
Workflow:    coach-implement, Agent mode, implementer composer-2.5 (D-10). Tests first. Then coach-verify and coach-docs-handoff.
Files/components touched:
  backend/practice/engine.py, backend/practice/items.py, backend/practice/evaluator.py
  backend/tests/unit/test_practice_engine.py (new)
Out of scope:
  HTTP (T-075), spoken audio (T-077), an LLM feedback paraphrase (config practice.paraphrase stays false)
Rules:
  Outcomes go through LearnerService.record_item_outcome, one observation per item from the final rung. Feedback text comes from the card only. Noticing is skipped when the learner has no own errors for the concept. Controlled adaptation uses config/mastery.yaml practice: (T-068). Three consecutive rung-3 fails end the run as Needs more. Verdict is Improving only when mean credit ≥ 0.65 and ≥ 1 spoken item succeeded at rung 1–2; this task's text-only run therefore ends Needs more. speak_free never receives a form hint. A failing guard drops the item and logs it in stage_log_json.
Verify:      uv run pytest backend/tests/unit/test_practice_engine.py -q and uv run ruff check on the touched files. Cover every transition, end from each stage, both adaptation branches, the ladder credits 1.0 / 0.6 / 0.2, and a single re-queue.
Depends on:  T-069, T-071        Risks: the engine writing observation rows itself; a text-only run returning Mastered
```

### Brief — T-075 Practice HTTP
```
T-075 Practice HTTP
What:        The practice routes in doc 10 §11.5 that create and advance a run accept JSON answers. A run is a session with mode practice and does not start an analysis job.
Requirements: FR-051, NFR-014, NFR-017          Decisions/ADRs: ADR-017, ADR-018
Docs to read: doc 10 §11.5 practice rows only (not plan/learner/consent)
Workflow:    coach-implement, Agent mode, implementer composer-2.5 (D-10). Tests first. Then coach-verify and coach-docs-handoff.
Files/components touched:
  backend/api practice routes and schemas
  session create path: mode practice is allowed (today it is 422)
  contracts/openapi.v1.json, clients/ts, clients/dart regenerated from the app
  backend/tests/unit/test_practice_api.py (new)
Out of scope:
  multipart audio (T-077 returns 422 AUDIO_LATER until then, or omit the multipart branch)
  plan, mastery, and metrics routes (T-078)
  PUT /me/consent (ADR-023 postponed; do not add it)
Rules:
  user_id comes from auth only. Another user's run is 404. Idempotency-Key on POST /practice/runs. A second active session is 409 SESSION_ACTIVE. Unknown concept or missing card is 404 NO_CARD. local-offline uses the launch token; hosted uses the bearer. Card responses contain no answer keys.
Verify:      uv run pytest backend/tests/unit/test_practice_api.py backend/tests/unit/test_api_v1.py::test_openapi_snapshot_matches_app backend/tests/unit/test_api_v1.py::test_generated_clients_match_openapi -q and uv run ruff check on the touched files.
Depends on:  T-074        Risks: a practice session that enqueues analyze_session; answer keys in the card payload
```

### Brief — T-076 Temp audio
```
T-076 Temp audio
What:        Learner audio is deleted when its analysis job ends. A sweep deletes older temp files and the archived WAVs left from before this task. Review no longer offers playback.
Requirements: FR-014          Decisions/ADRs: ADR-024 (supersedes ADR-010)
Docs to read: ADR-024; doc 09 §3 and §5 audio sentences; doc 12 §1.1 "Temp audio"; DECISIONS §D
Workflow:    coach-implement, Agent mode, implementer composer-2.5 (D-10). Tests first. Then coach-verify and coach-docs-handoff.
Files/components touched:
  voice persist path (temp dir, audio_path reused)
  storage retention + export
  jobs/analyze.py terminal hook (done, failed after the last attempt, cancelled)
  GET /api/v1/audio/{turn_id} → 404 AUDIO_NOT_RETAINED
  review.v1 audio: false
  Settings retention copy, web and Flutter playback controls hidden
  env ENGLISH_COACH_TEMP_AUDIO_TTL_S default 86400 [E]
Out of scope:
  a new migration
  practice-clip scoring (T-077 uses the same delete helper)
  Gemini
Rules:
  Export zip has no audio. Session delete, delete-all, and delete-my-account also delete temp audio. Stage 2 with no file records no_audio and caps findings at suspected (existing degrade). The first sweep deletes pre-upgrade archives.
Verify:      uv run pytest on the new temp-audio tests -q and uv run ruff check on the touched files. Fake clock: job done, failed, and cancelled each leave no learner WAV. Export contains no audio. GET audio is 404 AUDIO_NOT_RETAINED. Frontend tests that rendered a player are updated, not deleted without a replacement assertion.
Depends on:  T-073        Risks: deleting audio while a job is still queued; leaving the old 90-day archive behaviour in one profile
```

### Brief — T-077 Spoken practice
```
T-077 Spoken practice
What:        A guided or free spoken item accepts an uploaded clip, scores it with the card detector on ASR-B, and deletes the clip before the response returns.
Requirements: FR-052          Decisions/ADRs: ADR-024, doc 08 §5 P2 scope
Docs to read: doc 08 §5 P2 scope; doc 10 §11.3 spoken paragraph
Workflow:    coach-implement, Agent mode, implementer composer-2.5 (D-10). Tests first, on transcript fixtures, not live models. Then coach-verify and coach-docs-handoff.
Files/components touched:
  backend/practice/evaluator.py spoken branch
  POST .../attempts multipart
  ASR-B pre-acquire when the run enters guided
  backend/tests/unit/test_practice_spoken.py (new)
Out of scope:
  GEC or an LLM rubric on the attempt (doc 08 §5 steps 2 and 3)
  keeping the clip
Rules:
  Upload limits match POST /sessions/{id}/turns (wav / ogg-opus / m4a-aac, ≤ 30 s, 16 kHz). correct / incorrect / not_attempted follow doc 08 §5. confirmed only when ASR-A and ASR-B agree on the span; otherwise suspected. ASR-B down → "spoken check unavailable", accept a typed answer, record it as text; a typed S1 answer writes no observation. The temp file is gone on success and on error.
Verify:      uv run pytest backend/tests/unit/test_practice_spoken.py -q and uv run ruff check on the touched files. Fixtures: agree → confirmed; disagree → suspected; detector does not fire → not_attempted. Assert the temp path is absent after both a success and a raised error.
Depends on:  T-075, T-076        Risks: a clip left in the data dir; loading the analysis LLM beside ASR-B
```

### Brief — T-078 Planner and progress API
```
T-078 Planner and progress API
What:        GET /plan/today returns at most three items, each with one cited reason. Mastery, evidence, and 30-day metrics are readable. A simulated learner changes Today after performance changes.
Requirements: FR-042, FR-044, FR-070, AC-5          Decisions/ADRs: doc 10 §4, ADR-018
Docs to read: doc 10 §4 P2 detail and §11.5 plan/learner rows; doc 12 §1.1 "Planner" and "Simulated learner"
Workflow:    coach-implement, Agent mode, implementer composer-2.5 (D-10). Tests first. The planner does not call an LLM. Then coach-verify and coach-docs-handoff.
Files/components touched:
  backend/planner/planner.py (new)
  config/app.yaml planner: block with the [E] numbers in doc 10 §4
  plan and learner routes in doc 10 §11.5
  OpenAPI + generated clients
  backend/tests/unit/test_planner.py (new)
Out of scope:
  the web screens (T-079)
  PUT /me/consent
Rules:
  Reason text is one template filled from evidence (quote, date, or probe due). Cold start with no confirmed evidence scores 0. Fewer than 3 analyzed conversations ranks the conversation item first. Skip excludes that concept for the UTC day. Rebuild keeps done and skipped rows. Another user's plan is 404.
Verify:      uv run pytest backend/tests/unit/test_planner.py and the OpenAPI snapshot tests -q, uv run ruff check on the touched files. The simulated-learner case (no models) shows the true weak concept inside 5 days and no Mastered before a 7-day span plus a delayed probe.
Depends on:  T-069, T-075        Risks: an LLM-written reason; a plan item with two reasons; Mastered from the simulation's exercises alone
```

### Brief — T-079 Web Practice, Today, Progress
```
T-079 Web Practice, Today, Progress
What:        The web app can open Today, start Practice from Review, finish a text run, and open Progress. Practise is no longer a dead control.
Requirements: FR-044, FR-050, FR-070          Decisions/ADRs: ADR-014, ADR-017
Docs to read: doc 07 §10 demo path; doc 10 §11.5; frontend routes for Review and the disabled Practise control
Workflow:    coach-implement, Agent mode, implementer composer-2.5 (D-10). Then coach-verify. Browser-check the three screens against the local app if it is already running; if it is not, say so and rely on Vitest.
Files/components touched:
  frontend pages /today/, /practice/, /progress/
  Review "Practise this" when practise is non-null; hidden when null
  frontend tests for those screens
Out of scope:
  adding Playwright (it is not in the repo). The doc 12 E2E row stays open for T-081
  Flutter (T-080)
  spoken capture UI beyond posting a file the API already accepts
Rules:
  Calls go to /api/v1. local-offline keeps the launch token. No answer keys in the client. Unreviewed cards show the draft badge from the API flag.
Verify:      cd frontend && pnpm typecheck && pnpm test && pnpm build. Vitest covers: null practise hides the button; Today renders one reason; Progress renders the four state names.
Depends on:  T-076, T-078        Risks: a second API client that skips v1; showing answer keys in the page source
```

### Brief — T-080 Flutter Practice, Today, Progress
```
T-080 Flutter Practice, Today, Progress
What:        The Android app can open Today, Practice, and Progress using the generated Dart client.
Requirements: FR-044, FR-070, NFR-014          Decisions/ADRs: ADR-017, D-14
Docs to read: mobile/ structure from T-054; doc 10 §11.5
Workflow:    coach-implement, Agent mode, implementer composer-2.5 (D-10). Then coach-verify. No device run in this task.
Files/components touched:
  mobile/ screens and the generated client if T-078 changed it
  mobile tests
Out of scope:
  a Play Store submission (T-055)
  a new plugin
Rules:
  API_BASE has no trailing slash, same as T-054. Playback stays hidden (T-076).
Verify:      flutter test in mobile/ (the SDK path recorded in T-055 if flutter is not on PATH). Skip and record if the SDK is missing. Do not claim a device pass.
Depends on:  T-079        Risks: a hand-edited client that drifts from OpenAPI
```

### Brief — T-081 P2 exit verify
```
T-081 P2 exit verify
What:        Record evidence against AC-4, AC-5, and AC-6. This task adds no features. A gate with no run stays open and is named.
Requirements: AC-4, AC-5, AC-6          Decisions/ADRs: D-09, ADR-024
Docs to read: ROADMAP P2 exit; doc 12 §1.1; doc 10 §11.6
Workflow:    coach-verify, Agent mode. No application code (D-10). A gap that needs code is a later task for composer-2.5. coach-docs-handoff after the evidence file. Do not mark T-055 done.
Files/components touched:
  evals/reports/t081-p2-exit-<date>.md (evidence only)
  TASKS.md, PROJECT_STATUS.md, HANDOFF.md, ROADMAP.md
Out of scope:
  designing FR-029
  Gemini
  marking a card reviewed_by_owner true inside this task (the owner edits the flag after reading the card)
Verify:
  uv run pytest -q
  uv run ruff check .
  uv run python -m evals.harness
  cd frontend && pnpm test
  flutter test if the SDK used for T-080 is present
Exit reading (do not close T-081 unless every line has evidence):
  AC-6 unit test still passes
  simulated learner (AC-5) still passes
  eight cards exist and the owner has set reviewed_by_owner true on at least eight after reading them
  two weeks of real use and at least three concepts moved Needs practice → Improving are owner-reported
  Playwright E2E is still absent unless a later task added it; name that gap
  T-055 is still open
Depends on:  T-079, T-080        Risks: closing the phase because unit tests are green while the owner has not used Practice
```

### Brief — T-082 Ready route on a pre-009 schema
```
T-082 Ready route on a pre-009 schema
What:        A hosted app whose database is not at Alembic head still serves GET /api/health (200) and GET /api/health/ready (503, reason migrations). Lifespan must not query concept.card_path until the schema is at head. After run_migrations, ready is 200. Found by T-081: test_hosted_ready_requires_migrations.
Requirements: NFR-015          Decisions/ADRs: D-18, ADR-002
Docs to read: doc 10 §11.6 (card_path is migration 009); backend/tests/unit/test_runtime_split.py test_hosted_ready_requires_migrations
Workflow:    coach-implement, Agent mode, implementer composer-2.5 (D-10). The failing test is the spec. Then coach-verify and coach-docs-handoff. Do not mark T-081 or T-055 done. Do not set reviewed_by_owner.
Files/components touched:
  backend/main.py lifespan (sync_concepts)
  the existing test only if the assertion text is wrong (it is not)
Out of scope:
  moving PracticeRun or Recommendation inserts (NEEDS-OWNER; see T-081 evidence)
  Playwright
  card review
Verify:
  uv run pytest -q backend/tests/unit/test_runtime_split.py::test_hosted_ready_requires_migrations
  uv run ruff check .
Depends on:  T-069        Risks: skipping concept sync on a current database and serving an empty concept list
```

### Brief — T-083 Single-writer scan matches doc 10
```
T-083 Single-writer scan matches doc 10
What:        test_single_writer_no_direct_observation_fact_mutations passes. Recommendation( is allowed under backend/planner/. PracticeRun( is allowed under backend/practice/. Observation, Dispute, ProfileFact, MasteryState, MasteryHistory, Attempt, and ExerciseItem stay forbidden outside learner/ and storage/. Owner 2026-12-10: follow the approved design (doc 10 §4 and §11.1), not a move of those inserts into learner/.
Requirements: ADR-002          Decisions/ADRs: ADR-002
Docs to read: doc 10 §4; doc 10 §11.1; ADR-002
Workflow:    coach-implement, Agent mode, implementer composer-2.5 (D-10). Test only. Then coach-verify and coach-docs-handoff. Do not mark T-081 or T-055 done. Do not set reviewed_by_owner.
Files/components touched:
  backend/tests/unit/test_learner_single_writer.py
Out of scope:
  moving inserts
  planner.py and practice/engine.py behaviour
  T-082
  Playwright
Verify:
  uv run pytest -q backend/tests/unit/test_learner_single_writer.py
  uv run ruff check backend/tests/unit/test_learner_single_writer.py
Depends on:  T-081        Risks: allowing a whole package so Observation( in planner/ or practice/ would also pass
```

### Brief — T-100 Web spoken-practice mic capture
```
T-100 Web spoken-practice mic capture
What:        A spoken practice item records from the microphone on a user click, builds a 16 kHz mono PCM16 WAV of at most 30 s, and posts it with the existing multipart attempt API. A typed answer still works when there is no recording. The file picker goes away.
Requirements: FR-052          Decisions/ADRs: ADR-024 (server already deletes the clip; this task does not keep or play it)
Docs to read: doc 10 §11 spoken upload paragraph; doc 08 §5 "As built (T-077)"; .cursor/rules/frontend-nextjs.mdc audio bullet; frontend/src/components/TalkScreen.tsx startMic; frontend/public/pcm-capture-worklet.js; frontend/src/audio/pcm.ts
Workflow:    coach-implement, Agent mode, implementer composer-2.5 (D-10). Tests first for the WAV builder. Then coach-verify (frontend only) and coach-docs-handoff. Do not mark T-081 or T-055 done. Do not set reviewed_by_owner.
Files/components touched:
  frontend/src/audio/pcm.ts (export a resample that does not touch the Talk pcmCarry)
  frontend/src/audio/wav.ts (new) and frontend/src/audio/wav.test.ts
  frontend/src/components/PracticeScreen.tsx
  frontend/src/components/PracticeScreen.test.tsx (new)
Out of scope:
  backend, OpenAPI, clients, Flutter
  playing the clip
  a new capture plugin
  file upload
Rules:
  getUserMedia only on Record, with echoCancellation: true and channelCount: 1. Same AudioWorklet and silent-gain graph as Talk (public/pcm-capture-worklet.js). Do not call float32ToPcm16Frames from this screen (it shares Talk's module-level carry). Accumulate Int16 at 16 kHz. Stop at 30 s (480000 samples) and ignore further samples. WAV is RIFF/WAVE, 1 channel, 16000 Hz, 16-bit. Empty capture does not POST. Mic denial or a missing AudioContext shows an error and does not POST. Headphones sentence matches Talk: "Use headphones so the coach's voice is not picked up by the microphone." Submit sends the WAV via submitPracticeAttemptAudio when a recording is ready; otherwise the typed answer via submitPracticeAttempt. A non-spoken item has no Record control. Release the mic tracks and close the AudioContext on Stop and on unmount.
Verify:      cd frontend && pnpm typecheck && pnpm test && pnpm build. Vitest: WAV header (rate 16000, 1 channel, 16-bit, data bytes = samples*2); spoken item shows Record; getUserMedia called with echoCancellation; Stop then Submit posts a wav Blob and does not post typed text; mic rejection shows the error and does not post; a text item still submits the typed answer.
Depends on:  T-077, T-079        Risks: sharing Talk's pcmCarry so a practice clip includes leftover frames; a webm MediaRecorder blob the ingest path will reject; leaving the mic open after unmount
```

### Brief — T-101 Flutter spoken-practice mic capture
```
T-101 Flutter spoken-practice mic capture
What:        A spoken practice item records from the microphone on a user tap, using the Talk `record` plugin already in the app, builds a 16 kHz mono PCM16 WAV of at most 30 s, and posts it with the existing multipart attempt API. A typed answer still works when there is no recording. The clip is not played.
Requirements: FR-052, NFR-014          Decisions/ADRs: ADR-024 (server already deletes the clip; this task does not keep or play it)
Docs to read: doc 10 §11 spoken upload paragraph and the T-100 "as built" note; mobile/lib/screens/practice_screen.dart; mobile/lib/audio/capture.dart (PcmCapture); mobile/lib/talk/talk_session.dart (frames are PCM16 16 kHz, frameBytes 640)
Workflow:    coach-implement, Agent mode, implementer composer-2.5 (D-10). Tests first for the WAV builder. Then coach-verify (flutter test only) and coach-docs-handoff. Do not mark T-081 or T-055 done. Do not set reviewed_by_owner.
Files/components touched:
  mobile/lib/audio/wav.dart (new) and mobile/test/wav_test.dart
  mobile/lib/api/api_client.dart (multipart attempt; JSON submitPracticeAttempt stays)
  mobile/lib/screens/practice_screen.dart
  mobile/test/practice_screen_test.dart (new)
Out of scope:
  backend, OpenAPI, clients, web
  a new plugin or a pubspec change
  playing the clip
  Talk's streaming path
Rules:
  Mic starts only on Record, via the existing PcmCapture (AppState.capture). start() false shows an error and does not POST audio. Accumulate the PCM16 frames. Stop at 30 s (480000 samples, 960000 bytes) and stop the capture the same way Stop does. WAV is RIFF/WAVE, 1 channel, 16000 Hz, 16-bit. Empty capture does not POST. Submit sends multipart fields item_id and audio (filename practice.wav) when a recording is ready; otherwise the typed answer via submitPracticeAttempt. A non-spoken item has no Record control. Spoken items still show the typed field. Headphones sentence: "Use headphones so the coach's voice is not picked up by the microphone." Stop the capture on Stop, on the 30 s cap, on Leave, and on dispose. Do not enqueue playback.
Verify:      /home/ahmed-asif/develop/flutter/bin/flutter test in mobile/. WAV header (rate 16000, 1 channel, 16-bit, data bytes = samples*2). Spoken item shows Record. Stop then Submit posts a wav body and does not post the typed JSON answer. Capture start() false shows the error and does not post. A text item still submits the typed answer. Cap stops the capture without a Stop tap.
Depends on:  T-080, T-077        Risks: a second recorder fighting Talk's RecordCapture; a webm blob the ingest path will reject; leaving the mic open after Leave
```

## Phase P4 — Vocabulary · Expression · Scenarios (runs before P3)
> **Gate 1 approved 2026-12-11** (owner: "approve the P4 plan"). **Gate 2 approved 2026-12-11** (owner: "approve P4 for code"). Implementation rows may be briefed and started in the order below. This plan closes neither P2 (T-081) nor PL (T-055). Implementer for every spike or code task: **`composer-2.5`** (D-10).
> **Why P4 before P3:** the ROADMAP rule says P3 goes first only if S5 passes. S5 failed: flag precision 0.49, careful-speech false alarm 0.63 `[M]`. Research on 2026-12-11 found no open, CPU-sized phoneme model with published learner-speech precision clearly above 0.70 `[S]`. L2-ARCTIC fine-tunes are non-commercial `[S]`. P4 fits the owner's D-02 goals (confidence, presenting, choosing the right sentence) and runs on the models already shipped. It reuses P2's practice engine, planner, probes, and nudges.
> **Scope in:** FR-021 scenarios, FR-029 do it again (one retell, doc 05 §9.3), FR-032 full vocabulary capture, FR-058 lexicon + FSRS + productive recall, FR-060 timed talks, FR-071 weekly summary, **FR-087 guided talk** (D-26). **Out:** FR-027 (S8 fail, ADR-028; T-093 dropped), FR-036 discourse analysis (only the point-reason-example markers inside FR-060), FR-061 Ask the coach (→ P5), FR-059 listening (→ P3), any pronunciation feature (→ P3, shaped by S5b), paid providers (ADR-023 postponed).
> **T-081 trial:** the owner asked on 2026-12-13 to build T-091…T-098 before the two-week Practice trial ended. AC-5 evidence from that trial is mixed with lexicon practice. T-081 stays open.
> **Same files run in order:** docs T-084 → T-085 (done); `analysis/` T-090 → T-092 → T-095 (T-093 dropped); `learner/` + migration 010 T-088 only (all P4 tables in one migration, like 009); `practice/` + `planner/` T-091 → T-092; `api/` + OpenAPI + clients in row order; `frontend/` T-097; `mobile/` T-098.

| ID | Task | Req/Decision | Owner | Depends | Status |
|---|---|---|---|---|---|
| T-084 | P4 learning design: doc 05 lexicon capture and status rules, scenario, timed talk, retell, and better-way methodology; doc 04 phase moves (FR-029 → P4, FR-061 → P5) | FR-021, 027, 029, 032, 058, 060, 071 | agent (docs) | gate 1 done | **done** — doc 05 §9.1–§9.5; FR-029 → P4, FR-059 → P3, FR-036 and FR-061 → P5. Numbers `[E]` (DECISIONS 2026-12-11). |
| T-085 | P4 architecture: docs 07–10 and 12 plus ADRs (word lists, lemmatizer, FSRS wrapper, better-way stage and time budget, timed-talk turn policy, scenario content, `lexicon_item.user_id`, migration 010) | NFR-005, 006, 017, ADR-002, 007, 013, 018 | agent (docs) | T-084, T-086 | **done** 2026-12-11 — ADR-026…028, doc 07 §11, doc 08 §2.3 and §4.3, doc 09 migration 010, doc 10 §12, doc 12 §1.2. No better-way stage. Gate 2 approved 2026-12-11. |
| T-086 | Spike S8: better-way rewrites with qwen3:4b-instruct + deterministic guard; owner blind rating decides FR-027 | FR-027, NFR-007 | agent (`composer-2.5`) + owner | gate 1 done | **done** 2026-12-11 — **fail**. Control show rate 0.20 `[M]` (4/20) vs ≤ 0.10 `[E]`. Mean 1.948 s, p50 1.870 s, p95 2.194 s `[M]` (n=60). Owner delegated the 8 shown-row ratings; agent judgment 3/8 = 0.375 meaning kept and better (not a blind owner rating). FR-027 not shipped (ADR-028). |
| T-087 | Spike S5b: re-score the owner's 60 S5 takes with ZIPA-Cr-small int8; result shapes P3 (not a P4 exit item) | FR-033, D-13 | agent (`composer-2.5`) | gate 1 done | **done** 2026-12-11 — both models **fail** on 60/60 takes. ZIPA precision 0.34, careful false-alarm 0.77, RTF 0.012, peak RSS 172 MB `[M]`. POWSM precision 0.30, careful false-alarm 0.77, RTF 0.085, peak RSS 348 MB `[M]`. Bar: precision ≥ 0.70, false-alarm ≤ 0.20 `[E]`. P3 stays the no-phoneme path. 5 pytest + ruff. |
| T-088 | Migration 010 (all P4 tables, `user_id` on each) + Learner service writes for lexicon items | FR-058, ADR-002, ADR-018 | agent (`composer-2.5`) | T-085, gate 2 | **done** 2026-12-11 — migration 010, Learner lexicon/FSRS helpers, export + delete-all; **12** pytest in `test_learner_lexicon.py` + single-writer ruff `[M]` |
| T-089 | Word resources: CEFR-J + Octanove level table fetched by `scripts/bootstrap`, `wordfreq` dependency, lemmatizer; no runtime network | FR-032, NFR-001, NFR-002 | agent (`composer-2.5`) | T-088 | **done** 2026-12-11 — `build_lemma_band.py` + bootstrap; **12** pytest + ruff `[M]`; live fetch **8690** lemma rows |
| T-090 | Analysis stage 8 full: new and above-level words, gap phrases → lexicon candidates (precision-first) | FR-032 | agent (`composer-2.5`) | T-088, T-089 | **done** 2026-12-11 — candidates + `propose_lexicon`; **35** pytest `[M]`; ruff clean |
| T-091 | FSRS schedule + vocabulary practice items in the practice engine + planner `due` for lexicon items | FR-058, FR-044 | agent (`composer-2.5`) | T-090; owner 2026-12-13 started despite T-081 still open | **done** 2026-12-13 — `736018d`; lexicon Today items + one-sentence practice; 20 pytest `[M]` |
| T-092 | Productive recall: lexicon targets in nudges; unprompted use detected → "used unprompted" status | FR-058, FR-024, ADR-025 | agent (`composer-2.5`) | T-091 | **done** 2026-12-13 — `f34e86a`; stretch nudges + qualifying use; 36 pytest `[M]` |
| T-093 | Better-way stage + Review section, inside the analysis time budget | FR-027, NFR-006 | agent (`composer-2.5`) | T-086 pass, T-090 | **dropped** 2026-12-11 — S8 fail (ADR-028). No stage, no Review section. |
| T-094 | Scenario catalog (5 curated, `reviewed_by_owner: false`), `scenario_id` on session start, brief line, Review scenario goals | FR-021, ADR-022, ADR-013 | agent (`composer-2.5`) | gate 2 approved; after T-088 in the P4 order | **done** 2026-12-12 — five files, brief line, stage-11 goals; **29** pytest `[M]`; ruff clean; all `reviewed_by_owner: false` |
| T-095 | Timed talk mode: turn policy that does not end on a 2 s pause, point-reason-example markers, retell with delta | FR-060, FR-029, FR-031 | agent (`composer-2.5`) | gate 2 approved; after T-088 in the P4 order | **done** 2026-12-12 — one buffer, markers, retell delta; **69** pytest `[M]`; ruff clean; prompts stay `reviewed_by_owner: false` |
| T-096 | Weekly summary: deterministic facts; optional LLM prose checked in code with template fallback | FR-071, NFR-012 | agent (`composer-2.5`) | T-091 | **done** 2026-12-13 — `f276c36`; `GET /summary/week`; template prose (LLM hook injectable); 9 pytest `[M]` |
| T-097 | Web: Words, Scenarios, Timed talk, Review lexicon/goals/markers, Weekly | FR-021, 058, 060, 071 | agent (`composer-2.5`) | T-092, T-094…T-096 | **done** 2026-12-13 — `9abdee5`, scenario handoff `96b60a6`; frontend **101** Vitest `[M]`. No better-way section. |
| T-098 | Flutter: same screens | NFR-014 | agent (`composer-2.5`) | T-097 | **done** 2026-12-13 — `8feb6e0`; `flutter test` **31** passed `[M]`. No device run. |
| T-099 | P4 exit verify (ROADMAP P4 exit criteria) | P4 exit | agent+owner | T-098 | **open** — code for T-091…T-098 is in. Exit criteria (owner audits, three weeks of use, scenario ratings) are not run. |
| T-124 | Guided talk: session mode + live grammar corrector + WS `correction` | FR-087, ADR-035 | agent (`composer-2.5`) | D-26 | **done** 2026-12-19 — `live_gec`, mode, WS `correction`, migration 012; **11** guided_talk pytest `[M]` |
| T-125 | Guided talk launch on Flutter Talk + web Talk | FR-087, NFR-014 | agent (`composer-2.5`) | T-124 | **done** 2026-12-19 — Coach me on Flutter + `/talk/?mode=guided_talk`; flutter talk tests **11** `[M]`; frontend TalkScreen Vitest |
| T-126 | Finish analysis updates mastery + lexicon; You/Words refresh | FR-042, FR-058, FR-070, NFR-014 | agent (`composer-2.5`) | T-069, T-090, T-098 | **done** 2026-12-19 — stage 10 `recompute` + `mastery_changes`; stage 8 level + B1 selection fallback; planner `mark_stale`; Flutter/web Keep-Skip + You reload. **37** pytest + ruff `[M]`; Flutter **10** widget `[M]`; frontend **12** Vitest `[M]`; `docs_check` pass `[M]`. |
| T-127 | Premium Coach me: articulated correction + beat + praise; idempotent keep/skip; review candidate re-filter; Flutter New-talk reset | FR-087, NFR-014, ADR-036 | agent (`composer-2.5`) | T-124, T-125, T-126 | **done** 2026-12-19 — correction `note` + lead-in + slow corrected (0.9) + 0.7 s beat; praise every 3rd clean turn; idempotent keep/skip (no 409); `GET …/review` re-filters `lexicon_candidates` to still-`proposed`; Flutter/web show note; Flutter **New talk** reset. **964** pytest + ruff `[M]`; frontend **126** Vitest + typecheck + build `[M]`; `flutter test` **90** `[M]`; `docs_check` clean `[M]`. |
| T-128 | Guided talk: prewarm before corrector, configurable timeout, multi-sentence scan, curated explanations | FR-087, ADR-037 | agent (`composer-2.5`) | T-127 | **done** 2026-12-19 — prewarm ordering; `corrector_timeout_s`/`max_scan_sentences`; classifier → `guided_explanations.yaml`; WS `explanation`; clients. **18** guided_talk pytest `[M]`; full suite **968** passed, **2** failed (unrelated flaky worker races) `[M]`; ruff clean; frontend **126** Vitest + typecheck + build `[M]`; `flutter test` **90** `[M]`; `docs_check` clean `[M]`. |
| T-102 | Email + password log in and sign up; Google button is a no-op; store the account in Postgres | FR-083, D-19, ADR-029 | agent (`composer-2.5`) | D-19 | **done** 2026-12-13 — migration 011, PBKDF2 passwords, register/login on both profiles; web + Flutter account screens; **5** password pytest + **21** `test_auth.py` `[M]`; frontend **102** Vitest; `flutter test` **33** passed `[M]`; ruff clean |
| T-103 | Multi-user Today/plan/practice: unscoped shared `LearnerService` | FR-083, ADR-018, D-14 | agent (`composer-2.5`) | T-102 | **done** 2026-12-13 — `app.state.learner` no longer pinned to auto user; planner/practice/analyze honor `request_user_id`; **2** new planner pytest + full **890** passed, **2** failed (partial-migration `password_hash`), **1** skipped `[M]`; ruff + docs_check clean |
| T-104 | Studio design language + functional states on existing screens (web + Flutter) | NFR-014, ADR-014, ADR-009 | agent (`composer-2.5`) | T-052, T-079, T-080, T-100, T-101 | **done** 2026-12-15 — `6cfb447`; presentation/chrome only. Frontend **102** Vitest + typecheck + build `[M]`; `flutter test` **33** passed `[M]`. No browser or device pass. Flutter History screen added for NFR-014. Review focus items have no confidence field, so no invented chips. |
| T-105 | local-offline WS ticket for signed-in Talk (fix 404 then 409) | FR-083, NFR-014, ADR-029 | agent (`composer-2.5`) | T-102, T-047 | **done** 2026-12-16 — local-offline bearer `ws-ticket` 200 (401 without bearer); WS ticket then launch-token fallback; Flutter/web end session if ticket fails after create; **25** auth/smoke pytest, ruff, frontend **104** Vitest, `flutter test` **34** `[M]` |

### Brief — T-103 Multi-user shared learner scope
```
T-103 Multi-user shared learner scope
What:        Fix GET /api/v1/plan/today (and latent practice/analysis paths) returning 404 "user not found" for signed-in users other than the auto local user, by making the app-wide shared LearnerService unscoped.
Requirements: FR-083          Decisions/ADRs: D-14, ADR-018
Docs to read: backend/main.py lifespan; backend/learner/service.py `_ensure_user_scope`; backend/planner/planner.py; backend/auth/context.py (`learner_for_request`); DECISIONS 2026-12-13 owner direction (section C log)
Workflow:    coach-implement → coach-verify → coach-docs-handoff
Files/components touched: backend/main.py; backend/tests/unit/test_planner.py; TASKS.md; DECISIONS.md (log); PROJECT_STATUS.md; HANDOFF.md
Out of scope: removing `local-offline`; changing `request_user_id` / `learner_for_request`; redesigning planner or practice; flipping `reviewed_by_owner`
Must do:
  Lifespan builds `LearnerService(session_factory, clock)` without `user_id`; keep `app.state.user_id` for launch token and local delete-all.
  Confirm profile-facts methods (`list_facts`, `add_fact`, `update_fact`, `delete_fact`) are only called on per-request learners from `learner_for_request`, never on `app.state.learner`.
  Add regression: second registered user gets 200 on GET /api/v1/plan/today; unit assert shared learner is unscoped and `get_today_plan(other_user_id)` succeeds.
Verify:      uv run ruff check . ; uv run pytest -q backend/tests/unit/test_planner.py backend/tests/unit/test_user_scope.py backend/tests/unit/test_data_ownership.py ; full pytest if reasonable; python3 scripts/docs_check.py
Depends on:  T-102        Risks: facts routes accidentally calling unscoped learner (mitigate: grep before merge)
Result:      done 2026-12-13. Unscoped shared learner; facts remain per-request only. Planner tests cover second user.
```

### Brief — T-102 Email and password accounts
```
T-102 Email and password accounts
What:        The first screen is log in with email and password, plus a Sign up with Google button that does nothing. Sign up is email and password only. The account is stored in Postgres and the existing access and refresh tokens are issued.
Requirements: FR-083          Decisions/ADRs: D-19, ADR-029, D-17 (Google ID-token route unchanged)
Docs to read: DECISIONS D-19 and ADR-029; docs/11 §6 sign-in paragraph; backend/auth/routes.py; backend/auth/users.py; backend/auth/tokens.py; backend/api/security.py; backend/auth/context.py; backend/storage/models.py; contracts/openapi.v1.json; frontend/src/components/SignInScreen.tsx; frontend/src/app/page.tsx; mobile/lib/screens/sign_in_screen.dart; mobile/lib/main.dart
Workflow:    coach-implement. Tests first for hashing and the register/login rules. Then coach-docs-handoff for the short status lines only if the code matches this brief.
Files/components touched: backend/storage/models.py; backend/storage/migrations/versions/011_password_hash.py; backend/auth/*; backend/api/security.py; backend/auth/context.py; backend/main.py only if the local secret file must be loaded before TokenService; contracts/openapi.v1.json; clients/ts/api_v1.ts; clients/dart/api_v1.dart; clients/dart/lib/api_v1.dart; frontend sign-in and its tests; mobile sign-in and a sign-up screen and their tests; docs/09 one migration line; docs/11 one sign-in sentence; TASKS status when done
Out of scope: real Google OAuth, password reset, email verification, lockout beyond the existing sign-in rate limit, changing Host checks, changing POST /api/auth/google, changing /api/me on local-offline (stays 404), new Python or npm dependencies
Must do:
  Migration 011 revises 010. Nullable user.password_hash. Model field matches.
  Hash and verify in backend/auth/passwords.py with hashlib.pbkdf2_hmac only. Format in ADR-029. compare_digest on the hash. 600000 iterations.
  Register and login on /api/auth and /api/v1/auth. Body email + password. Register 201 with TokenResponse and a profile row (ensure_local_user_profile). Login 200 with TokenResponse. Duplicate email 409. Bad email shape or password length outside 8–128 is 422. Unknown email and wrong password are both 401 "invalid credentials". Deleted user cannot log in. Do not log email, password, or tokens.
  auth_subject is "password:" + the normalized email. display_email is that email. Do not attach a password to an existing Google user; 409 if the email is already stored.
  Both profiles. Register, login, refresh, and logout do not require the launch token. Google and /api/me stay 404 on local-offline. Sign-in rate limit covers register and login on both profiles.
  local-offline: valid Bearer access token sets request.state.user_id and request_user_id returns it. Launch token alone still uses app.state.user_id. If auth_secret is empty, read or create {data_dir}/auth_secret (0600) and do not log the value. Hosted still requires ENGLISH_COACH_AUTH_SECRET.
  local-offline Origins http://127.0.0.1:8080 and http://localhost:8080 are allowed, and those responses include the existing CORS headers. API-port origins stay allowed. Host stays loopback. No wildcard.
  OpenAPI snapshot and generated path constants gain the two routes. Do not hand-edit generated clients if a generator exists; run it.
  Web (both builds, including local-offline): the first screen is the account form until register or login succeeds. Log in fields: email, password, submit. A button labelled "Sign up with Google" has no click effect. A way to open sign up. Sign up fields: email, password, submit. No Google button. A way back to log in. Success stores the refresh token as the hosted client already does and sends Authorization Bearer on later calls. No Google script. No accounts.google.com.
  Flutter: replace the ID-token field with the same two screens and the same dead Google button on log in only. After success, the existing home is shown. Tokens stay in memory.
Verify:      uv run pytest backend/tests/unit/test_auth.py -q and any new password tests; uv run ruff check . ; update OpenAPI client test if it snapshots paths. In frontend/: pnpm typecheck && pnpm test && pnpm build. cd mobile && flutter test. Tests must show: password is not stored in plaintext; duplicate email 409; wrong password 401; local-offline register does not 404; launch-token calls still work; Google route still 404 on local-offline; the Google button's handler does not call fetch or the API.
```

### Brief — T-084 P4 learning design
```
T-084 P4 learning design
What:        Doc 05 defines how vocabulary, scenarios, timed talks, retell, and better-way suggestions teach and what counts as evidence. Doc 04 moves FR-029 to P4 and FR-061 to P5.
Requirements: FR-021, FR-027, FR-029, FR-032, FR-058, FR-060, FR-071          Decisions/ADRs: D-02, D-09, ADR-002, ADR-006, ADR-007, ADR-025
Docs to read: doc 05 §2 (vocab, comm domains), §3, §9, §10, §11; doc 04 §2.3, §2.6, §2.7; doc 06 J-rows and §5 priorities; DECISIONS 2026-12-11 log entry
Workflow:    coach-learning-design then coach-requirements, Plan mode, docs only. Then coach-auditor and coach-docs-handoff.
Files/components touched: docs/05-learning-methodology.md, docs/04-requirements.md, docs/06-product-design.md ("do it again" row is tagged P2), DECISIONS.md (log line)
Out of scope: schemas, routes, stages, models (T-085); any code
Must decide (methodology, numbers marked [E]):
  - Lexicon capture: which words become candidates (above learner level by CEFR-J, or Zipf below a cut, or a gap phrase); caps per session; whether the owner confirms a candidate before it is scheduled.
  - Lexicon states and the existing doc 05 §9 rule ("used correctly unprompted on >= 2 distinct days after a >= 7-day gap"): how a use is detected. Only spontaneous (S0) conversation use counts. FSRS reviews, practice items, and the learner turn right after a nudge toward that word never count (same principle as AC-6: no mastery from exercises alone).
  - Scenarios: the 5 FR-021 scenarios as goal checklists (what the learner must do), level steps, coach persona limits, what Review reports.
  - Timed talk: prompt types, 60-120 s length, point-reason-example markers, what is a trend vs evidence; retell (4/3/2 or one retell) and the delta shown.
  - Better ways to say it: when one is shown (never on a sentence with a confirmed grammar error that Review already shows), max per session, and that it is a suggestion, never an observation.
  - Weekly summary contents (facts only, every number cited).
Verify:      python3 scripts/docs_check.py exit 0; coach-auditor finds no conflict with DECISIONS or doc 01.
Depends on:  gate 1 approved 2026-12-11        Risks: vocabulary "mastered" that a 2-week trial cannot reach (the 7-day gap rule needs >= 9 days)
```

### Brief — T-085 P4 architecture
```
T-085 P4 architecture
What:        Docs 07–10 and 12 describe every P4 component, table, stage, route, and test, so T-088…T-099 can be briefed without new decisions.
Requirements: FR-021, FR-027, FR-029, FR-032, FR-058, FR-060, FR-071, NFR-001, NFR-005, NFR-006, NFR-014, NFR-017          Decisions/ADRs: ADR-002, ADR-007, ADR-013, ADR-016, ADR-018, ADR-022, ADR-024, ADR-025
Docs to read: doc 05 P4 sections from T-084; doc 07 §10; doc 08 §2.2, §4, stage table; doc 09 P4 sketch + §3; doc 10 §3.1, §11; doc 12 §1.1; S8 report (T-086)
Workflow:    coach-architecture, Plan mode, docs only. Then coach-auditor and coach-docs-handoff. Owner gate 2 follows.
Files/components touched: docs/07…10, docs/12, DECISIONS.md (new ADRs)
Out of scope: code; pronunciation (P3)
Must decide (each as an ADR or doc section):
  - Word resources: CEFR-J + Octanove (fetched at bootstrap; the CEFR-J terms do not clearly allow verbatim redistribution [S]); wordfreq as a pip dependency (data CC BY-SA, frozen ~2021 [S]); not Oxford 3000/5000, EVP, or COCA (licences forbid it [S]). Attribution file.
  - Lemmatizer/POS: simplemma (MIT, ~50 MB [S]) vs spaCy en_core_web_sm (MIT, ~100-200 MB [E]); analysis worker only, never the live stack (NFR-005 6.5 GB).
  - FSRS: `fsrs` ~=6.3 (MIT [S]) behind our own interface (class names changed across majors [V]).
  - lexicon_item gets user_id (doc 09 sketch has none; ADR-018) and is written only by the Learner service (ADR-002).
  - Better-way stage placement: session 18 review took 579 s [M] against the 600 s bar (NFR-006). New LLM work must not delay the Review: run after Review is published or with a hard time budget, using the S8 per-sentence time.
  - Timed-talk turn policy: today a 2000 ms silence ends a turn (DECISIONS 2026-11-19); a monologue needs a timer or push-to-talk end.
  - Scenario content schema under content/ with reviewed_by_owner (ADR-007); scenario steer must fit the ADR-013 brief budget (<= ~300 tokens) and not collide with the ADR-022 TOPIC line.
  - Migration 010 contents and routes under /api/v1 for both clients (NFR-014); isolation tests for every new table (NFR-017).
Verify:      python3 scripts/docs_check.py exit 0; coach-auditor clean; every T-088…T-099 row can cite a doc section.
Depends on:  T-084, T-086        Risks: analysis time over 10 min; live RAM over budget if NLP models load in the API process
```

### Brief — T-086 Spike S8 better-way rewrites
```
T-086 Spike S8 better-way rewrites
What:        Measure whether qwen3:4b-instruct plus a deterministic guard gives "a more natural way to say it" that keeps meaning. The owner's blind rating decides whether FR-027 ships in P4.
Requirements: FR-027, NFR-007          Decisions/ADRs: ADR-004 (LLM proposes, code disposes), D-07, D-13
Docs to read: doc 03 §7 spike table format; docs/research/p0-spike-report.md S3 section (rating method); doc 08 §4
Workflow:    coach-implement (spike), Agent mode, implementer composer-2.5 (D-10). Then coach-verify. Owner rates.
Files/components touched: spikes/s8_naturalness.py (new), evals/s8_items.jsonl (new; agent-written items only), spikes/reports/S8-*.json, docs/research/p0-spike-report.md (S8 section) or a new docs/research/s8-report.md
Out of scope: backend code; Review UI; any paid API
Method:
  - 60 sentences: 40 agent-written B1 sentences that are grammatical but unnatural, typical of Urdu-L1 speakers (word choice and collocation, e.g. "I will do a call to you", "Please do the needful"; no grammar errors, which are the corrector's job) + 20 already-natural controls. Optional: JFLEG dev items fetched to spikes/out/ (CC BY-NC-SA; local eval only, never committed). No owner transcripts in the repo.
  - One temperature-0 call per sentence: return one rewrite or "none".
  - Guard in code: content-word lemmas kept; token edit distance cap [E]; rewrite has 0 corrector edits; no added facts (numbers, names).
  - Owner rates each shown rewrite blind: meaning kept (y/n), more natural (better/same/worse).
Pass bar [E]: >= 85% of shown rewrites rated meaning kept AND better; <= 10% of controls get a rewrite shown; the spike measures seconds per sentence (input to the T-085 time budget).
Verify:      uv run python spikes/s8_naturalness.py exits 0 and writes an aggregate-only report; owner rating file complete.
Depends on:  gate 1 approved 2026-12-11        Risks: a 4B model rewriting style it does not understand; owner rating fatigue (keep to 60 items)
Result:      FAIL 2026-12-11. Control show rate 0.20 [M] vs <= 0.10 [E]. The owner delegated the eight shown-row ratings; agent judgment 3/8 = 0.375 (not a blind owner rating). FR-027 not shipped (ADR-028).
```

### Brief — T-087 Spike S5b pronunciation re-test
```
T-087 Spike S5b pronunciation re-test
What:        Re-score the owner's existing 60 S5 takes (30 Urdu-L1 contrasts, careful + planted; ~/.local/share/english_coach/recordings/s5/) with ZIPA-Cr-small int8 (CC BY 4.0, ~71 MB, sherpa-onnx [S]) and POWSM-CTC int8 (CC BY 4.0 [S]). Report both; a pass on only one model is a pass only with owner sign-off (two tries at one bar on 60 takes). No new recordings.
Data:        the S5 takes are D-05 spike recordings, not app learner audio, so ADR-024 does not apply. The app never reads them and delete-all does not remove them; the owner deletes them by hand. Per-take phone strings stay in spikes/out/ and never go into chat or the repo (D-07).
Requirements: FR-033, NFR-007          Decisions/ADRs: D-13 (S5 fail), D-07
Docs to read: docs/research/p0-spike-report.md S5 section; doc 08 §6; spikes/ S5 scorer
Workflow:    coach-implement (spike), Agent mode, implementer composer-2.5 (D-10). Then coach-verify and coach-docs-handoff.
Files/components touched: spikes/ (new scorer backend beside the S5 one), spikes/reports/S5b-*.json (aggregate only), docs/research/p0-spike-report.md (S5b row)
Out of scope: backend code; any non-CC-BY model (L2-ARCTIC fine-tunes are non-commercial [S]); the ZIPA "ns" variants (CC BY-NC-SA)
Pass bar: flag precision >= 0.70 (S5 bar) and careful-speech false alarm <= 0.20 [E]; the spike also measures RSS and real-time factor on this CPU.
Result use: pass → P3 may plan phoneme practice on read-aloud items. Fail → P3 is re-scoped (ROADMAP): read-aloud word recognition, minimal-pair recognisability, shadowing with pitch/energy/timing compared to the Kokoro reference, no phoneme verdicts.
Verify:      the scorer exits 0 on all 60 takes; report has the same metric names as the S5 report.
Depends on:  gate 1 approved 2026-12-11        Risks: recordings outside the repo must stay there; one owner voice is a small sample (60 takes)
```

### Brief — T-088 Migration 010 + Learner lexicon writes
```
T-088 Migration 010 + Learner lexicon writes
What:        Apply migration 010 and the Learner service methods in doc 10 §12.1. The five P4 tables exist, are per-user, and are written only by the Learner Model. Export and delete-all include them. No HTTP route, no analysis stage, no practice item, no planner row.
Requirements: FR-058, NFR-017          Decisions/ADRs: ADR-002, ADR-018, ADR-027, ADR-028 (no better-way table)
Docs to read: doc 10 §12.1; doc 09 migration 010 sketch and the migration 010 paragraph; doc 05 §9.1 (states and qualifying use); ADR-027; doc 12 §1.2 rows "Lexicon state", "FSRS wrapper", "Isolation"; backend/storage/migrations/versions/009_p2_tables.py; backend/learner/service.py delete_all_personal; backend/tests/unit/test_learner_single_writer.py
Workflow:    coach-implement, Agent mode, implementer composer-2.5 (D-10). Tests first. Then coach-verify and coach-docs-handoff.
Files/components touched:
  backend/storage/migrations/versions/010_p4_tables.py (new; revises 009)
  backend/storage/models.py
  backend/learner/service.py
  backend/learner/vocab_schedule.py (new; the only module that imports fsrs)
  pyproject.toml and uv.lock (fsrs ~=6.3, MIT)
  backend/storage/export.py (add the five tables to data.json for this user only; do not backfill P2 tables)
  backend/tests/unit/test_learner_lexicon.py (new)
  backend/tests/unit/test_learner_single_writer.py
Out of scope:
  HTTP /api/v1/lexicon, scenarios, summary, OpenAPI, clients (later rows)
  analysis stage 8, simplemma, wordfreq, lemma_band.tsv (T-089, T-090)
  practice runs, planner due items, nudges (T-091, T-092; they wait for the T-081 trial)
  a better-way table (ADR-028)
  flipping reviewed_by_owner
Rules:
  Migration 010 matches the doc 09 sketch: lexicon_item, lexicon_event, scenario_result, timed_talk, weekly_summary, each with user_id NOT NULL and an index on user_id. session.scenario_id TEXT NULL. session.mode check gains timed_talk (keep every existing mode). recommendation.activity check gains lexicon. recommendation.lexicon_item_id and practice_run.lexicon_item_id are nullable integers. Down drops the new columns and the five tables. Observations are not touched.
  FSRS columns stay null while status is proposed or skipped.
  propose_lexicon(user_id, candidates) writes at most 8 proposed rows. Skip a lemma that is already skipped or has skip_count >= 3. Do not schedule. Do not write an observation.
  keep_lexicon and skip_lexicon are the only transitions out of proposed. Any other status returns a conflict (the service's existing conflict error). skip increments skip_count; the third skip sets skipped. keep sets learning and stores the VocabCard from vocab_schedule.new_card. FSRS columns are filled only then.
  record_lexicon_review calls vocab_schedule.review_card and stores the returned fields. It does not append a qualifying use and does not move the item to used_unprompted or established.
  record_qualifying_use applies doc 05 §9.1 and ignores proposed and skipped. First qualifying use on a kept item sets used_unprompted. A later qualifying use on a different day, with >= 7 days between the first and that use, sets established and established_at. Each accepted use appends lexicon_event kind qualifying_use. The method does not scan transcripts; the caller passes the already-checked use.
  due_lexicon(user_id, now) returns kept items (learning, used_unprompted, established) whose fsrs_due <= now. Proposed and skipped are absent.
  replace_scenario_results writes scenario_result only. upsert_timed_talk writes timed_talk only. upsert_weekly_summary writes weekly_summary only.
  vocab_schedule.py is the only importer of fsrs. Ratings are again, hard, and good. There is no Easy rating. Map [E]: incorrect → again, correct after a hint → hard, correct with no hint → good. practice/ and analysis/ do not import fsrs.
  delete_all_personal deletes the five tables for that user_id (events before items). A second user's rows stay.
  Export data.json adds lexicon_item, lexicon_event, scenario_result, timed_talk, and weekly_summary for that user_id only.
  Extend the single-writer scan: LexiconItem(, LexiconEvent(, ScenarioResult(, TimedTalk(, WeeklySummary( are allowed only under backend/learner/ and backend/storage/.
Verify:
  uv run pytest -q backend/tests/unit/test_learner_lexicon.py backend/tests/unit/test_learner_single_writer.py
  uv run ruff check on the touched Python files
  Migration upgrade and downgrade on the test database. Two users: user B does not see user A's rows from the service, from export, or after user A's delete_all_personal.
  propose writes at most 8; a fourth skip of the same lemma is not proposed again; keep on a non-proposed row conflicts; qualifying use on proposed or skipped does not change status; established is not a mastery_state row; record_lexicon_review does not write lexicon_event kind qualifying_use.
Depends on:  T-085, gate 2 approved 2026-12-11
Risks: a CHECK change on session.mode that drops an existing mode; fsrs class names differing from VocabCard / VocabRating (ADR-027 says they changed across majors — wrap them, do not import fsrs elsewhere); delete order that leaves lexicon_event rows
```

### Brief — T-089 Word resources
```
T-089 Word resources
What:        Bootstrap (not the running app) fetches the CEFR-J vocabulary list and the Octanove C1/C2 table, writes lemma_band.tsv plus SHA256SUMS under the data dir, and does not commit those files. wordfreq and simplemma are installed library dependencies. No backend module imports them yet.
Requirements: FR-032, NFR-001, NFR-002          Decisions/ADRs: ADR-026
Docs to read: ADR-026; doc 08 §4.3 (lemma_band.tsv only); doc 10 §12.7 T-089 row; doc 12 §1.2 rows "Live stack" and "Offline"; scripts/bootstrap; scripts/fetch_speech_models (idempotent download style only)
Workflow:    coach-implement, Agent mode, implementer composer-2.5 (D-10). Tests first. Then coach-verify and coach-docs-handoff.
Files/components touched:
  scripts/build_lemma_band.py (new; stdlib only)
  scripts/bootstrap (call the script after uv sync, before the Ollama check)
  pyproject.toml and uv.lock (uv add wordfreq and simplemma into main dependencies)
  content/ATTRIBUTION.md (new)
  backend/tests/unit/test_lemma_band.py (new)
Out of scope:
  analysis stage 8, resources_missing, Zipf cut, gap cues, propose_lexicon (T-090)
  content/lexicon/function_words.txt and the capitalisation name rule (T-090; ADR-026)
  any import of simplemma or wordfreq under backend/ (T-090 imports them in the analysis worker only)
  the CEFR-J grammar profile
  Oxford 3000/5000, EVP, COCA, NGSL, spaCy
  HTTP routes, models.yaml, flipping reviewed_by_owner
Rules:
  Sources, raw, branch master of https://github.com/openlanguageprofiles/olp-en-cefrj (researched 2026-12-11 [S]):
    cefrj-vocabulary-profile-1.5.csv
    octanove-vocabulary-profile-c1c2-1.0.csv
  Save both CSVs under {data_dir}/resources/cefrj/. data_dir is ENGLISH_COACH_DATA_DIR or ~/.local/share/english_coach. Refuse a destination inside the git repo.
  Build lemma_band.tsv from those two files only. Columns read: headword, CEFR. Ignore pos and every other column.
  Normalise each headword: strip, lowercase, split on "/". Drop an empty token and any token that contains whitespace (a phrase is not a lemma). Keep hyphens and apostrophes.
  Allowed bands, lowest to highest: A1, A2, B1, B2, C1, C2. Any other CEFR value is skipped.
  One row per lemma. When the same lemma has several bands, keep the lowest. A lemma with an at-or-below sense is then not above-level; Zipf applies only when the map has no row (doc 08 §4.3, T-090). This is the two-column file ADR-026 already requires, not a new threshold.
  File shape: UTF-8, LF, header line "lemma\tband", then one lemma and one band per line, lemmas sorted. No POS column.
  SHA256SUMS in the same directory lists the two CSVs and lemma_band.tsv (hash, two spaces, filename). If those three files exist and match SHA256SUMS, do not download again.
  The builder is a pure function of two CSV paths plus an output directory. Tests call that function with fixture CSVs in a temp dir. pytest does not open a socket.
  The download function runs only from the CLI (scripts/bootstrap and `python scripts/build_lemma_band.py`). No module under backend/ contains these URLs or writes resources/cefrj/.
  wordfreq and simplemma are main dependencies (ADR-026: library deps, not models.yaml roles). Do not import them anywhere under backend/. A test may import them to show the pins work: wordfreq.zipf_frequency(..., "en") returns a float; simplemma lemmatises one English token (use the installed package's documented function; do not add a backend wrapper).
  content/ATTRIBUTION.md names: wordfreq (Apache-2.0 code, CC BY-SA 4.0 data, frozen ~2021), simplemma (MIT), CEFR-J Vocabulary Profile 1.5 (Tono Laboratory, TUFS; cite https://www.cefr-j.org/), Octanove Vocabulary Profile C1/C2 1.0 (CC BY-SA 4.0, Octanove Labs). No word rows in that file.
  Static test (doc 12): voice/, conversation/, api/, and practice/ do not import simplemma or wordfreq. Also assert no file under backend/ imports them (this task does not wire stage 8).
Verify:
  uv run pytest -q backend/tests/unit/test_lemma_band.py
  uv run ruff check on the touched Python files
  bash -n scripts/bootstrap
  Fixture cases: slash-split, whitespace phrase dropped, lowest band kept, unknown band skipped, second build is a no-op on bytes, destination inside the repo is refused.
  If the network is up, run the CLI once into the default data dir and confirm git status does not list resources/cefrj/. If it is down, say so; unit tests still pass.
  Do not run a full ./scripts/bootstrap (that pulls models).
Depends on:  T-088 done, gate 2 approved 2026-12-11
Risks: CEFR-J terms do not clearly allow verbatim redistribution, so the CSVs and the tsv stay in the data dir; a highest-band merge would flag polysemous A1 words as advanced (the brief keeps the lowest); wordfreq's data is large but it is a library, not a vendored CSV
```

### Brief — T-090 Analysis stage 8 lexicon candidates
```
T-090 Analysis stage 8 lexicon candidates
What:        Stage 8 keeps the P1 vocabulary metrics and also returns at most 8 lexicon candidates (gaps first, then above-level words). Stage 10 passes that list to LearnerService.propose_lexicon. No new LLM call, no Review change, no practice item.
Requirements: FR-032, NFR-001, NFR-005          Decisions/ADRs: ADR-002, ADR-026, ADR-027
Docs to read: doc 08 §4.3 (candidates paragraph only); doc 05 §9.1 (the candidate table, not the qualifying-use paragraph); doc 09 lexicon_item columns; doc 10 §12.1 propose_lexicon; doc 12 §1.2 "Lexicon capture" and "Live stack"; ADR-026
Workflow:    coach-implement, Agent mode, implementer composer-2.5 (D-10). Tests first. Then coach-verify. The reviewing session runs coach-docs-handoff. Implementer does not edit TASKS, PROJECT_STATUS, HANDOFF, DECISIONS, or docs/.
Files/components touched:
  content/lexicon/function_words.txt (new)
  backend/analysis/vocab.py
  backend/analysis/persist.py
  backend/jobs/analyze.py (the stage "8", stage "10", and stage "11" vocab fallback call sites only)
  backend/tests/unit/test_vocab_lexicon.py (new)
  backend/tests/unit/test_lemma_band.py (narrow the import ban)
  backend/tests/unit/test_persist_observations.py only if the new optional argument forces a fixture update
Out of scope:
  qualifying use, record_qualifying_use, nudges, FSRS (T-092, T-091)
  timed-talk markers and content/timed_talk/markers.yaml (T-095)
  review.v1 lexicon_candidates, HTTP /lexicon, OpenAPI, clients, web, Flutter (T-097, T-098)
  changing propose_lexicon's write rules or its cap of 8 existing proposed rows
  changing P1 new_words, overused, gaps, distinct_words, first_session, or STOPWORDS
  downloading CEFR-J, writing resources/cefrj/, or importing simplemma/wordfreq outside backend/analysis/vocab.py
  a better-way stage (ADR-028)
  flipping reviewed_by_owner
  reading turn.text_live (ADR-025)
Rules:
  P1 checkpoint fields stay, including version "voc.v1". Add "candidates" and "resources_missing".
  candidates is a list of {lemma, source, turn_id, cefr_band, zipf}. source is "gap" or "above_level". cefr_band and zipf are null when that signal was not the reason. At most 8. First occurrence of a lemma wins. Gaps fill the list before above-level items. Turn order, then token order.
  Gap source is only the six phrases already in _GAP_PHRASES, matched case-insensitively on the learner turn's text_display (the same match as the P1 gaps metric). The lemma is that phrase. ASR-B is not required. Doc 05 also names an L1 insertion and a circumlocution cue, and neither doc 05 nor doc 08 lists those strings. Do not invent Urdu tokens or extra English phrases. Those two cue kinds wait for a later checked-in list.
  Above-level uses learner text_display (ASR-A) and text_verbatim (ASR-B). Never text_live. Tokenize with backend.analysis.gec_diff.token_spans (keeps case and char offsets). Lemmatize with simplemma.lemmatize(token.lower(), lang="en"), imported inside the candidate function, not at module import. A content token is above-level only when all of these hold:
    - the lowercase surface token and the lemma are both absent from content/lexicon/function_words.txt
    - it is not a name: the first character is uppercase and the token is not sentence-initial (not the first token, and the previous token does not end with ".", "!", or "?")
    - the same lemma occurs in the verbatim token lemmas
    - the token's char span does not overlap a stage-6 finding with tier "confirmed" and the same turn_id (finding "start"/"end" are text_display offsets)
    - the lemma is not in the immediately previous turn when that turn's speaker is "coach" (that turn's text_display only, lemmatized the same way). A previous learner turn does not block.
  Empty or missing text_verbatim means that turn has no above-level candidates. Typed turns follow the same rule.
  Band file is {data_dir}/resources/cefrj/lemma_band.tsv (header "lemma\\tband"). data_dir is AnalyzeDeps.data_dir. Missing, unreadable, or no data rows → resources_missing true and zero above-level candidates. Gaps are still returned. Do not download and do not write that directory.
  When the file loads, a lemma with a row is above-level only when its band is strictly above profile.self_level. Bands low to high: A1, A2, B1, B2, C1, C2. Map self_level with backend.learner.mastery._normalize_level (do not copy the alias table). "intermediate" is B1, so B2 or higher qualifies. A row at or below the level is not a candidate, and Zipf is not consulted. No row → wordfreq.zipf_frequency(lemma, "en") < 4.0. 4.0 does not qualify. Set cefr_band only for a map hit; set zipf only for a Zipf hit.
  self_level null or unmapped → resources may still load, but there are no above-level candidates.
  function_words.txt: one lowercase token per line, "#" comments and blank lines ignored. Seed it with the current STOPWORDS tokens, one per line, sorted. P1 STOPWORDS stays in vocab.py for the metrics.
  Stage 8 reads stage-6 findings, the session's turns (learner and coach, ordered by idx), and profile.self_level for that session's user_id. Pass stage6 into run_vocab_stage. The stage 11 fallback that rebuilds an empty stage-8 checkpoint must pass the same arguments.
  Stage 10 calls learner.propose_lexicon(user_id, candidates, session_id=session_id) with LexiconCandidate rows mapped from the stage-8 list, in that order. Read user_id from the session row (the existing _load_session_meta). Call it on the idempotent early return as well as on the normal path. Skip the call when the list is empty or user_id is missing. Do not write an observation for a candidate. Add "lexicon_proposed" (the count returned) to the stage-10 checkpoint. A second run proposes nothing new for the same lemmas.
  Select logic is a pure function that takes the turn texts, confirmed spans, function-word set, optional lemma→band map (None means resources_missing), normalized self level, and injected lemmatize and zipf callables. Unit tests use fakes. They do not open a socket and do not require the real tsv.
  Update test_backend_no_wordfreq_or_simplemma_imports so those two names may appear only in backend/analysis/vocab.py and in backend/tests/unit/test_lemma_band.py. The test that bans them from voice/, conversation/, api/, and practice/ stays as it is.
Verify:
  uv run pytest -q backend/tests/unit/test_vocab.py backend/tests/unit/test_vocab_lexicon.py backend/tests/unit/test_lemma_band.py backend/tests/unit/test_persist_observations.py
  uv run ruff check on the touched Python files
  Cases: at most 8 and gaps precede above-level; a gap with no verbatim text is still a candidate; above-level dropped when verbatim lacks the lemma, when the token is in the function list, when it is a mid-sentence capitalised name, when a confirmed finding overlaps it, when the previous coach turn contains the lemma; a sentence-initial capital is not dropped by the name rule; missing tsv → resources_missing and gaps only; Zipf 3.9 with no map row qualifies and 4.0 does not; a map row at or below self_level does not fall through to Zipf; a B2 row with self_level "intermediate" qualifies; null self_level → no above-level; propose_lexicon is invoked once with that list and a second persist does not insert another row; no file under voice/, conversation/, api/, or practice/ contains simplemma or wordfreq.
Depends on:  T-088 done, T-089 done, gate 2 approved 2026-12-11
Risks: the global proposed-row cap inside propose_lexicon can store fewer than the 8 stage-8 returned (do not change that cap); simplemma on a hyphenated token may not match the tsv lemma; a name at the start of a sentence can still be proposed if it passes the other checks
Result:    done 2026-12-11. Stage 8 adds candidates and resources_missing; stage 10 calls propose_lexicon. Gap lemmas are the six P1 phrases. Trailing punctuation is stripped before the lemma lookup. 35 pytest passed [M]; ruff clean. L1-insertion and extra circumlocution strings are still not listed, so they are not captured.
```

### Brief — T-094 Scenario catalog
```
T-094 Scenario catalog
What:        Five curated scenarios can start a conversation. The brief gets one SCENARIO line and no TOPIC line. After Review is saved, one temperature-0 call may mark goals met, and only a quote that is really in a learner turn counts. No web screen and no new table.
Requirements: FR-021, NFR-006, NFR-014          Decisions/ADRs: ADR-007, ADR-013, ADR-022, ADR-025, ADR-028
Docs to read: doc 10 §12.3; doc 08 §2.3 (scenario bullets only) and §4.3 "Scenario goals"; doc 05 §9.2; doc 12 §1.2 rows "Scenario brief" and "Scenario goals"; ADR-028 scenarios paragraph; backend/conversation/topics.py and brief.py (TOPIC line pattern)
Workflow:    coach-implement, Agent mode, implementer composer-2.5 (D-10). Tests first. Then coach-verify. The reviewing session runs coach-docs-handoff. Implementer does not edit TASKS, PROJECT_STATUS, HANDOFF, DECISIONS, or docs/.
Files/components touched:
  content/scenarios/scn.interview.yaml, scn.meeting.yaml, scn.small_talk.yaml, scn.phone.yaml, scn.presentation_qa.yaml (new; copy the YAML below)
  content/prompts/scenario_goals.yaml (new)
  backend/conversation/scenarios.py (new loader)
  backend/conversation/brief.py, engine.py, persist.py
  backend/api/schemas.py, rest.py
  backend/core/errors.py (InvalidScenarioId, 422, code INVALID_SCENARIO)
  backend/analysis/scenario_goals.py (new; pure quote check; no LLM import)
  backend/analysis/review.py
  backend/learner/service.py (list_scenario_results read only; do not change replace_scenario_results)
  backend/jobs/analyze.py (pass the job started_at and the learner service into stage 11)
  contracts/openapi.v1.json, clients/ts/api_v1.ts, clients/dart/api_v1.dart, clients/dart/lib/api_v1.dart
  backend/tests/unit/test_scenarios.py (new), test_conversation_brief.py, and the review/openapi tests the new arguments force
Out of scope:
  GET /scenarios, web, Flutter (T-097, T-098)
  timed talk, retell, markers, lexicon candidates on the review, weekly summary (T-095, T-090, T-096)
  a new column or migration (level is not a column; session.scenario_id already exists)
  writing the id into session.scenario (ADR-022)
  flipping reviewed_by_owner
  observations, mastery, nudges, plan_stub's return shape
  a second model call inside one stage-11 run, or any call at or after 570 s
  playing an unreviewed scenario is allowed (doc 05 §9.2); do not block on reviewed_by_owner
Rules:
  Catalog. One YAML file per id, file name content/scenarios/<id>.yaml. Fields: id, title, reviewed_by_owner, goals[{id, text}], steer (one sentence), level_steers.easier, level_steers.default, level_steers.harder. steer must equal level_steers.default. Each of the four strings is one sentence. reviewed_by_owner is false. The loader requires exactly these five ids and no other file: scn.interview, scn.meeting, scn.small_talk, scn.phone, scn.presentation_qa. Duplicate goal id inside a file, a missing file, an extra file, a steer that differs from level_steers.default, or a non-bool reviewed_by_owner raises ConfigError. Copy this YAML. Do not reword the goal texts (they are the doc 05 §9.2 checklist). The brief line uses level_steers[level], not a second sentence.
  Token cap. The line is SCENARIO: {title}. {steer} with the steer for the chosen level. est_tokens is len(line)//4, same estimator as the brief. The loader raises ConfigError when any of the three lines is over 40. The trim drops facts, interests, and goals first and never drops this line (same as TOPIC). TOPIC is omitted whenever scenario_id is set.
  Copy these files exactly.
  content/scenarios/scn.interview.yaml
    id: scn.interview
    title: Job interview
    reviewed_by_owner: false
    steer: You are the interviewer, so ask one question at a time and wait for their example.
    goals:
      - {id: example, text: A specific example}
      - {id: result, text: A result}
      - {id: question_back, text: One question back}
      - {id: answer_asked, text: Answers the question that was asked}
    level_steers:
      easier: You are a friendly interviewer, so ask one short question and give them time to think.
      default: You are the interviewer, so ask one question at a time and wait for their example.
      harder: You are a strict interviewer, so ask one question that demands a concrete result.
  content/scenarios/scn.meeting.yaml
    id: scn.meeting
    title: Work update
    reviewed_by_owner: false
    steer: You are their manager in a short update, so ask one question and let them lead.
    goals:
      - {id: point, text: Point in the first sentence}
      - {id: reason, text: One reason}
      - {id: disagree, text: Disagrees without a personal attack}
      - {id: next_step, text: Names a next step}
    level_steers:
      easier: You are a patient manager, so ask one simple question about what they finished.
      default: You are their manager in a short update, so ask one question and let them lead.
      harder: You are a busy manager, so ask one question that pushes for a next step.
  content/scenarios/scn.small_talk.yaml
    id: scn.small_talk
    title: Social chat
    reviewed_by_owner: false
    steer: You are someone they just met, so ask one question and then follow their topic.
    goals:
      - {id: open, text: Opens with more than how are you}
      - {id: follow, text: Follows the other person's topic}
      - {id: detail, text: Adds one detail of their own}
      - {id: close, text: Closes}
    level_steers:
      easier: You are a friendly stranger, so ask one easy question and react to their answer.
      default: You are someone they just met, so ask one question and then follow their topic.
      harder: You are at a work social, so ask one question and add a detail for them to answer.
  content/scenarios/scn.phone.yaml
    id: scn.phone
    title: Phone call
    reviewed_by_owner: false
    steer: You answer the phone, so ask one question and let them say who they are and why they called.
    goals:
      - {id: who, text: Says who they are}
      - {id: why, text: Says why they called}
      - {id: callback, text: Leaves a callback detail}
      - {id: confirm, text: Confirms the message}
    level_steers:
      easier: You answer the phone slowly, so ask one short question and wait.
      default: You answer the phone, so ask one question and let them say who they are and why they called.
      harder: You are about to leave, so ask one question and let them leave a callback message.
  content/scenarios/scn.presentation_qa.yaml
    id: scn.presentation_qa
    title: Audience question
    reviewed_by_owner: false
    steer: You are an audience member, so ask one question about their talk and then wait.
    goals:
      - {id: restate, text: Restates the question in one clause}
      - {id: point, text: A point}
      - {id: support, text: A reason or an example}
      - {id: unsure, text: If unsure, says what they would check instead of inventing}
    level_steers:
      easier: You ask one simple question about their talk and give them time to answer.
      default: You are an audience member, so ask one question about their talk and then wait.
      harder: You ask one tough question about their talk and then wait without teaching or correcting.
  Session start. POST /sessions and POST /api/v1/sessions share SessionCreateRequest. Optional scenario_id (max 32) and level. Store scenario_id on the column. Do not copy it into scenario. Unknown id, blank id, scenario_id together with topic_id, level outside easier|default|harder, level without scenario_id, or scenario_id when mode is not conversation → InvalidScenarioId (422). Omitted scenario_id leaves the column null and does not write plan_json. When scenario_id is set and level is omitted, store level default. Persist the choice in plan_json as {"scenario_level": "<level>"} because the brief is built later on the websocket and migration 010 has no level column. Do not add a column.
  Brief. SessionContext loads scenario_id. On first brief build, if plan_json has scenario_level and no steer, still call plan_stub and then copy scenario_level onto the saved plan. If steer is already present, keep the stored plan. Missing or unknown scenario_level means default. The SCENARIO line is inserted immediately after LEVEL:. Greeting template is unchanged. A stored brief_json is still reused byte for byte.
  Goals. Not in stage 8. Stage 11 builds the review as today. When scenario_id is null, the review JSON has no scenario_goals key. When it is set, upsert the review first with scenario_goals all unmet (met false, quote null, catalog order). Then maybe one call. Then replace_scenario_results and upsert the review again with the checked list.
  The call runs only when all of these hold: scenario_id is set, this session has no scenario_result rows yet, job started_at parses, and clock.now() minus that instant is under 570 seconds. Otherwise write the unmet list and do not call the model. If rows already exist, copy them onto the review in catalog order and do not call the model (a retry must not wipe a met goal and must not make a second call). started_at comes from the job row for ctx.job_id. Pass it into run_review_stage. A missing timestamp skips the call.
  One analysis_llm call, temperature 0, max_tokens 400, 20 second cap via asyncio.wait_for. No retry. Reuse the stage-11 analysis_llm handle when it is already acquired; do not acquire a second model. Prompt file content/prompts/scenario_goals.yaml version scenario_goals.v1 tells the model to copy a quote exactly from a learner turn or omit that goal, and to return {"goals":[{"id","quote"}]}. The user message lists each goal id and text plus learner turns of text_display only, in idx order. Never send text_live or coach text. Use structured output when the provider capability says so; otherwise parse JSON. Any timeout, unavailable model, or invalid JSON leaves every goal unmet.
  Quote check is a pure function. A proposal counts only when quote.strip() is a case-sensitive substring of some learner turn whose text_display splits to at least 4 words. The quote itself may be shorter. Empty quote fails. A goal id not in the catalog is ignored. A catalog goal missing from the proposal is unmet. met in the model output is ignored; the substring decides. Store quote only when the check passes. Table met is 1 or 0. Review met is boolean. Call replace_scenario_results with one row per catalog goal. Do not construct ScenarioResult outside learner/ and storage/. Do not write an observation.
  list_scenario_results(user_id, session_id) returns that user's rows for that session. Another user's session raises the same NotFound replace_scenario_results already raises. It does not write.
  OpenAPI. Regenerate contracts/openapi.v1.json as json.dumps(app.openapi(), indent=2, sort_keys=True) plus a trailing newline. Then python scripts/gen_api_clients.py. Do not hand-edit the clients. Session create gains scenario_id and level. Session summary gains scenario_id. Do not add GET /scenarios.
Verify:
  uv run pytest -q backend/tests/unit/test_scenarios.py backend/tests/unit/test_conversation_brief.py backend/tests/unit/test_api_v1.py::test_openapi_snapshot_matches_app backend/tests/unit/test_api_v1.py::test_generated_clients_match_openapi
  uv run ruff check on the touched Python files
  Cases: each shipped SCENARIO line is at most 40 tokens; a fixture line of 41 tokens raises ConfigError; unknown id, blank id, both ids, bad level, level without scenario_id, and mode practice are 422; a conversation with scenario_id stores the column, leaves scenario null, and returns scenario_id on GET; omitted scenario_id still starts a free conversation; the brief line sits directly after LEVEL, TOPIC is absent, and a tiny token cap still keeps the line; level harder selects the harder steer; an unreviewed file still starts; a quote that is not a substring is unmet; a quote inside a 3-word turn is unmet; a quote inside a 4-word turn is met; elapsed at 570 s makes zero LLM calls and all goals unmet; a second stage-11 run does not call the model and does not clear a met row; text_live does not appear in scenario_goals.py or the prompt builder; no observation row is written for a goal.
Depends on:  T-088 done, gate 2 approved 2026-12-11
Risks: plan_json that holds only scenario_level must not skip plan_stub (the brief says how); a stage-11 retry after 570 s must not wipe a met goal; the goal call sits after the review upsert so a timeout still leaves a review
Result:    done 2026-12-12. Five catalogs, SCENARIO brief line, stage-11 goals. Level is plan_json.scenario_level. 29 pytest passed [M] (scenario, brief, OpenAPI, review, text-live ban, single-writer). Ruff clean. All five files stay reviewed_by_owner false. GET /scenarios is still T-097.
```

### Brief — T-095 Timed talk, markers, one retell
```
T-095 Timed talk, markers, one retell
What:        A timed_talk session records one learner turn until the learner sends end_turn or the server clock hits 60, 90, or 120 seconds. Silence does not end it. Review shows point, reason, and example as present or absent with a quote. A retell of the same prompt stores a numeric delta. No new LLM call and no web screen.
Requirements: FR-060, FR-029, FR-031, NFR-006, NFR-014          Decisions/ADRs: ADR-002, ADR-025, ADR-027, ADR-028
Docs to read: doc 10 §12.4; doc 08 §2.3 timed-talk bullets and §4.3 Markers; doc 05 §9.3; doc 09 timed_talk columns; doc 12 §1.2 rows "Timed talk" and "Markers"; ADR-028 timed-talk sentences; backend/voice/loop.py; backend/api/ws.py; backend/analysis/vocab.py run_vocab_stage; backend/analysis/persist.py run_persist_stage; backend/learner/service.py upsert_timed_talk
Workflow:    coach-implement, Agent mode, implementer composer-2.5 (D-10). Tests first for the marker function and the timed-talk buffer. Then coach-verify. The reviewing session runs coach-docs-handoff. Implementer does not edit TASKS, PROJECT_STATUS, HANDOFF, DECISIONS, or docs/. Do not commit.
Files/components touched:
  content/timed_talk/prompts.yaml (new; copy the YAML below)
  content/timed_talk/markers.yaml (new; copy the YAML below)
  content/timed_talk/markers_gold.jsonl (new; copy the rows below)
  backend/analysis/markers.py (new; pure match and YAML load)
  backend/analysis/vocab.py (call the matcher only when mode is timed_talk)
  backend/analysis/persist.py (upsert the timed_talk metrics)
  backend/analysis/review.py (copy markers and retell_delta onto review.v1)
  backend/jobs/analyze.py (pass stage 7 into stage 10; pass stage 7 on the stage-11 fallback only if that fallback already rebuilds stage 8)
  backend/voice/timed_talk.py (new; one buffer, no hangover end)
  backend/voice/loop.py
  backend/voice/events.py (TalkEndEvent)
  backend/conversation/engine.py (speak_close only; no LLM)
  backend/main.py (factory branch)
  backend/api/ws.py and backend/api/ws_schemas.py
  backend/api/schemas.py and backend/api/rest.py
  backend/core/errors.py (InvalidTimedTalk, 422, code INVALID_TIMED_TALK)
  backend/learner/service.py and backend/learner/schemas.py (read helpers only; do not change upsert write rules)
  contracts/openapi.v1.json, contracts/ws.v1.json, clients/ts/api_v1.ts, clients/dart/api_v1.dart, clients/dart/lib/api_v1.dart
  backend/tests/unit/test_timed_talk.py (new) and the vocab, persist, review, ws, and openapi tests the new arguments force
Out of scope:
  web and Flutter screens (T-097, T-098)
  GET /scenarios, lexicon HTTP, weekly summary (T-096, T-097)
  a new column or migration (prompt_id and target_s already live on timed_talk)
  flipping reviewed_by_owner
  observations, mastery, nudges, scenario goals, lexicon candidate rules
  a name detector, an LLM marker call, or a better-way stage
  changing the conversation hangover (still 2000 ms for every mode other than timed_talk)
  changing max_utterance_ms in config/app.yaml (timed_talk must not use that 30000 ms cut)
Rules:
  Catalog. One file content/timed_talk/prompts.yaml, a list of exactly these three items. Copy the text. Do not reword it. Loader raises ConfigError on a missing id, an extra id, a duplicate id, a kind outside opinion|process|event, a non-bool reviewed_by_owner, or an empty text. reviewed_by_owner false still starts a session.
  prompts.yaml
    - id: tt.opinion
      kind: opinion
      text: Should people keep cameras off in online meetings?
      reviewed_by_owner: false
    - id: tt.process
      kind: process
      text: How do you get ready for work in the morning?
      reviewed_by_owner: false
    - id: tt.event
      kind: event
      text: Tell me about a time you were late.
      reviewed_by_owner: false
  markers.yaml cue lists. Copy them. Match is case-insensitive. A phrase matches on word boundaries (the letters "so" inside "also" do not match). Reason and example search the whole talk. A point cue counts only when the first word of that cue is among the first 40 whitespace-separated words of the joined learner text (index 0 through 39). A later point cue does not rescue one that starts at index 40 or later.
  markers.yaml
    point: [i think, i believe, in my opinion, my point is]
    reason: [because, since, so, the reason is]
    example: [for example, for instance]
  Number. A whitespace token that is only digits after stripping one trailing .,!?;: counts as example (doc 05 "a specific number"). A capitalised name does not (ADR-028 is cue lists, and no name list is approved). Fifteen spelled out does not.
  Quote. Split the talk on [.!?]. The quote is the stripped sentence that contains the first counted cue, including its ending punctuation when it has one. Absent markers have quote null. Ids and order are always point, reason, example. present is boolean. A marker is not an observation.
  Gold. Copy these JSON lines to content/timed_talk/markers_gold.jsonl. The test loads that file, runs the pure matcher, and asserts every boolean. Precision is (present predictions that the row marks true) / (present predictions). It must be >= 0.85. Also assert the two word-index cases in code: thirty-nine words "w" then "I think yes." is point present; forty words "w" then "I think yes." is point absent. Quote checks: the hello row's point quote is "I think we should wait." The because row's reason quote is "I left because the bus was late."
  {"text": "I think we should start now.", "point": true, "reason": false, "example": false}
  {"text": "I believe this plan works well.", "point": true, "reason": false, "example": false}
  {"text": "In my opinion this plan works.", "point": true, "reason": false, "example": false}
  {"text": "My point is we should wait.", "point": true, "reason": false, "example": false}
  {"text": "I left because the bus was late.", "point": false, "reason": true, "example": false}
  {"text": "I left since the bus was late.", "point": false, "reason": true, "example": false}
  {"text": "I left so we could start.", "point": false, "reason": true, "example": false}
  {"text": "The reason is the bus was late.", "point": false, "reason": true, "example": false}
  {"text": "I am also ready now.", "point": false, "reason": false, "example": false}
  {"text": "For example I missed the bus.", "point": false, "reason": false, "example": true}
  {"text": "For instance I missed the bus.", "point": false, "reason": false, "example": true}
  {"text": "I waited 15 minutes at the stop.", "point": false, "reason": false, "example": true}
  {"text": "I waited fifteen minutes.", "point": false, "reason": false, "example": false}
  {"text": "Sarah called yesterday afternoon.", "point": false, "reason": false, "example": false}
  {"text": "We should wait until the rain stops.", "point": false, "reason": false, "example": false}
  {"text": "Hello there. I think we should wait.", "point": true, "reason": false, "example": false}
  {"text": "SO I left early today.", "point": false, "reason": true, "example": false}
  Text source. Join learner text_display in Turn.idx order with a single space. Never text_live, never coach text, never text_verbatim. Empty join → three absent markers. markers.py must not import an LLM client and must not contain the string text_live.
  Session start. POST /sessions and POST /api/v1/sessions share SessionCreateRequest. mode gains timed_talk. Optional prompt_id (max 32), duration_s, retell_of_session_id. Omitted duration_s means 90. Store nothing in plan_json for this mode. After the session row exists, call LearnerService.upsert_timed_talk with prompt_id, target_s, retell_of_session_id, and null word_count, fillers_per_100, and markers_json. Do not construct TimedTalk outside learner/ and storage/.
  422 InvalidTimedTalk when: mode is timed_talk and prompt_id is missing, blank, or unknown; duration_s is not 60, 90, or 120; prompt_id, duration_s, or retell_of_session_id is sent with any other mode; timed_talk is combined with scenario_id, topic_id, or level; retell_of_session_id points at a session that has no timed_talk row; the prompt_id differs from that row; that row's own retell_of_session_id is set; this user already has a timed_talk row whose retell_of_session_id is that session. Another user's session id, or a missing session id, is NotFound 404, same as get session. An unreviewed prompt still starts.
  Add get_timed_talk(user_id, session_id) -> TimedTalkView | None and find_retell_session_id(user_id, original_session_id) -> int | None on the Learner service. TimedTalkView is a pydantic model in learner/schemas.py with session_id, prompt_id, target_s, word_count, fillers_per_100, markers_json, retell_of_session_id. Reads do not write.
  Turn policy. When session.mode is timed_talk, do not feed VAD speech_end into the turn end and do not apply max_utterance_ms. Append every valid PCM16 frame to one buffer. A bad frame still emits BAD_FRAME. on_text emits BAD_TEXT and does not create a turn. on_ptt does not end the buffer. The buffer completes on end_turn (reason user) or when clock.now() is at or past the deadline (reason timer). Deadline is clock.now() plus target_s at VoiceLoop.start, read from the timed_talk row. Zero bytes still completes: no learner turn. One non-empty buffer is one learner turn, including silence inside it. The first completion wins; a second end_turn or a later timer is a no-op. Unit tests call the buffer with an injected now. They must not sleep 60 seconds. 2000 ms of zero PCM does not complete the buffer. 31000 ms of zero PCM does not complete it either. end_turn then returns one utterance of that PCM.
  Close. No greeting, no conversation brief, no conversation_llm acquire, no reply(). Factory: for timed_talk, on_start is None and reply is None. After the buffer completes and ASR has finished (or there was no audio), emit {"t":"talk_end","reason":"user"|"timer"} then ConversationEngine.speak_close. speak_close acquires only tts_coach, inserts one coach turn, emits coach / audio / coach_done / metrics, and releases tts. The coach text is exactly "Thanks. I'll review that talk." TTS failure emits TTS_FAILED and still continues. Then the existing end path: close the loop, enqueue analyze_session, stream analysis. Client {"t":"end"} on a timed_talk session is the same as end_turn reason user. Add {"t":"end_turn"} to ClientFrame (extra forbid) and to contracts/ws.v1.json after_hello. Add talk_end under server_frames. Both /ws/session and /ws/v1 accept end_turn. Cancel the timer task on completion and on socket close.
  Analysis. Stage 8 keeps the P1 vocab fields and the T-090 candidates. When mode is timed_talk, add "markers": the three-item list. Otherwise omit the key. No new model call. Stage 10, on the normal path and on the idempotent early return, loads the existing timed_talk row and upserts word_count, fillers_per_100, and markers_json. Keep that row's prompt_id, target_s, and retell_of_session_id. word_count is stage-7 metrics.words, or 0 when that field is missing. fillers_per_100 is metrics.fillers_per_100w, or null when that field is missing. markers_json is json.dumps of the stage-8 list with compact separators. A conversation session does not write a timed_talk row. A second stage-10 run updates the same row. Pass stage 7 into run_persist_stage as an optional dict defaulting to {}. Do not write an observation for a marker.
  Review. When mode is not timed_talk, review.v1 has no markers key and no retell_delta key. When it is, markers is the stage-8 list, or three absent rows if that list is missing. retell_delta is present only when this session's timed_talk.retell_of_session_id is set and get_timed_talk finds that original row. Shape, and no other keys: word_count is (this word_count or 0) minus (original word_count or 0), an int; fillers_per_100 is round((this or 0) minus (original or 0), 1); markers_gained is the ids in order point, reason, example that are present now and not present on the original. Null original markers_json means every original marker is absent. Do not add a sentence. Grammar stages still run.
  OpenAPI. Regenerate contracts/openapi.v1.json as json.dumps(app.openapi(), indent=2, sort_keys=True) plus a trailing newline. Then python scripts/gen_api_clients.py. Do not hand-edit the clients. Session create gains prompt_id, duration_s, and retell_of_session_id. Do not add a timed-talk GET route.
Verify:
  uv run pytest -q backend/tests/unit/test_timed_talk.py backend/tests/unit/test_vocab.py backend/tests/unit/test_vocab_lexicon.py backend/tests/unit/test_persist_observations.py backend/tests/unit/test_api_v1.py::test_openapi_snapshot_matches_app backend/tests/unit/test_api_v1.py::test_generated_clients_match_openapi backend/tests/unit/test_api_v1.py::test_ws_contract_snapshot_exists backend/tests/unit/test_learner_single_writer.py
  uv run ruff check on the touched Python files
  Cases: gold booleans all match and precision >= 0.85; point index 39 counts and index 40 does not; "also" is not a reason; 15 is an example and fifteen is not; Sarah is not an example; unknown prompt, blank prompt, duration 45, prompt_id on a conversation, scenario_id on timed_talk, and a second retell are 422; another user's retell target is 404; omitted duration_s stores target_s 90; reviewed_by_owner false still starts; 2000 ms and 31000 ms of silence do not end the buffer; end_turn ends it once; the timer path completes with reason timer without a real 60 s sleep; talk_end precedes the exact close sentence; conversation_llm is not acquired; one learner turn holds the whole buffer; a conversation session still ends on hangover; stage 8 omits markers unless mode is timed_talk; stage 10 upserts one row and a second run does not insert another; retell_delta numbers equal the subtraction of the two rows; markers_gained lists only a marker that was absent then present; no observation row is written for a marker; markers.py contains neither text_live nor an LLM import.
Depends on:  T-088 done, T-094 done, gate 2 approved 2026-12-11
Risks: max_utterance_ms is 30000, so a talk that still uses TurnPolicy would split before the timer; speak_close must not call engine.start (that acquires conversation_llm and writes a brief); the stage-10 early return must also upsert or a retry leaves the metrics null
Result:    done 2026-12-12. One PCM buffer until end_turn or the deadline. Stage 8 markers. Stage 10 upserts the timed_talk row. Review retell_delta is the subtraction of the two rows. 69 pytest passed [M] (timed talk, WS, turn policy, vocab, persist, OpenAPI, single-writer). Ruff clean. All three prompts stay reviewed_by_owner false. A digits-only token counts as example; a capitalised name does not. Web screen is still T-097.
```

### Brief — T-104 Studio design language + functional states (web + Flutter)
```
T-104 Studio design language + functional states (web + Flutter)
What:        Give both clients one distinctive, high-craft look and real screen states — presentation and chrome
             only. Invent the "Studio" visual system (warm dark console; humanist system-sans prose + system-mono
             data; one amber live accent) and "The Reed" voice-state instrument, then re-skin every existing
             screen and fill empty/loading/error/success/nothing-due/mic-denied/job-running states, each with a
             clear next action. No API, route, backend, WS-event, or teaching-copy change.
Requirements: NFR-014 (one IA/labels/states across web + Flutter); frontend-nextjs a11y (degrade to text-only;
             keyboard; visible focus; labelled controls; no colour-only status; mic only on user action);
             Flutter tap targets >= 44 px.
Decisions/ADRs: D-11; ADR-014 (static export on loopback; no next/font/google, no CDN, no analytics, local/system
             fonts only); ADR-009 (Talk has no live corrections — corrections only in Review); ADR-002/D-10 (UI
             renders API state; never writes mastery). Implementer = Cursor model composer-2.5 (D-10).
Identity — "Studio" (identical token values on both clients):
  type      Humanist system sans for prose; system monospace for every datum/label/state word/timer/count/
            confidence/mastery band. Web sans `system-ui,-apple-system,"Segoe UI",Roboto,sans-serif`; web mono
            `ui-monospace,"SF Mono","Cascadia Mono","Roboto Mono",Menlo,Consolas,monospace`. Flutter: default
            platform sans; mono via fontFamilyFallback ['monospace']. No bundled or remote fonts.
  colour    "Studio dark": ground #16130F, panel #1F1B16, elevated #272118, hairline #332C22; text #EDE6DA,
            muted #A89C88; amber accent #E8A33D (+ dim #8A6526); error clay #C96A4A; success sage #7E9B6B.
            No blue/indigo/purple, no Material teal, no gradients, no glass. One primary look (dark).
  geometry  "Console": panels ~8 px radius each with a 2 px left accent rule marking section/band; controls 6 px;
            the mic is the ONLY circle.
  rhythm    8 px grid; <= 40 rem reading column; mono uppercase letter-spaced section labels as dividers.
  motion    140 ms ease on state change/submit/record; 180 ms Reed transitions. Data-driven, never looping on
            the voice path. Flutter haptic ONLY on record start and stop.
  voice sig "The Reed": one horizontal baseline instrument, four non-chat states each with a mono label + shape
            (never colour-only): Ready = flat hairline; Listening = live amplitude bars + dimmed silence cue;
            Thinking = one bounded left-to-right sweep (not a spinner); Speaking = steady amber segments. Driven
            by the existing WS VoiceState (listening/transcribing/thinking/speaking/idle). No new events.
  nav       "Console bar": persistent 3-slot bottom bar — Today / Talk (centre, emphasised) / Review — one clear
            primary path into Talk/Practice. Secondary screens (Words, Scenarios, Timed talk, Week, History,
            Settings) quieter, reached from Today. Flutter drops the flat push-only hub for primary slots.
  honesty   API status/confidence/mastery as mono StatusChips (shape + text); confirmed vs suspected distinct;
            dispute only where Review already offers it; summary source (llm|template) labelled.
Functional (existing screens only):
  Shared     One reused StateView (loading / error+Retry / empty+next-action / job-running determinate-%-or-
             labelled); one StatusChip; one ConsoleBar.
  Setup `/`  Profile badge Offline-ready/Hosted; MicTest as Reed test mode (Record 3 s + level); checking/ready/
             mic-denied -> "Grant mic" or "Continue text-only".
  Log in/up  Email+password; dead "Sign up with Google" stays a no-op, rendered disabled + "Not available"; no
             API call (keep existing test green); keyboard + visible focus.
  Onboarding Re-skin "Your profile"; progressive disclosure of optional fields.
  Today      Primary hub: <= 3 plan items, each with its one cited API reason as a mono chip; Accept/Skip exactly
             per plan status (open -> Accept+Skip, accepted -> Skip); nothing-due -> "Start a conversation";
             loading/error; quiet secondary menu to other screens.
  Talk       Reed loop: large labelled mic (the circle), PTT/hands-free toggle, hold-to-talk; live state from
             VoiceState; captions with coach (prose) vs learner (indented mono) distinction; NO live grammar
             (ADR-009); level + silence cue; headphones notice; typed + Send-text degraded path when mic/ASR/TTS
             fails; mic released on Stop/Leave/unmount; topic/scenario chip only when the session exposes one;
             End -> analysis % -> Open review. Timed talk = same loop + length chip (60/90/120) + End turn.
             Flutter MUST render TalkSession.serverState via The Reed (today it is not shown).
  Practice   Four visibly distinct modes so the learner never guesses: Teach = read-only example panel (no
             input); Check = typed answer; Spoken = Reed record with the 30 s cap VISIBLE + released on stop +
             typed fallback when ASR-B is down; verdict/ladder from the API. Teaching text copied verbatim.
  Review     Focus budget: <= 3 focus points with evidence; confidence/status chips (confirmed/suspected) shown
             honestly; category "why" text verbatim; example from what the API returns (do NOT invent audio
             playback — local-offline review audio is false); dispute where Review already offers it; positives;
             summary with source labelled; "Practise this" only when practise.concept_id is set; never invent
             mastery.
  Words      Filter chips All/Proposed/Learning/Used unprompted/Established/Skipped; mastery band from API only
             (mono + shape, not colour-only); empty "No words in this list" + next action.
  Scenarios  Easier/Default/Harder; Start scenario -> Talk; scenario text verbatim.
  Week       "Weekly summary" prose with source labelled; empty + job-running states.
  History    "Session history" list; empty "No sessions yet"; per-session Open review; job-running.
  Progress   30-day metrics/mastery from API; empty "No conversation days recorded yet."
  Settings   "Settings and data": facts CRUD, export (job-running), session delete, typed delete-all confirm;
             voice/retention/correction read-only; advanced/debug latency hidden unless already present
             (progressive disclosure). Do NOT flip reviewed_by_owner.
  Labels     Unify nav/screen labels across both clients (Today, Talk, Review, Words, Scenarios, Timed talk,
             Week, History, Settings) — chrome labels only, not teaching copy.
Files:
  Web (new)  frontend/src/components/{Reed,StateView,ConsoleBar,StatusChip}.tsx
  Web (edit) frontend/src/app/globals.css (token system + base styling); frontend/src/app/layout.tsx (Console
             chrome, skip-link, font vars); frontend/src/components/{TodayScreen,TalkScreen,PracticeScreen,
             ReviewScreen,WordsScreen,ScenariosScreen,WeekScreen,HistoryScreen,ProgressScreen,SettingsScreen,
             SignInScreen,SignUpScreen,SetupScreen,OnboardingForm,MicTest}.tsx (presentation only; no API client
             change).
  Flutter(new) mobile/lib/theme/{app_theme,tokens}.dart; mobile/lib/widgets/{reed,state_view,console_scaffold,
             status_chip}.dart
  Flutter(edit) mobile/lib/main.dart (apply theme + console bottom nav for Today/Talk/Review; push stays for
             secondary); mobile/lib/screens/*.dart (12 screens, presentation); mobile/lib/talk/talk_session.dart
             only to expose serverState to the widget (no WS/protocol change).
Workflow:    coach-implement, Agent mode; implementer = composer-2.5 (D-10). Design session wrote no code.
             coach-verify + coach-docs-handoff after.
Out of scope: new routes/APIs/product features; new backend/OpenAPI/WS events; Google OAuth wiring (button stays
             a no-op); P3; P5 (barge-in, voice clone, time-capsule); pedagogy YAML and any teaching/scenario/
             card/timed-talk copy; reviewed_by_owner; Host/Origin/auth; paid providers; new npm/pub packages;
             remote or bundled web fonts; Playwright; running the app unless the owner says "run".
Verify:      cd frontend && pnpm typecheck && pnpm test && pnpm build (keep existing 102 Vitest incl. the
             Google-button no-API-call test green); /home/ahmed-asif/develop/flutter/bin/flutter test in mobile/
             (keep 33 green); manual browser + Android pass only if the owner says "run".
Depends on:  T-052, T-079/T-080, T-100/T-101.
Done:        Both clients share the Studio look and The Reed voice signature; every listed screen has styled
             empty/loading/error/success/nothing-due/mic-denied/job-running states each with a next action;
             parity holds (NFR-014); a11y rules met; no API/teaching/scope change; verify commands green.
Result:      done 2026-12-15 (`6cfb447`). Implementer composer-2.5. Frontend 102 Vitest + typecheck + build `[M]`.
             flutter test 33 `[M]`. Flutter History added. No live browser/device pass. Review confidence chips
             omitted where the API has no field.
```

### Brief — T-105 local-offline WS ticket for signed-in Talk
```
T-105 local-offline WS ticket for signed-in Talk
What:        Signed-in Talk on local-offline must get a 60s WS ticket and connect as that user, so Flutter
             (and web after email login) no longer 404 on /api/v1/auth/ws-ticket then 409 on the leftover session.
Requirements: FR-083, NFR-014          Decisions/ADRs: D-19, ADR-029, T-047 (ticket shape unchanged), D-14
Docs to read: docs/11-security-privacy.md Sign-in paragraph; docs/10-lld-api.md WS; backend/api/security.py
             (local auth allow-list, negotiate_ws_*); backend/auth/routes.py ws_ticket; backend/api/ws.py
             _authenticate_ws; mobile/lib/talk/talk_session.dart startAndConnect; frontend TalkScreen.tsx
Workflow:    coach-implement; implementer MUST be composer-2.5 (D-10); tests first; then coach-verify +
             coach-docs-handoff by the parent session. Do not commit unless tests are green.
Files/components touched: backend/api/security.py, backend/auth/routes.py, backend/api/ws.py,
             backend/tests/unit/test_auth.py (and WS tests if present), mobile/lib/talk/talk_session.dart,
             mobile/lib/api/api_client.dart (end session REST), mobile/test/talk_session_test.dart,
             frontend/src/components/TalkScreen.tsx (+ TalkScreen.test.tsx if needed)
Out of scope: Google sign-in; /api/me still 404 on local-offline; hosted behaviour; new routes; schema;
             OpenAPI regen unless a contract field changes (it should not); model/RAM; teaching copy;
             ending owner sessions in Postgres; git commit unless the parent asks
Behaviour:
  1. local-offline POST /api/v1/auth/ws-ticket (and /api/auth/ws-ticket) with a valid access bearer returns
     the same WsTicketResponse as hosted (60s). Missing/invalid bearer → 401, not 404.
     Unauthenticated call must not stay 404 from the /api/auth/* block. POST /api/auth/google and /api/me
     stay 404 on local-offline.
  2. Remove the profile==hosted-only guard on ws_ticket().
  3. local-offline WebSocket: offered coach.token.* first verify_ws_ticket → that user_id; else launch-token
     compare → app.state.user_id. Invalid both → reject upgrade as today. Hosted path unchanged (ticket only).
     One live socket per user unchanged. Session row must belong to the authenticated WS user.
  4. Flutter already calls fetchWsTicket after createSession. After (1) that works. If ticket or socket
     setup fails after a session was created, POST /api/v1/sessions/{id}/end (add api_client helper) so a
     retry is not 409. Do not swallow the original error.
  5. Web TalkScreen: if getAccessToken() is set, fetchWsTicket like hosted; else keep launch token (unsigned
     local HTML). Same end-on-failure if you already created a session in that start path.
Verify:      uv run pytest backend/tests/unit/test_auth.py backend/tests/unit/test_fake_smoke.py -q (and any
             WS unit tests you add/touch); uv run ruff check backend; new cases: local-offline register/login
             → bearer ws-ticket 200; ticket opens WS as that user; launch-token WS still works without ticket;
             no-bearer ws-ticket is 401 not 404; google still 404. mobile: /home/ahmed-asif/develop/flutter/bin/flutter
             test; frontend: cd frontend && pnpm test (TalkScreen). Do not run the live app unless asked.
Depends on:  T-102, T-047        Risks: treating launch token as a ticket; leaving sessions active on failure
Done:        local-offline issues 60s WS tickets for a valid access bearer; unsigned local HTML still uses the launch token on WS; ticket/create failure ends the session so a retry is not 409.
Result:      done 2026-12-16. Implementer composer-2.5. pytest auth+smoke 25 passed; ruff clean; frontend 104 Vitest; flutter test 34 `[M]`. Live device pass not run in this session.
```

### Brief — T-106 Flutter keystore session restore
```
T-106 Flutter keystore session restore
What:        After Android Recents kill, a signed-in user reopens on ConsoleScaffold (not SignInScreen) by
             persisting the refresh token in the OS keystore and refreshing access on cold start.
Requirements: FR-083, NFR-014          Decisions/ADRs: D-20, ADR-030 (amends T-054 memory-only for Android)
Docs to read: DECISIONS D-20, ADR-030; docs/11 Sign-in paragraph (web sessionStorage); mobile/lib/api/token_store.dart;
             mobile/lib/main.dart; mobile/lib/app_state.dart; mobile/lib/api/api_client.dart (setTokens, refresh, logout)
Workflow:    coach-implement; implementer MUST be composer-2.5 (D-10); tests first; then parent coach-verify +
             coach-docs-handoff. Do not git commit unless the parent asks.
Files/components touched: mobile/pubspec.yaml, mobile/pubspec.lock (after flutter pub get),
             mobile/lib/api/token_store.dart, new mobile/lib/api/token_vault.dart (or equivalent),
             mobile/lib/main.dart, mobile/lib/app_state.dart, mobile/lib/api/api_client.dart,
             mobile/test/token_store_test.dart (new), mobile/test/api_client_test.dart,
             mobile/test/widget_test.dart or a small restore widget test. Docs only if parent asks.
Out of scope: web sessionStorage change; last console tab restore; Google sign-in; backend/auth routes;
             SharedPreferences plaintext; cookies; logging tokens; git commit; live device run unless asked
Behaviour:
  1. TokenVault: readRefresh / writeRefresh(null deletes). MemoryTokenVault default for tests.
     Android production: flutter_secure_storage, key coach.refresh. Do not construct the plugin in unit tests.
  2. TokenStore keeps access+refresh in RAM. setTokens and clear also write the vault. After login, register,
     Google login, refreshAccessToken, logout, and deleteAccount, await persist so a kill cannot race.
  3. main() async: WidgetsFlutterBinding.ensureInitialized(); hydrate vault; if refresh present, POST refresh;
     success → signedIn + ConsoleScaffold; fail/missing → SignInScreen. Show a short loading home while restoring
     (no empty flash of SignIn then Console).
  4. Failed refresh / 401 refresh path still tokens.clear() + authRequired (clears vault).
  5. Never log email, password, or tokens. Never write tokens to plaintext SharedPreferences or the repo.
Verify:      /home/ahmed-asif/develop/flutter/bin/flutter pub get
             /home/ahmed-asif/develop/flutter/bin/flutter test
             New tests: MemoryTokenVault round-trip; hydrate then isSignedIn false until refresh fills access;
             login writes refresh into the injected vault; clear deletes vault; restore success shows console
             (inject vault+http); restore 401 shows sign-in. Existing api_client_test and sign_in_screen_test stay green.
             Do not require a device. Do not run pytest unless you touch backend (you should not).
Depends on:  T-054, T-102, D-20        Risks: plugin in unit tests (use MemoryTokenVault); unawaited persist after login
Done:        Android (non-web) stores refresh in flutter_secure_storage; cold start hydrates then POST refresh; 401 clears vault; other restore errors keep it.
Result:      done 2026-12-17. Implementer composer-2.5. flutter test **44** passed `[M]`. No device pass.
```

### Brief — T-107 Google Sign-In wired
```
T-107 Google Sign-In wired
What:        Continue/Sign up with Google on web + Flutter posts a real Google ID token to
             POST /api/v1/auth/google; the API verifies it (JWKS) and issues existing tokens.
             New Google users are created. local-offline no longer 404s this route.
Requirements: FR-083, NFR-014          Decisions/ADRs: D-21, ADR-031 (amends D-19 dead button; T-047 HMAC seam stays for tests)
Docs to read: DECISIONS D-21 ADR-031; backend/auth/google.py; backend/auth/routes.py google_sign_in;
             backend/api/security.py _AUTH_LOCAL_*; backend/main.py verifier install; backend/core/offline.py
             resolve_egress_extra_hosts; mobile sign_in/sign_up; frontend SignInScreen.tsx
Workflow:    coach-implement; implementer MUST be composer-2.5 (D-10); tests first; parent docs-handoff.
             Do not git commit unless the parent asks.
Files/components touched:
  pyproject.toml + uv.lock (cryptography), backend/auth/google.py, backend/auth/routes.py,
  backend/api/security.py, backend/main.py, backend/core/offline.py (googleapis extra host when client id set),
  backend/core/config.py if needed, backend/tests/unit/test_auth.py, new JWKS fixture test,
  mobile/pubspec.yaml+lock, mobile/lib/config/api_config.dart, mobile google sign-in helper,
  mobile/lib/screens/sign_in_screen.dart, mobile/lib/screens/sign_up_screen.dart, mobile tests,
  frontend SignInScreen + SignUp if present + tests, frontend GIS loader only when env set
Out of scope: Firebase; password reset; linking Google to an existing password user (keep 409 on password
             register if email taken); changing /api/me 404 on local-offline; live Google in CI;
             git commit; Play Console SHA setup beyond a README/dart-define note
Behaviour:
  1. Verifier: HMAC path unchanged for tests/smoke. If HMAC fails, verify RS256 with JWKS
     https://www.googleapis.com/oauth2/v3/certs (kid). iss accounts.google.com or https://accounts.google.com;
     aud == ENGLISH_COACH_GOOGLE_CLIENT_ID; exp future; sub required. Inject JWKS fetch in tests
     (recorded JSON). No socket in pytest. Missing/invalid → 401. Never log token/email.
  2. local-offline: install GoogleIdTokenVerifier like hosted (local auth secret as HMAC key).
     Remove hosted-only 404 on POST /google. Add /api/auth/google to local open auth paths
     (same dispatch as register/login). Tests that expect 404 on google for local-offline must
     expect 401 without a valid token instead. HMAC-signed test tokens still 200 when verifier is set.
  3. When google_client_id is set, local-offline socket guard may include www.googleapis.com
     (D-14 exception). When unset, do not add the host; Google verify JWKS is skipped.
  4. Flutter: google_sign_in; serverClientId from String.fromEnvironment('GOOGLE_SERVER_CLIENT_ID').
     Inject GoogleSignInPort so tests never construct the plugin. Empty client id → button disabled
     or snackbar "Google sign-in is not configured". Success → existing loginWithIdToken + persist + signedIn.
     Same control on SignUpScreen (find-or-create). Cancelled picker is not an error.
  5. Web: if NEXT_PUBLIC_GOOGLE_CLIENT_ID set, enable the Google button and GIS (accounts.google.com
     script on sign-in/up only). Callback posts id_token via loginWithGoogleIdToken. If unset, keep
     disabled. Tests: with client id mocked, click calls login helper (fake GIS); without id, no API.
  6. cryptography: add via uv add cryptography; ruff clean. uv run pytest on auth + offline tests.
Verify:      uv add is done; uv run pytest backend/tests/unit/test_auth.py backend/tests/unit/test_offline.py -q
             (and new google jwks test); uv run ruff check backend
             /home/ahmed-asif/develop/flutter/bin/flutter test
             cd frontend && pnpm test (SignIn/SignUp)
             Do not run live Google or the device.
Depends on:  T-047, T-102, D-21
Risks:       live JWKS in unit tests (forbid); leaving local google 404; HMAC-only so real tokens 401
Done:        Google buttons post id_token; JWKS v1 PEM; local-offline serves /auth/google; GIS only when client id set.
Result:      done 2026-12-17. Implementer composer-2.5. pytest 37 auth/offline/jwks; flutter 50 (defaults + GIS renderButton ID token); vitest 105 `[M]`. No live Google.
```

### Brief — T-108 Account identity API
```
T-108 Account identity API
What:        GET/PATCH /api/v1/me and POST /api/v1/auth/password so a signed-in user can read email/auth_kind and password accounts can change email and password. GET/PATCH /me work on local-offline; DELETE /me stays 404 there.
Requirements: FR-084, FR-083          Decisions/ADRs: D-22, ADR-032, ADR-029
Docs to read: ADR-032; docs/10 account paragraph; docs/11 sign-in paragraph; backend/api/rest.py delete_me; backend/api/security.py local /api/me 404; backend/auth/users.py; backend/auth/passwords.py; backend/api/schemas.py
Workflow:    coach-implement; implementer MUST be composer-2.5 (D-10); then coach-verify + coach-docs-handoff + coach-commit
Files/components touched: backend/api/{rest,schemas,security}.py; backend/auth/{users.py,routes.py if password route lives there}; backend/tests/unit/test_auth.py; contracts/openapi.v1.json; clients/ts/api_v1.ts; clients/dart/api_v1.dart; clients/dart/lib/api_v1.dart
Out of scope: Flutter/web UI (T-109, T-110); email verification; password reset without current password; changing Google email; DELETE /me behaviour; PUT /profile fields; new tables/migrations; new deps
Steps:
  1. Tests first: GET /me 200 with display_email + auth_kind password|google + created_at (both profiles, bearer). Missing bearer 401. User A cannot see B. local-offline GET/PATCH /me not 404; DELETE /me and GET /me/usage still 404 locally. PATCH email with current password updates display_email and auth_subject; login with new email works, old email 401. Duplicate email 409. Wrong current password 401 same message as login. Google user PATCH email or POST password → 409 AUTH_KIND. POST /auth/password then login with new password. Auto local user without password_hash cannot change email.
  2. Implement GET /me, PATCH /me, POST /auth/password. Reuse register email normalisation and hash_password. Never log email/password.
  3. security.py: local-offline 404 only for DELETE /api/me and paths that start with /api/me/ (usage). GET/PATCH /me fall through to local-offline dispatch.
  4. OpenAPI: json.dumps(app.openapi(), indent=2, sort_keys=True) + newline; python scripts/gen_api_clients.py; do not hand-edit clients.
Verify:      uv run pytest backend/tests/unit/test_auth.py backend/tests/unit/test_api_v1.py::test_openapi_snapshot_matches_app backend/tests/unit/test_api_v1.py::test_generated_clients_match_openapi -q
             uv run ruff check backend
Depends on:  T-102, T-107, D-22
Risks:       flattening GET /me/usage into the me 404; leaking email in logs
```

### Brief — T-109 Flutter Settings account + profile
```
T-109 Flutter Settings account + profile
What:        Settings (AccountScreen) shows You and Learning and can save them. Keep sign-out and typed DELETE. Studio tokens only.
Requirements: FR-001, FR-084, NFR-014          Decisions/ADRs: D-22, ADR-032
Docs to read: docs/06 §3 screen 8; ADR-032; mobile/lib/screens/account_screen.dart; mobile/lib/api/api_client.dart; frontend OnboardingForm field list; mobile/lib/theme/tokens.dart
Workflow:    coach-implement; implementer MUST be composer-2.5 (D-10)
Files/components touched: mobile/lib/screens/account_screen.dart; mobile/lib/api/api_client.dart; mobile/test/account_screen_test.dart; mobile/test/api_client_test.dart as needed
Out of scope: backend; web Settings (T-110); facts CRUD; export; new plugins; changing console nav
Steps:
  1. ApiClient: GET/PUT profile (existing /profile), GET/PATCH me, POST auth/password. Use generated path constants.
  2. Load GET me + GET profile on open. Header: circle with name initial, display name, email caption.
  3. You: display name field; email editable only when auth_kind=password (needs current password on save); Google email read-only + "Managed by Google"; Change password sheet (current + new, 8–128) only for password.
  4. Learning: L1 and main goal required; accent select GA/British/either; self_level A2–C1; minutes 0–1440; interests comma-separated. Save → PUT /profile. Success snackbar; 4xx via StateView.
  5. Existing Sign out and Delete account stay below. Keyboard: 48 px min tap; labels not colour-only.
Verify:      /home/ahmed-asif/develop/flutter/bin/flutter test
             Tests: load paints name and email; save PUT profile; password user can PATCH me; google user has no password/email edit; DELETE still needs DELETE.
Depends on:  T-108
Risks:       calling DELETE /me on local-offline (leave as today); empty PUT wiping fields
Done:        Settings loads GET /me + /profile; You + Learning save; Google email read-only; DELETE still needs DELETE.
Result:      done 2026-12-17. flutter test **57** `[M]`. No device run.
```

### Brief — T-110 Web Settings account + profile
```
T-110 Web Settings account + profile
What:        /settings/ adds You and Learning (same fields as Flutter T-109) above the existing facts/export/delete blocks.
Requirements: FR-001, FR-084, NFR-014          Decisions/ADRs: D-22, ADR-032
Docs to read: docs/06 §3 screen 8; ADR-032; frontend/src/components/SettingsScreen.tsx; frontend/src/api/client.ts; OnboardingForm
Workflow:    coach-implement; implementer MUST be composer-2.5 (D-10)
Files/components touched: frontend/src/components/SettingsScreen.tsx; frontend/src/components/SettingsScreen.test.tsx; frontend/src/api/client.ts; frontend/src/api/types.ts as needed
Out of scope: backend; Flutter; new npm deps; Google GIS on settings
Verify:      cd frontend && pnpm typecheck && pnpm test && pnpm build
Depends on:  T-108
Risks:       hosted-only client helpers skipping GET /me on local-offline
```

### Brief — T-111 Flutter logout returns to sign-in
```
T-111 Flutter logout returns to sign-in
What:        After Log out / Sign out, EnglishCoachApp shows SignInScreen and stays there until the user
             signs in again. Google must not silently re-issue an ID token and bounce them back to the console.
Requirements: FR-083, NFR-014          Decisions/ADRs: D-21
Docs to read: mobile/lib/main.dart (showConsole); mobile/lib/app_state.dart signedOut;
             mobile/lib/auth/google_sign_in_port.dart coachGoogleSignOut;
             mobile/lib/auth/google_sign_in_button/web.dart onCurrentUserChanged;
             mobile/lib/screens/account_screen.dart _logout; mobile/lib/screens/today_screen.dart onLogout
Workflow:    coach-implement; implementer MUST be composer-2.5 (D-10); tests first
Files/components touched: mobile/lib/auth/google_sign_in_port.dart; mobile/lib/auth/google_sign_in_button/web.dart;
             mobile/lib/app_state.dart; mobile/lib/screens/account_screen.dart; mobile/lib/screens/today_screen.dart;
             mobile/test/account_screen_test.dart (and a small EnglishCoachApp logout test)
Out of scope: backend; Next.js; new plugins; changing CORS/Origin; Google One Tap product
Behaviour:
  1. One shared GoogleSignIn instance for GIS renderButton and signOut/disconnect (new instance is a no-op).
  2. Await Google signOut+disconnect (injectable; ignore platform errors) then tokens.clear + authRequired
     + notifyListeners. Today Log out and Settings Sign out use this path. Do not wait on a hung logout HTTP
     after tokens are cleared.
  3. EnglishCoachApp already swaps home when !showConsole; do not popUntil(isFirst) in a way that leaves
     ConsoleScaffold as the visible route after signedOut.
  4. onCurrentUserChanged must not call loginWithIdToken for a Google user that is still signed in only
     because logout did not disconnect. After disconnect, only a new GIS button click should sign in.
Verify:      /home/ahmed-asif/develop/flutter/bin/flutter test
             Tests: EnglishCoachApp with signed-in tokens + AccountScreen Sign out (logout API 204 or 422)
             paints SignInScreen ('Log in to continue'); Google sign-out is invoked; tokens.isSignedIn false;
             existing 422 account test still green. No device required.
Depends on:  T-107, T-109        Risks: GIS auto_select; hot-restart leaving an old GoogleSignIn
Done:        Shared GoogleSignIn; AppState.logOut awaits GIS then revoke then signedOut; Today and Settings use it; no popUntil.
Result:      done 2026-12-17. Implementer composer-2.5. flutter test **65** `[M]`. No live Chrome GIS pass in this session.
```

### Brief — T-112 Flutter web Talk audio
```
T-112 Flutter web Talk audio
What:        Flutter Chrome Talk no longer throws MissingPluginException from flutter_pcm_sound.
             Coach TTS plays through Web Audio; Start with microphone still uses the record plugin (PCM16 stream).
Requirements: NFR-014, FR-010          Decisions/ADRs: D-14
Docs to read: mobile/lib/talk/talk_session.dart (playback.clear on start); mobile/lib/audio/flutter_pcm_playback.dart
Workflow:    coach-implement; then coach-docs-handoff + coach-commit
Files/components touched: mobile/lib/audio/{web_pcm_playback,playback_create,playback_create_web,pcm,record_capture,flutter_pcm_playback}.dart;
             mobile/lib/app_state.dart; mobile/web/index.html; mobile/pubspec.yaml; mobile/test/pcm_test.dart
Out of scope: Next.js; Android plugin changes beyond ignoring MissingPluginException; new capture plugins
Verify:      flutter test; flutter analyze on touched lib files. Owner: hot restart Chrome, Start with microphone, allow mic.
Depends on:  T-054, T-107        Risks: Chrome autoplay (resume AudioContext on the Start click via clear())
Done:        WebPcmPlayback on js_interop; Permissions-Policy microphone=(self); echoCancel on RecordConfig.
Result:      done 2026-12-18. flutter test **67** `[M]`. Hot restart of the running Chrome session was not confirmed.
```

### Brief — T-113 Review live-use (token, deleted, analysis %)
```
T-113 Review live-use
What:        Opening Review while analysis is running shows the same Analysing… + percent UI as Talk (not
             “missing or invalid token” + Retry). A deleted/missing session shows a non-retryable gone
             message. fetchReview uses the same 401 refresh as other REST calls.
Requirements: FR-026, NFR-014          Decisions/ADRs: D-14, ADR-017
Docs to read: doc 10 GET review + jobs; mobile/lib/api/api_client.dart fetchReview vs request;
             mobile/lib/screens/{review,talk,history}_screen.dart; frontend ReviewScreen pollOnce
Workflow:    coach-implement; implementer MUST be composer-2.5 (D-10); then coach-verify, coach-docs-handoff, coach-commit
Files/components touched:
  backend/api/rest.py (_get_review_sync / get_review REVIEW_NOT_READY JSON);
  backend/tests/unit/test_api_rest.py;
  mobile/lib/api/api_client.dart; mobile/lib/screens/review_screen.dart;
  mobile/test/api_client_test.dart; mobile/test/review_screen_test.dart;
  frontend/src/api/client.ts; frontend/src/api/client.test.ts;
  frontend/src/components/ReviewScreen.tsx; frontend/src/components/ReviewScreen.test.tsx
Out of scope: OpenAPI regen unless a documented schema field is added; SessionSummary.job_id;
             persisting Flutter-web refresh (MemoryTokenVault); session delete API; Settings UX;
             WS on Review; Flutter History reload-on-resume (unless a tiny hook is needed)
Steps:
  1. fetchReview (Dart + TS) must go through the authenticated request helper so 401 refreshes
     once. Keep treating 404 REVIEW_NOT_READY as not_ready (not an exception).
  2. Additive REVIEW_NOT_READY JSON: include progress (0.0–1.0 from the session’s analyze_session
     job payload, same lookup pattern as delete_session) and optional job_id. No new route.
     Extend test_review_not_ready_then_ready to assert progress is present when a job exists.
  3. Flutter ReviewScreen: while not_ready / analyzing, keep the preparing/analysing view and
     show percent like Talk (_analysisProgress). On 404 NOT_FOUND (session not found), show
     “This report was deleted or doesn’t exist” with NO Retry. Failed/cancelled stay errors.
     Do not surface “missing or invalid token” as a retryable review error when the resource is gone
     or still analyzing.
  4. Next ReviewScreen: same percent via StateView jobRunning; do not stop the poll on getJob
     errors except terminal job status; 404 NOT_FOUND is gone, not Retry; keep polling on
     REVIEW_NOT_READY.
  5. Tests first/alongside: Dart fetchReview 401 then refresh then REVIEW_NOT_READY; widget
     analyzing % and deleted no Retry; Vitest fetchReview refresh + ReviewScreen analyzing percent
     and NOT_FOUND copy.
Verify:      uv run pytest backend/tests/unit/test_api_rest.py -q -k review;
             uv run ruff check backend/api/rest.py backend/tests/unit/test_api_rest.py;
             cd mobile && flutter test test/api_client_test.dart test/review_screen_test.dart;
             cd frontend && pnpm test -- ReviewScreen client.test
Depends on:  T-029, T-054        Risks: 401 after failed refresh is still a real login failure — send to sign-in, do not fake a deleted report
```

### Brief — T-114 Practice leave / resume / continue / previous
```
T-114 Practice run UX
What:        From Review “Practise this”, a run can be left, resumed, and continued through MCQ then typed
             items. Leave actually leaves. Re-opening the same concept resumes the in-progress run instead
             of always diagnosing from scratch. Previous exists before any attempt is scored.
Requirements: FR-051, NFR-014          Decisions/ADRs: D-10, D-12, ADR-002, ADR-017
Docs to read: doc 10 §11.1 stage machine + §11.5 practice routes; mobile/lib/screens/practice_screen.dart;
             frontend/src/components/PracticeScreen.tsx; backend/api/practice.py create/end
Workflow:    coach-implement; implementer MUST be composer-2.5 (D-10); then coach-verify, coach-docs-handoff, coach-commit
Files/components touched:
  backend/core/errors.py (optional extras on SessionActive);
  backend/api/security.py _coach_error_response extras if needed;
  backend/api/practice.py (_assert_no_active_session payload);
  backend/practice/engine.py (advance action back, only pre-attempt);
  backend/tests/unit/test_practice_api.py; backend/tests/unit/test_practice_engine.py;
  mobile/lib/screens/practice_screen.dart; mobile/lib/api/api_client.dart; mobile/lib/api/api_errors.dart;
  mobile/test/practice_screen_test.dart;
  frontend/src/components/PracticeScreen.tsx; frontend/src/api/client.ts; frontend/src/components/PracticeScreen.test.tsx
Out of scope: Rewinding scored items / deleting observations; new practice stages; OpenAPI regen unless a
             documented field is added (409 extras may stay additive like T-113); Talk session UX;
             changing Host/Origin/auth
Steps:
  Owner-reported path: Review → Practise this → diagnose/teach info → MCQ choose → typed fill card.
  Bugs: Leave practice is a no-op in the UI (POST /end may succeed, screen stays on the item);
        AppBar/system back pops without ending, so the next Practise this is 409 or a brand-new run;
        createPracticeRun always starts diagnose; no Previous; typed item Submit can desync
        (Flutter TextField with no controller).
  1. Leave: POST /end, then show abandoned (or immediately pop/navigate to Review/Today). Never
     swallow the end and stay on the live item. System/AppBar back = Leave (end + leave screen).
     After Leave, the user is not stuck on the fill card.
  2. Resume: POST /practice/runs when the user already has an active practice session for that
     concept must load that run at GET …/next (not diagnose again). Additive 409 SESSION_ACTIVE
     extras {session_id, run_id?, mode, concept_id?} are allowed (keep code SESSION_ACTIVE).
     If the active session is Talk or a different concept, show a clear message — do not start a
     second session. Same-concept resume is the default for Practise this / Today start.
  3. Typed/MCQ continue: MCQ still needs an explicit Submit/Continue after a choice (or auto-submit
     on choose — pick one and test it). Fill/transform: bind the text field to item_id (Flutter
     controller) so Submit/Continue uses the visible text. Empty answer must not silently return.
     After a successful advance, show the next item; retry stays on the same item with Try again.
  4. Previous: visible on teach, noticing, and item steps only while this run has zero attempts
     (engine credits/attempts empty). POST advance {action: back} teach→diagnose, noticing→teach,
     first controlled item→noticing or teach. Hidden after the first scored attempt. Do not
     unwrite Learner observations. Do not add Previous across scored items.
  5. Tests: Flutter Leave pops or shows abandoned and calls end; resume on SESSION_ACTIVE with
     run_id; typed Submit with controller; Previous hidden after an attempt. Vitest Leave navigates
     or shows abandoned. Pytest back before attempts; back after attempts is conflict/hidden;
     409 extras include run_id for an active practice session.
Verify:      uv run pytest backend/tests/unit/test_practice_api.py backend/tests/unit/test_practice_engine.py -q;
             uv run ruff check on touched backend files;
             cd mobile && flutter test test/practice_screen_test.dart;
             cd frontend && pnpm test -- PracticeScreen
Depends on:  T-079, T-080, T-075        Risks: 409 extras vs OpenAPI snapshot; Talk SESSION_ACTIVE must stay blocking
```

### Brief — T-115 Session handoff (pause / continue / abandon)
```
T-115 Session handoff
What:        A leftover active Talk, scenario, practice, or timed-talk session must not block starting
             another task. The learner can Continue the paused one, Finish it (review), or Start this
             instead (quietly abandon: no resume, no analysis). Copy never says “abandoned”.
Requirements: FR-085, FR-025, NFR-014   Decisions/ADRs: D-23, ADR-033, ADR-017, ADR-018, D-10, D-12
Docs to read: docs/10-lld-api.md §5 POST /sessions + T-115 design note + §11.5 practice;
             docs/06 J12; docs/09 session.status; DECISIONS ADR-033;
             backend/api/rest.py _create_session_sync / end_session;
             backend/api/practice.py _assert_no_active_session;
             frontend TalkScreen/ScenariosScreen/PracticeScreen/HistoryScreen;
             mobile talk_session, scenarios_screen, practice_screen, history if present
Workflow:    coach-implement; implementer MUST be composer-2.5 (D-10); then coach-verify,
             coach-docs-handoff, coach-commit
Files/components touched:
  backend/core/errors.py SessionActive extras;
  backend/api/schemas.py SessionCreateRequest.replace_active, PracticeRunCreateRequest.replace_active;
  backend/api/rest.py 409 SESSION_ACTIVE extras; POST /sessions/{id}/abandon; replace_active on create;
  backend/api/practice.py abandon then create; extras include scenario_id;
  backend/practice/engine.py end_run reuse from abandon;
  backend/tests/unit/test_api_rest.py; backend/tests/unit/test_practice_api.py;
  OpenAPI + generated clients only if a documented field is added (replace_active + abandon path);
  frontend/src/api/client.ts; TalkScreen, ScenariosScreen, PracticeScreen, HistoryScreen + tests;
  mobile/lib/api/api_client.dart; talk_session.dart; scenarios_screen.dart; practice_screen.dart;
  History/Today start if they create sessions; matching tests
Out of scope: Concurrent live sessions; new session.status values / migrations; changing Host/Origin/auth;
             auto-abandon without the sheet; showing the word abandoned in the UI
Steps:
  1. POST /sessions without replace_active: if user has status=active, 409 SESSION_ACTIVE with the
     same extras as practice (session_id, mode, concept_id?, run_id?, scenario_id?). Code must be
     SESSION_ACTIVE not a generic CONFLICT.
  2. POST /sessions/{id}/abandon (v1 + unversioned if that is the existing pattern): only the owner’s
     active session. Session → ended + ended_at, NO analyze job. If a practice run on that session
     is not already abandoned, mark it abandoned (reuse PracticeEngine.end_run). Idempotent-ish:
     already ended without a job is 409 or 200 — pick 409 “session is not active” like /end.
  3. replace_active: "abandon" on POST /sessions and POST /practice/runs: abandon the current active
     session (if any), then create. Omit or null keeps today’s 409. Same-concept practice resume
     (T-114) still happens on 409 when extras.concept_id matches — do not require replace for that.
  4. Clients (web + Flutter): on 409 SESSION_ACTIVE when starting a *different* activity, show a
     sheet/dialog: “Continue previous” (navigate to Talk ?session= or Practice run) vs
     “Start this instead” (retry create with replace_active=abandon). Same-activity resume stays
     silent (practice same concept; Talk with session query). History: Continue for active;
     End session stays Finish (analysis). After Start this instead, go straight into the new task;
     no abandoned screen.
  5. Tests: pytest 409 extras on POST /sessions; abandon leaves ended + no job; replace_active
     creates a second session; practice abandon-then-create. Flutter + Vitest: sheet on 409;
     Continue navigates; Start this instead retries with replace_active; no “abandoned” string
     in new UI copy (existing practice abandoned stage JSON is fine internally).
Verify:      uv run pytest backend/tests/unit/test_api_rest.py backend/tests/unit/test_practice_api.py -q;
             uv run ruff check on touched backend files;
             cd mobile && flutter test (touched tests);
             cd frontend && pnpm test -- TalkScreen ScenariosScreen PracticeScreen HistoryScreen
Depends on:  T-114        Risks: OpenAPI snapshot if abandon path is added; leftover active rows in the
             owner’s DB — abandon/replace must clear them so Talk can start
```

### Brief — T-116 Flutter MCQ continue uses selected choice
```
T-116 Flutter MCQ continue
What:        Choosing an MCQ option then tapping Continue submits that option. Empty MCQ still
             shows “Choose an answer before continuing.” and does not POST.
Requirements: FR-051, NFR-014          Decisions/ADRs: D-10, D-12, ADR-017
Docs to read: TASKS T-114 step 3; mobile/lib/screens/practice_screen.dart _submitItem vs _item;
             frontend/src/components/PracticeScreen.tsx handleSubmitItem
Workflow:    coach-implement; implementer MUST be composer-2.5 (D-10); then coach-verify,
             coach-docs-handoff, coach-commit
Files/components touched:
  mobile/lib/screens/practice_screen.dart;
  mobile/test/practice_screen_test.dart;
  frontend/src/components/PracticeScreen.tsx only if the same bug exists;
  frontend/src/components/PracticeScreen.test.tsx
Out of scope: New practice stages; OpenAPI; Host/Origin/auth; Talk; redesign of submit vs auto-advance
Steps:
  Owner: option is selected (radio/highlight) but Continue shows Choose an answer before continuing.
  Cause: T-114 bound typed items to TextEditingController; _submitItem uses
  (controller?.text ?? _answer). For choose items the field is empty so _answer is ignored.
  1. Flutter: when step.choices is non-empty, the submitted answer is the selected choice text
     (_answer), not the unused controller. Typed items still use the controller. Spoken still
     recording-or-typed. Empty MCQ: same error copy, no POST. Successful tap posts JSON
     {item_id, answer} with the choice text.
  2. Tests: widget test with choices, tap option, Continue, POST body answer is that text;
     Continue with no selection shows the choose-an-answer copy and attemptPosts==0.
     Vitest: same two cases if web already shares `answer` state (add tests even if no product change).
  3. Scan practice_screen for the same controller-vs-_answer mix on retry / try-again; do not
     refactor unrelated UI.
Verify:      cd mobile && flutter test test/practice_screen_test.dart;
             cd frontend && pnpm test -- PracticeScreen
Depends on:  T-114        Risks: none architectural
```

### Brief — T-117 Practice item shows sentence + instructions; hint on retry
```
T-117 Practice item stimulus
What:        After MCQ, an error-spot item shows the incorrect sentence to fix, plus instructions.
             A wrong try still uses the ladder (prompt then hint). GET next never leaks
             correct_sentence, accepted_answers, or item hint.
Requirements: FR-051, NFR-014          Decisions/ADRs: D-10, D-12, ADR-017, G4
Docs to read: docs/10-lld-api.md §11.1 ladder + §11.5 GET next item{};
             backend/practice/engine.py ItemStep + _item_from_queue;
             backend/api/practice.py _step_to_api (currently drops instructions);
             content/concepts/cards/gram.verb.sv_agreement.yaml sva_error_1
Workflow:    coach-implement; implementer MUST be composer-2.5 (D-10); then coach-verify,
             coach-docs-handoff, coach-commit
Files/components touched:
  backend/practice/engine.py (ItemStep fields for instructions + incorrect_sentence);
  backend/api/practice.py _step_to_api;
  backend/tests/unit/test_practice_api.py and/or test_practice_engine.py;
  docs/10-lld-api.md §11.5 item{} as-built additive fields only;
  mobile/lib/screens/practice_screen.dart; mobile/test/practice_screen_test.dart;
  frontend/src/components/PracticeScreen.tsx; frontend/src/api/types.ts;
  frontend/src/components/PracticeScreen.test.tsx;
  content/concepts/cards/*.yaml error_spot items: add hint (and instructions if missing)
  that pass G4 (answer not a substring of hint/instructions/prompt)
Out of scope: Showing item hint on first view (ladder + G4); Host/Origin/auth; Talk;
             OpenAPI regen unless snapshot tests fail — then update snapshot + keep additive JSON
Steps:
  Owner: after MCQ, only “Find the agreement mistake.” with no sentence; hint missing too.
  Cause: error_spot payload has incorrect_sentence; ItemStep/API send only prompt/choices/spoken.
  instructions exists on ItemStep but _step_to_api drops it. error_spot seeds often have no hint
  so rung-2 feedback is empty.
  1. GET next item includes instructions when set; incorrect_sentence when set (error_spot).
     Never correct_sentence, accepted_answers, keyed, hint on the step.
  2. Flutter + web: prompt, then the sentence as a quote, then instructions, then choices/field.
     Do not put hint on the first view.
  3. Retry: existing feedback card; if kind is hint, text must be non-empty when the item has hint.
     Add G4-safe hints on error_spot seeds that lack them (all eight P2 cards).
  4. Tests: pytest next-step JSON for error_spot has the incorrect sentence, not the correction;
     Flutter widget shows the sentence + instructions; Vitest same. Content validate / G4 tests.
Verify:      uv run pytest backend/tests/unit/test_practice_api.py backend/tests/unit/test_practice_engine.py backend/tests/unit/test_item_guards.py -q;
             uv run ruff check on touched backend files;
             cd mobile && /home/ahmed-asif/develop/flutter/bin/flutter test test/practice_screen_test.dart;
             cd frontend && pnpm test -- PracticeScreen
Depends on:  T-116        Risks: G4 fail if hint contains the accepted answer
```

### Brief — T-118 Transform stimulus + retry Submit
```
T-118 Practice transform sentence + retry submit
What:        Transform items that say “rewrite this line” show the source sentence.
             After a wrong try, the learner can submit the next (correct) answer without
             the screen wiping and ignoring that first good attempt.
Requirements: FR-051, NFR-014          Decisions/ADRs: D-10, D-12, G3, G4
Docs to read: docs/10-lld-api.md §11.5 item{incorrect_sentence?};
             content/concepts/cards/gram.verb.sv_agreement.yaml sva_transform_2;
             mobile/lib/screens/practice_screen.dart _item + _clearItemForRetry + _submitItem;
             backend/practice/engine.py _item_step (resets try_no) + get_step
Workflow:    coach-implement; implementer MUST be composer-2.5 (D-10); then coach-verify,
             coach-docs-handoff, coach-commit
Files/components touched:
  content/concepts/cards/*.yaml transform seeds that imply a hidden line:
    add incorrect_sentence + matching error_category (G3). G4-safe. Keep accepted_answers.
    sva_transform_2: incorrect_sentence "She teach math at the community center."
    sva_transform_1 and other “this line / fix this / rewrite without the wrong …”
    transforms: add a one-edit source that matches the accepted answer.
  backend/practice/engine.py: GET next must not reset active.try_no when the same item
    is still active; still send incorrect_sentence for transform as well as error_spot.
  mobile/lib/screens/practice_screen.dart + test/practice_screen_test.dart:
    keep Submit visible on retry; Try again must not be the only primary action and
    must not clear an already-typed answer that the user then cannot submit.
    Quote the source sentence in a labelled card (Fix this sentence).
  frontend PracticeScreen: labelled quote if not already; keep Submit on retry (already kept).
  pytest for GET next transform includes incorrect_sentence, not accepted_answers;
    GET next after a wrong try still has try ladder (try_no not reset to 1).
Out of scope: Host/Origin/auth; OpenAPI regen unless snapshot fails; new exercise types;
             marking cards reviewed_by_owner; changing scoring/normalisation rules
Steps:
  Owner: sva_transform_2 shows “Fix agreement only in this line about she” +
  “Rewrite the sentence correctly” with no sentence. After 2–3 wrongs, first correct
  clears the field and does not advance; second correct works.
  Cause: transform seeds have no incorrect_sentence (T-117 only filled error_spot).
  Flutter hides Submit when next=retry and Try again calls _clearItemForRetry.
  get_step/_item_step always writes active.try_no=1, so a refresh after retry
  treats the next submit as try 1 and can wipe UI via _loadRun if next=advance.
  1. Content: source sentence on those transforms; G3 error_category; G4 no leak.
  2. Engine: preserve try_no on GET next for the same item_id.
  3. Flutter: Submit stays on retry; quote labelled. Optional Clear does not replace Submit.
  4. Tests as Verify.
Verify:      uv run pytest backend/tests/unit/test_practice_api.py backend/tests/unit/test_practice_engine.py backend/tests/unit/test_item_guards.py -q;
             uv run ruff check on touched backend files;
             cd mobile && /home/ahmed-asif/develop/flutter/bin/flutter test test/practice_screen_test.dart;
             cd frontend && pnpm test -- PracticeScreen
Depends on:  T-117        Risks: G3/G4 fail; over-resetting try_no still required when the item actually changes
```

### Brief — T-119 Strip any Cursor co-author email
```
T-119 GitHub attribution: no cursoragent@cursor.com on new commits
What:        New commits are attributed only to Ahmed Asif / GitHub ahmedasif11.
             The commit-msg hook drops every Co-authored-by whose email is
             cursoragent@cursor.com, not only the old display name "Cursor".
             Skills/rules already say agents must not add that trailer.
Requirements: —          Decisions/ADRs: D-12, D-10
Docs to read: .cursor/rules/git-workflow.mdc; scripts/git-hooks/commit-msg;
             .cursor/skills/coach-commit/SKILL.md (attribution section; do not rewrite it)
Workflow:    coach-implement; implementer MUST be composer-2.5 (D-10); then
             coach-verify. Parent session owns docs/skills/TASKS/HANDOFF.
Files/components touched:
  scripts/git-hooks/commit-msg — strip Co-authored-by lines whose email is
    cursoragent@cursor.com (case-insensitive), any display name
    (Cursor, Cursor Agent, Grok Build, Composer, …). Leave other trailers.
  tests for the hook (new small pytest or shell test next to existing privacy tests
    if a natural home exists; otherwise a scripted dry-run in the verify step only)
Out of scope: Rewriting, rebasing, or force-pushing history. Commits already on
  GitHub keep old trailers until the owner asks for a rewrite. Changing
  git user.name/email. Uninstalling the Cursor GitHub App. Product code.
  Editing .cursor/skills or git-workflow.mdc (parent session owns those).
Verify:      Dry-run the hook on a temp message file:
             1) `Co-authored-by: Cursor <cursoragent@cursor.com>` is removed
             2) `Co-authored-by: Grok Build <cursoragent@cursor.com>` is removed
             3) `Co-authored-by: Cursor Agent <cursoragent@cursor.com>` is removed
             4) a different Co-authored-by (other email) is unchanged
             5) mixed file keeps the other trailer only
             `python3 scripts/docs_check.py` not required (no doc edits).
             Do not commit; parent session commits with coach-commit.
Depends on:  T-064        Risks: stripping every Co-authored-by; rewriting history
```

### Brief — T-120 Typed spoken submit (ASR-B up)
```
T-120 Typed spoken practice submit
What:        JSON {item_id, answer} on speak_guided / speak_free scores even when
             asr_b_available() is true. 409 only if both audio and text are missing.
Requirements: FR-052          Decisions/ADRs: D-24, ADR-024
Docs to read: DECISIONS D-24; docs/10 §11.3; docs/08 §5 D-24 paragraph;
             backend/practice/engine.py submit_attempt ~578; _submit_spoken_text_fallback;
             evaluator.score_spoken_transcripts; test_practice_spoken.py
Workflow:    coach-implement; implementer composer-2.5 (D-10); then tests; parent commits
Files:       backend/practice/engine.py, backend/practice/evaluator.py (if needed),
             backend/tests/unit/test_practice_spoken.py,
             frontend/src/components/PracticeScreen.tsx (copy only if it still implies mic-only),
             mobile/lib/screens/practice_screen.dart (same), matching tests
Out of scope: Hints (T-121); personal items (T-122); LLM generate (T-123); Host/Origin/auth
Verify:
  1. Pytest: speak_guided typed JSON while a fake ASR-B handle is set →  not 409;
     uses score_spoken_transcripts on the pasted string; speak_free typed → not_attempted
     and no observation; empty answer + no file → 409.
  2. Keep existing ASR-B-down fallback tests.
  3. uv run ruff check on touched py files.
  4. Do not commit; parent session commits (D-12).
Depends on:  T-118        Risks: speak_free typed accidentally writing S1 observations
```

### Brief — T-121 Speak-guided hints
```
T-121 Speak-guided form clues and item hints
What:        First wrong on speak_guided is a form clue for THIS item, not a new
             speaking prompt. Second wrong uses a non-empty G4-safe item hint.
             Empty hint is never rendered.
Requirements: FR-053          Decisions/ADRs: doc 05 §5
Docs to read: docs/05 §5; docs/10 §11.1 ladder; engine.py _wrong_feedback;
             content/concepts/cards/*.yaml ladder.prompt.speak_guided; T-117 G4
Workflow:    coach-implement; implementer composer-2.5; content YAML + engine + UI hide empty
Files:       backend/practice/engine.py (_wrong_feedback),
             content/concepts/cards/*.yaml (speak_guided hint + ladder.prompt.speak_guided
             as form clues; speak_free ladder stays generic),
             mobile/lib/screens/practice_screen.dart (hide empty Hint card),
             frontend/src/components/PracticeScreen.tsx (already hides empty; add test),
             tests: test_practice_engine.py, test_item_guards.py, practice_screen tests
Out of scope: GET next leaking hints; speak_free form hints; LLM generate; Host/Origin
Verify:
  1. G4: scripts/validate_content or existing pytest guards on all eight P2 cards.
  2. Engine: second fail on speak_guided with hint → kind hint, non-empty text;
     missing hint → kind hint or prompt with form clue, never text "".
  3. Flutter widget: empty feedback.text does not show Hint chrome.
  4. ruff + flutter test practice_screen + frontend PracticeScreen vitest slice.
  5. Do not commit; parent commits.
Depends on:  T-120        Risks: G4 fail if hint contains accepted answer
```

### Brief — T-122 Personal error-spot on HTTP create_run
```
T-122 Wire personal items into production create_run
What:        POST /practice/runs builds personal error-spot items from
             source_observation_id (and 10b-passed confirmed observations for the
             concept) and passes them into build_controlled_queue. YAML-only queues
             remain when none exist.
Requirements: FR-056          Decisions/ADRs: D-25, T-073 stage 10b
Docs to read: docs/10 §11.2; backend/api/practice.py create_run; items.py
             build_controlled_queue; analysis/review.py personal_item; engine create_run
Workflow:    coach-implement; implementer composer-2.5
Files:       backend/api/practice.py, backend/practice/engine.py, backend/practice/items.py,
             backend/tests/unit/test_practice_engine.py and/or practice API tests
Out of scope: LLM generate (T-123); typed speak (T-120); Host/Origin
Verify:
  1. Pytest: create_run with a 10b-ok observation → first controlled item source
     personal_error, prompt/incorrect from the quote; no observation → curated only.
  2. Cross-user: another user's observation_id → 404, not mixed in.
  3. ruff. Do not commit; parent commits.
Depends on:  T-073        Risks: leaking another user's quotes
```

### Brief — T-123 LLM propose unique practice items
```
T-123 Unique generated practice items at create_run
What:        After personal items, one analysis_llm structured propose (ADR-034)
             fills remaining controlled/guided/transfer slots. Guards G1–G5; unique
             vs last 5 runs' served_hashes. Timeout/invalid → seeds. No LLM on submit.
Requirements: FR-086, FR-056          Decisions/ADRs: D-25, ADR-034, ADR-004, ADR-002
Docs to read: ADR-034; docs/10 §11.2; docs/08 ADR-034 paragraph; docs/05 §7;
             content/prompts (add practice_propose.v1); backend/practice/items.py
Workflow:    coach-implement; implementer composer-2.5; tests use a fake LLM (no live Ollama
             required). Live Ollama optional smoke only if already running.
Files:       backend/practice/propose.py (new), engine.py create_run, items.py merge order,
             content/prompts/practice_propose.yaml (or .md) versioned,
             tests with recorded/fake JSON; do not persist generated items as mastery
             if card reviewed_by_owner is false (existing rule)
Out of scope: Per-attempt LLM feedback; new DB table; changing G1–G5 definitions;
             Host/Origin; loading analysis_llm during Talk
Verify:
  1. Fake LLM returns valid items → queue contains source generated, hashes logged;
     second run with same propose output drops duplicates and uses seeds.
  2. Fake LLM timeout / invalid JSON / G4 leak → curated seeds, run still created.
  3. G2/G3: at most 2 fake corrector calls; extra proposed error_spot dropped.
  4. speak_free generated prompt must not contain the target form name (assert).
  5. Static: learner/ not imported from propose for writes; observations only via
     record_item_outcome as today.
  6. ruff + pytest slice. Do not commit; parent commits.
Depends on:  T-121, T-122        Risks: 4B invents rules (mitigate: card facts only in prompt + G4);
             create_run latency; RAM if analysis_llm loads beside ASR-B (propose before guided)
```

### Brief — T-124 Guided talk backend
```
T-124 Guided talk session mode and live grammar correction
What:        Add session.mode guided_talk. After each learner turn, one temp-0 GEC corrector
             + code diff; if edits, WS correction + TTS "Try: {corrected}." then the existing
             conversation reply. Default Talk unchanged. No live observations.
Requirements: FR-087, FR-023, FR-025, FR-030          Decisions/ADRs: D-26, ADR-035, ADR-002, ADR-004, ADR-009
Docs to read: docs/10 §12.8; docs/08 §2.4; docs/05 §10 guided talk; DECISIONS ADR-035
Workflow:    coach-implement; implementer MUST be composer-2.5 (D-10)
Files/components touched:
  backend/api/schemas.py (Literal mode)
  backend/api/rest.py (create validation: no scenario/timed fields)
  backend/voice/events.py CorrectionEvent
  backend/api/ws.py (pass through emit)
  backend/conversation/engine.py (mode branch; live corrector on held LLM)
  backend/conversation/live_gec.py (new: split, one chat JSON, derive_edits_for_correction)
  backend/planner/planner.py (count guided_talk with conversation minutes)
  backend/tests/unit/test_guided_talk.py (new)
  contracts/openapi.v1.json, contracts/ws.v1.json, contracts/ws.v1.md
  clients/ts, clients/dart via scripts/gen_api_clients.py
Out of scope: Flutter/web UI (T-125); FR-027; changing conv.v2 for conversation mode;
             acquire analysis_llm; writing observations; Host/Origin/auth
Must do:
  1. Tests first with a fake LLM: (a) corrected != original and non-style edits → one
     correction event then coach; (b) unchanged / style-only → no correction; (c) timeout
     / invalid JSON → no correction, still coach; (d) mode conversation never calls
     corrector; (e) POST guided_talk 201; with scenario_id or prompt_id → 422.
  2. live_gec uses gec.yaml Stage A + parse_corrector_response + derive_edits_for_correction.
     4 s timeout. Template TTS exactly "Try: {corrected}."
  3. Correction JSON turn = learner turn idx. Do not insert a coach DB row for it.
  4. End session still enqueues analyze_session (same as conversation).
  5. OpenAPI dump: json.dumps(app.openapi(), indent=2, sort_keys=True)+newline;
     python scripts/gen_api_clients.py; do not hand-edit clients.
  6. WS snapshot lists t: correction. Unknown t still ignored by old clients conceptually.
Verify:
  uv run pytest -q backend/tests/unit/test_guided_talk.py backend/tests/unit/test_conversation_engine.py
    backend/tests/unit/test_api_v1.py::test_openapi_snapshot_matches_app
    backend/tests/unit/test_api_v1.py::test_generated_clients_match_openapi
    backend/tests/unit/test_api_v1.py::test_ws_contract_snapshot_exists
  uv run ruff check on touched files
  conversation mode tests still pass
Depends on:  D-26        Risks: extra latency; double-acquire LLM; leaking teaching into history
```

### Brief — T-125 Guided talk clients
```
T-125 Guided talk launch and correction UI
What:        Flutter Talk launch gains Coach me beside Timed talk. Web /talk/?mode=guided_talk
             same. Show You said / Try this on correction frames; play correction audio then
             coach audio. Start talking stays mode conversation.
Requirements: FR-087, NFR-014          Decisions/ADRs: D-26, ADR-035
Docs to read: docs/06 J13; docs/10 §12.8; mobile/lib/screens/talk_screen.dart; frontend TalkScreen
Workflow:    coach-implement; implementer MUST be composer-2.5 (D-10)
Files:       mobile/lib/screens/talk_screen.dart, talk/talk_session.dart, api_client, tests;
             frontend/src/components/TalkScreen.tsx + tests; SessionActivePrompt if mode copy
Out of scope: backend; scenarios; timed talk behaviour; FR-027 copy
Must do:
  POST sessions mode guided_talk. Widget + Vitest: launch option exists; conversation create
  body still mode conversation; correction frame renders original+corrected; unknown frames
  do not crash.
Verify:      flutter test (talk_screen + talk_session); cd frontend && pnpm test TalkScreen;
             pnpm typecheck
Depends on:  T-124        Risks: audio seq collision with coach turn; 409 sheet copy
```

### Brief — T-126 Mastery + lexicon after Finish
```
T-126 Finish analysis updates mastery and lexicon; You/Words refresh
What:        After Talk Finish analysis, Learner Model recomputes mastery and proposes
             lexicon items for the session user. You → Mastery and You → Words show
             that data (reload on tab; Keep/Skip on Review candidates).
Requirements: FR-042, FR-058, FR-070, NFR-014
Decisions/ADRs: ADR-002, ADR-026
Docs to read: docs/07 B (recompute after persist); docs/08 §4.2–4.3; docs/10 §11.5;
             persist.py, vocab.py, planner.list_mastery, mobile progress/words/review
Workflow:    coach-implement; implementer MUST be composer-2.5 (D-10)
Files:       backend/analysis/persist.py, vocab.py, jobs/analyze.py, main.py (planner
             on AnalyzeDeps optional); tests persist/vocab; Flutter console_scaffold,
             progress_screen, words_screen, review_screen + tests; web ReviewScreen
             Keep/Skip if missing; docs 08/10 as-built + HANDOFF
Out of scope: new APIs; changing fold numbers; FR-027; live mastery during Talk
Must do:
  1. run_persist_stage: after observations, if session.user_id set, learner.recompute
     on concept_ids from this session's observations (both insert and idempotent
     resume paths). Return mastery_changes count. Tests: confirmed finding →
     MasteryState not all unassessed; second persist does not duplicate.
  2. After stage 10, planner.mark_stale(user_id) when planner is injected. Add
     optional AnalyzeDeps.planner: PlannerService | None = None so existing
     positional-safe tests keep compiling; wire app.state.planner in main.py
     and worker.py.
  3. run_vocab_stage: CEFR compare uses learner_level_for_user (self_level or
     level_estimate). If both null, treat as B1 for candidate selection only
     (do not write profile). Keep select_lexicon_candidates(None) behaviour for
     unit tests of that function. Test: profile with only level_estimate still
     yields above_level; unset both still proposes Zipf/B1-relative words.
  4. Flutter: ConsoleScaffold reloads ProgressScreen when You is selected
     (IndexedStack currently freezes initState). Words empty copy explains
     Finish → analysis → Proposed. Parse lexicon id as num. Review Words to
     keep: Keep/Skip using candidate id (API already has it).
  5. Web Review: Keep/Skip on Word candidates (not only a link to /words/).
Verify:      uv run pytest on persist/vocab/planner slices + ruff; flutter test
             progress_screen words_screen review_screen; frontend ReviewScreen
             + WordsScreen tests; python3 scripts/docs_check.py
Depends on:  T-069, T-090, T-098
Risks:       recompute cost on large observation sets; B1 default if owner
             wanted no above-level until Settings level is set
```

### Brief — T-127 Premium Coach me (guided talk) + review/lexicon fixes
```
T-127 Premium Coach me: articulated correction, beat, praise; idempotent keep/skip;
      review candidate re-filter; Flutter New-talk reset
What:        Make guided_talk (Coach me) a polished premium flow and fix three bugs the
             owner hit: (1) correction not spoken clearly; (2) kept/skipped words linger
             in Review and re-selecting errors; (3) Talk tab stuck on "Open review";
             (4) coach reply jumps in immediately after the correction.
Requirements: FR-087, NFR-014        Decisions/ADRs: ADR-036 (extends ADR-035), D-26,
             ADR-002, ADR-004, ADR-009
Docs to read: DECISIONS ADR-035/ADR-036; docs/08 §2.4; docs/10 §12.1 + §12.8;
             backend/conversation/{engine,live_gec}.py; backend/analysis/grammar.py
             (derive_edits_for_correction, DiffEdit in gec_diff.py); backend/core/config.py
             (ConversationSettings); backend/voice/events.py; backend/learner/service.py
             (keep_lexicon/skip_lexicon); backend/api/rest.py (_get_review_sync);
             backend/analysis/review.py (lexicon_candidates); mobile/lib/talk/talk_session.dart;
             mobile/lib/screens/{talk_screen,review_screen}.dart;
             frontend/src/components/{TalkScreen,ReviewScreen}.tsx
Workflow:    coach-implement; implementer MUST be composer-2.5 (D-10)
Files:       backend/core/config.py, backend/voice/events.py, backend/conversation/live_gec.py,
             backend/conversation/engine.py, backend/learner/service.py, backend/api/rest.py,
             (config/app.yaml only if adding overrides — not required); backend tests under
             backend/tests/unit/ (new guided-talk UX + lexicon idempotency + review filter);
             contracts/ + clients/ regen if WS/OpenAPI snapshot tests fail;
             mobile/lib/talk/talk_session.dart, mobile/lib/screens/talk_screen.dart,
             mobile/lib/screens/review_screen.dart + mobile/test/* ;
             frontend/src/components/TalkScreen.tsx (+ ReviewScreen.tsx if needed) + *.test.tsx
Out of scope: conversation (default Talk) behaviour; writing observations from live GEC
             (ADR-002); FR-027 naturalness; 3-sample vote / type classifier on live path;
             new DB tables or migrations; changing the 4 s corrector timeout.

Must do (backend):
  1. config.py: add `class GuidedTalkSettings(BaseModel)` with:
        correction_tts_speed: float = 0.9 (gt 0)
        lead_in: str = "Here's a clearer way to say that."
        pause_ms: int = 700 (ge 0)
        praise_every: int = 3 (ge 0; 0 disables praise)
        praises: list[str] = ["Nicely said.", "That sounded natural.", "Clear and correct — good."]
     Add `guided_talk: GuidedTalkSettings = Field(default_factory=GuidedTalkSettings)` to
     ConversationSettings. No app.yaml change required (defaults apply).
  2. events.py: CorrectionEvent gains `note: str | None = None` (backward compatible).
  3. live_gec.py: LiveCorrection gains `note: str | None`. Add a deterministic
     `build_correction_note(edits: list[DiffEdit]) -> str | None`: first ≤2 non-style edits →
     op "replace" & both texts: `“{original}” → “{replacement}”`; "insert": `add “{replacement}”`;
     "delete": `remove “{original}”`; join with "; "; None if empty. No LLM call. Set note in
     try_live_correction (edits already computed). Also add
     `assess_live_turn(...) -> LiveTurnAssessment` with fields `sentence: str | None`,
     `correction: LiveCorrection | None`, `status: Literal["no_sentence","error","clean","correction"]`:
     no qualifying sentence→no_sentence; corrector None (timeout/invalid)→error; corrected==sentence
     or no edits→clean; else→correction. Keep try_live_correction working (reuse internally) so
     existing T-124 tests still pass.
  4. engine.py _maybe_guided_correction: use assess_live_turn. On "correction": emit
     CorrectionEvent(turn, original, corrected, note); speak lead_in at normal tts_speed, then the
     corrected sentence at correction_tts_speed (add an optional `speed: float | None` arg to
     _speak_text defaulting to self._conv.tts_speed), then `await asyncio.sleep(pause_ms/1000)`
     before returning so the reply follows after a beat. On "clean": increment a clean-turn counter;
     when praise_every>0 and counter % praise_every == 0, speak one praise (rotate through list by
     counter). On "no_sentence"/"error": do nothing (never praise). All TTS fail-closed as today.
  5. service.py keep_lexicon/skip_lexicon: make idempotent — if row.status != "proposed", return the
     row unchanged (no Conflict, no event, no skip_count bump). Keep NotFound for missing/other-user.
  6. rest.py _get_review_sync: after loading stored content, if it has a non-empty
     "lexicon_candidates" list, query the current status of those LexiconItem ids for this user in
     the same db session and keep only ids still == "proposed"; drop the key if the result is empty.
     Leave all other content untouched.

Must do (Flutter):
  7. talk_session.dart: CaptionLine gains `note`; parse `note` from the correction frame.
  8. talk_screen.dart: correction caption shows the note under "Try this" (muted). In _buildEnded,
     add a "New talk" action (works in both reviewReady and analysing states) that detaches+disposes
     the session and resets to the launch screen (_session=null, _startAsGuidedTalk/_startAsTimedTalk/
     _launchTimedSetup/_micPermissionDenied/_typedInputOpen reset; cancel timed timers). Keep
     "Open review" when reviewReady.
  9. review_screen.dart: no behavioural bug left after backend fixes; keep local dismiss. (Optional)
     show a brief confirmation on keep/skip.

Must do (web, mirror, keep minimal):
 10. TalkScreen.tsx: CaptionLine gains note?; parse and display it under "Try this:". ReviewScreen.tsx
     needs no change beyond relying on the backend fixes.

Verify:
  - uv run pytest -q  (all green; add tests: note rendering for replace/insert/delete; assess_live_turn
    statuses; engine speaks lead_in+slow corrected+beat on correction and praise on every 3rd clean turn
    using fake LLM/TTS; keep/skip idempotent returns row not 409; _get_review_sync drops a kept candidate)
  - uv run ruff check .
  - cd frontend && pnpm typecheck && pnpm test && pnpm build
  - cd mobile && flutter test
  - python3 scripts/docs_check.py
  - Regenerate contracts/clients and update WS/OpenAPI snapshot tests if the optional `note` field
    breaks them; do not change existing frame shapes otherwise.
Depends on:  T-124, T-125, T-126
Risks:       added correction TTS raises first-reply latency in guided_talk (bounded by the ADR-035
             8 s bar; lead-in + one slow sentence + 0.7 s beat); praise cadence feeling repetitive
             (rotates, every 3rd clean turn, config-tunable); WS snapshot churn from the new field.
```

### Brief — T-128 Guided talk live correction reliability + explanations
```
T-128 Guided talk: prewarm before corrector, timeout, multi-sentence scan, curated explanations
What:        Fix Coach me missing corrections on cold local LLM; scan more than the first sentence;
             show a brief curated “why” under the diff note.
Requirements: FR-087                    Decisions/ADRs: ADR-037, D-26, ADR-035/036, ADR-007
Docs to read: docs/08 §2.4; docs/10 §12.8; backend/conversation/{engine,live_gec}.py;
             backend/analysis/grammar.py; content/prompts/guided_explanations.yaml (new)
Workflow:    coach-implement → coach-verify → coach-docs-handoff → coach-commit (D-10 composer)
Files:       backend/core/config.py, backend/conversation/engine.py, backend/conversation/live_gec.py,
             backend/voice/events.py, content/prompts/guided_explanations.yaml,
             contracts/ws.v1.{json,md}, frontend TalkScreen*, mobile talk_*,
             backend/tests/unit/test_guided_talk.py
Out of scope: conversation mode; multiple corrections per turn; live observations; new deps.

Verify:      uv run pytest -q; ruff; frontend pnpm typecheck/test/build; flutter test; docs_check.
Depends on:  T-127
Risks:       extra classifier call adds latency on error turns; still bounded by corrector_timeout_s.
```







