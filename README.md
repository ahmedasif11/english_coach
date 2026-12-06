# English Coach

Offline, local English coach: voice-first practice with models and speech running on your machine.

Personal data (recordings, learner state) stays in `~/.local/share/english_coach/`, not in this repo. The learner database runs in local PostgreSQL (see below); legacy `app.sqlite` in the data dir is not used or migrated.

## Database (PostgreSQL)

Local-offline stores learner state in PostgreSQL 16 on loopback. `./scripts/run` starts the `english-coach-pg` container when Docker is available (same command below). To start the database manually (Docker; data persists in the container volume):

```bash
docker run -d --name english-coach-pg --restart unless-stopped -e POSTGRES_USER=coach -e POSTGRES_PASSWORD=coach -e POSTGRES_DB=english_coach -p 127.0.0.1:5433:5432 postgres:16
```

If Docker Desktop’s context is selected but the engine is not running, prefix with `DOCKER_CONTEXT=default`.

Port **5433** avoids clashing with a system PostgreSQL that may already listen on **5432** (do not change the system service).

Connection URL (optional override): `ENGLISH_COACH_DATABASE_URL`. Default:

`postgresql+psycopg://coach:coach@127.0.0.1:5433/english_coach`

**pgAdmin** (or any client): host `127.0.0.1`, port `5433`, maintenance database `english_coach`, username `coach`, password `coach`. No pgAdmin container is used for this project.

Audio, exports, and downloaded speech models remain under `~/.local/share/english_coach/` as before.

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
