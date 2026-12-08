# HANDOFF

> **Updated:** 2026-12-08 · **Phase:** P1 (owner exit open) + **PL Platform** (D-14, in progress) · **P0 exit:** D-13 · **T-054:** done (`2ba98ca`, `049989e`)

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14, phase PL) serves web + Flutter Android with per-role providers (local or paid API). **Learner Model** (evidence → mastery) is the only state writer. **Conversation** (no live correction) + **Practice** (P2). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js static export (D-11/ADR-014) + Flutter Android (`mobile/`). Personal data in `~/.local/share/english_coach/` only. HW: i5-11320H, 14 GB RAM, CPU.

## Where we are
**T-054 done** (`2ba98ca`, `049989e`): Android app talks to a hosted API base (`--dart-define=API_BASE`, no trailing slash). Sign-in is a pasted ID token. Talk uses PCM (`record` in, `flutter_pcm_sound` out), one resume on the session `ws_url`. Review and account delete (type `DELETE`) are in the app. `flutter test` **14** passed `[M]`. No device or emulator run.

Session 18 (2026-11-24, offline **owner-stated**): first-audio p50 **5114 ms** `[M]` (n=17). Job 7 **579 s**. Numbers: `evals/reports/t034-session18-2026-11-24.md`.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` **T-055** → 4. D-14, D-17, ADR-017 → 5. `docs/deploy.md`, `contracts/ws.v1.md`.

## Decisions that matter now
- **D-14:** `local-offline` must stay free, local, and loopback. D-15, D-16, D-17 accepted. **D-18:** local Postgres.
- **D-10:** application code is written by a Cursor Composer model.
- **T-054:** tokens stay in memory. No Google SDK. Do not disable TLS checks. Capture `record`, playback `flutter_pcm_sound`. Generator writes both `clients/dart/api_v1.dart` and `clients/dart/lib/api_v1.dart`.
- **T-058:** app role is created only on an empty hosted Postgres volume. Backup targets port **5434** only. Passphrase is `ENGLISH_COACH_BACKUP_PASSPHRASE` and is never committed.
- **T-034:** the 20-flag week and delete-all are still open. **D-13:** no pronunciation stage 9 in P1.

## Gotchas
- **DB (D-18):** `english-coach-pg` on `127.0.0.1:5433`. Hosted Compose uses **5434**.
- The app image must contain `evals/gec_taxonomy.json`. Speech and pron groups stay out of the image.
- `backend/app/` is stale. Edit `backend/` only. Do not commit `deploy/env`, backup files, or `mobile/build/`.
- Do not log blob secrets, auth tokens, or the backup passphrase.
- Flutter is at `/home/ahmed-asif/develop/flutter/bin/flutter`. Empty `API_BASE` shows an error; the app does not call loopback.

## Immediate next steps
1. **T-055** PL exit verify (evals per provider set, mobile latency, isolation review, load test, Play Store checklist).
2. Owner: rate 20 confirmed flags over the week (valid / not / ASR).
