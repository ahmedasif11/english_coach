# HANDOFF

> **Updated:** 2026-12-19 · **Phase:** PL · **Next:** T-099 (owner) · **T-119 done** · GitHub attribution

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only writer of observations, mastery, and profile memory (ADR-002). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-119 done.** New commits drop every `Co-authored-by` whose email is `cursoragent@cursor.com` (any display name). `coach-commit` and `git-workflow` say GitHub must show **ahmedasif11** only (author `Ahmed Asif <ahmedasif2073@gmail.com>`). T-118 transform + retry submit is still the last product slice.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` (**T-099** brief)

## Decisions that matter now
- **D-12:** auto-commit; GitHub attribution is the owner account only (T-119).
- **D-23 / ADR-033:** pause / continue / abandon; no concurrent sessions.

## Gotchas
- Commits already on GitHub with a Cursor/Grok `Co-authored-by` still list Cursor Agent until the owner asks for a history rewrite + force-push (not done).
- Turn off Cursor’s commit-attribution / co-author setting if it is still on; the hook is the backstop.
- Flutter Chrome must **hot-restart** (`R`) after practice/Talk changes.

## Immediate next steps
1. **T-099** — owner weekly review / P4 exit.
2. Optional: owner-approved rewrite of published git history if GitHub contributors must drop Cursor Agent from old commits.
