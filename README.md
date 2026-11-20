# English Coach

Offline, local English coach: voice-first practice with models and speech running on your machine.

Personal data (recordings, learner state, databases) stays in `~/.local/share/english_coach/`, not in this repo.

## Prerequisites

`./scripts/bootstrap` installs git hooks, `uv`, Python 3.12, syncs the speech and ASR-B Python packages (torch/transformers), and pulls LLM and speech models, then builds the UI. You must already have **Ollama** and **pnpm** installed.

## Quick start

Bootstrap pulls models, so Ollama must already be running. In another terminal, if it is not:

```bash
ollama serve
```

Then:

```bash
./scripts/bootstrap
./scripts/run
```

```bash
./scripts/run
```

Open [http://127.0.0.1:8765/](http://127.0.0.1:8765/).

Preflight only (no server): `./scripts/run --check`