# 11 — Security & Privacy

> **Status:** Draft v0.1 (2026-12-10: ADR-024 temp audio accepted; ADR-023 Gemini postponed). **Summary:** Highly personal data (your voice, mistakes, personal facts) stays on your machine. The attack surface is a loopback web server and downloaded model files. Rules below are testable (see doc 12).

## 1. Assets & threats
| Asset | Threat | Control |
|---|---|---|
| Voice recordings, transcripts, personal facts | Exfiltration by app bug/dependency; other local users; malicious web page | Loopback bind; Host/Origin checks; files `0600`, dir `0700`; no outbound network; dependency pinning |
| Local API reachable from a website (CSRF / DNS rebinding) | Malicious site calls `localhost` API/WebSocket | Bind `127.0.0.1`; reject unexpected `Host`; strict `Origin` allow-list for REST+WS; no CORS wildcard; per-launch random token in UI bootstrap, required on REST/WS |
| Model files | Tampered/untrusted weights (pickle RCE) | Pinned versions + SHA-256 in registry; prefer safetensors/ONNX/GGUF; never `torch.load` untrusted pickles; downloads only via `bootstrap` over HTTPS |
| Dependencies | Supply chain | Lockfiles (`uv.lock`, `package-lock.json`); minimal deps; `pip-audit`/`npm audit` in verify checklist |
| Repo / Cursor context | Personal data uploaded to cloud via IDE | Data dir **outside repo**; `.gitignore`+`.cursorignore` block audio/db/models; never paste recordings/transcripts into chats; tests use synthetic data |
| Voice clone sample (P5) | Misuse | Own-voice only (consent checkbox); stored locally; never exported by default; no third-party voices |
| Prompt injection | Learner/coach text steering LLM into leaking data | LLM has no tools/network; outputs schema-validated; profile facts passed as data, not instructions |

## 2. Privacy rules
1. **No telemetry, no analytics, no update pings**. Runtime egress = 0 (NFR-001); only `127.0.0.1` (Ollama, app).
2. **Retention controls** (ADR-024, accepted): learner audio is a temp file deleted when its analysis job ends or its practice attempt is scored, with a 24 h `[E]` sweep as backstop (doc 09 §3). No retention setting remains. One-click per-session delete and delete-all still remove any temp audio. The running app still uses the old 90-day sweep until that task is built.
3. **Export** is `data.json` only; temp audio is not exported.
4. **Minimal collection**: only fields in doc 09; personal facts editable/pinnable/deletable; no inference of sensitive attributes.
5. **At-rest encryption**: rely on OS full-disk encryption (recommended); optional SQLCipher is *not* in MVP (decision pending, low priority).
6. Logs never contain transcripts/audio at INFO level; debug logs opt-in and rotate.
7. **Live vs analysis text (ADR-025):** `turn.text_live` is a derived copy of the learner's words for the conversation; it is exported and deleted with the turn and never feeds observations.
8. **P4 quotes (ADR-027, ADR-028):** lexicon events, scenario goal quotes, timed-talk marker quotes, and the weekly summary are personal, scoped by `user_id`, included in `data.json`, and removed by delete-all and delete-my-account. They are not observations. Word-list files under `resources/cefrj/` are not personal.

## 3. Development-time vs runtime boundary
Runtime app = fully local. **Development uses Cursor (cloud models)** for authoring code/content — a separate concern from the offline runtime. To protect privacy: only synthetic or consented samples in evals committed to git; real recordings stay in the data dir (ignored). Decision D-07 asks the owner to confirm this boundary.

## 4. Secure-by-default checklist (verify in P1 and each release)
- [x] Server bound to loopback; fails to start if configured otherwise without explicit flag. *(T-032 `[M]`: non-loopback YAML raises `ConfigError`; `run()` passes a loopback host to uvicorn. No LAN bypass flag exists.)*
- [ ] WS/REST reject bad `Host`/`Origin`; token required.
- [ ] Network-namespace test passes (no egress) with all features exercised.
- [ ] No `pickle`/`torch.load` on untrusted data; model SHA-256 verified at load.
- [ ] Data dir permissions correct; repo contains no `*.wav|*.sqlite`.
- [ ] Database host is loopback-only (`ENGLISH_COACH_DATABASE_URL`; dev password local-only per README).
- [ ] Prompts treat user text as data; outputs validated.
- [ ] Export & delete-all tested.
- [ ] (ADR-024) After an analysis job ends, no learner WAV remains in the data dir or bucket for that session; delete-all removes `tmp/audio/`.

## 5. Out of scope
Multi-user auth, remote access, TLS (loopback only), formal threat-model audit. If the owner later wants LAN access (e.g. GPU box), a new ADR must add TLS + auth first. **Update 2026-12-06:** remote access is now in scope for the `hosted` profile only (D-14); see §6.

## 6. `hosted` profile (PL, D-14)
| Asset | Threat | Control |
|---|---|---|
| Accounts and sessions | Token theft, guessed IDs (IDOR) | TLS only; short-lived access tokens + refresh rotation (D-17); WS ticket ≤ 60 s; every query scoped by `user_id` (ADR-018); isolation tests |
| Learner audio/transcripts sent to paid providers | Vendor retention or training use | Per-user consent before any paid provider sees audio or text; record vendor data terms per provider `[V]`; local providers stay selectable |
| API keys | Leak via repo, logs, clients | Env/secret store only; never in YAML, responses or client builds; key rotation runbook |
| Paid-provider spend | Abuse runs up cost | Rate limits, session caps, quotas, usage metering, spend alert (NFR-018) |
| Stored data | Server breach | Encrypted disk/DB at rest, object storage private with signed URLs, backups encrypted, least-privilege DB user |
| Web origin | CSRF / cross-origin calls | Bearer tokens (no cookies) or SameSite cookies + CSRF token; CORS allow-list of the web origin only |
| Operator logs | Personal data in logs | Structured logs without transcripts/audio; request IDs only; retention limit |
Play Store: privacy policy URL, Data safety form, in-app and web account deletion, microphone permission rationale `[V]`.

**Object storage (T-051, 2026-12-07):** hosted audio leaves the data dir only when `ENGLISH_COACH_BLOB_ENDPOINT`, the bucket, and both keys are set. Keys stay in the environment, not in YAML. Playback is a 120 s presigned GET. The blob host is added to the hosted socket-guard allow-list. `local-offline` never uses the bucket and refuses a non-loopback blob host. With no endpoint, hosted playback stays the HMAC `/file` URL (T-049).

**Egress (T-042, 2026-12-07):** the socket guard’s extra hosts are non-loopback `urlparse.hostname` values from role endpoints and, when set, the blob endpoint. `local-offline` refuses any such host (and `ENGLISH_COACH_LLM_PROVIDER=openai`) with `ConfigError` before the guard installs, then installs with an empty extra list, **except** `www.googleapis.com` when `ENGLISH_COACH_GOOGLE_CLIENT_ID` is set (D-21 JWKS). `hosted` allows those names, plus the OpenAI base host only when that env is `openai`, plus `www.googleapis.com` when a Google client id is set; every other destination still raises `OfflineViolation`. `GET /api/health` reports `profile` and per-role `providers` and no longer returns `offline`. The network-namespace E2E in §4 is still open.

**Sign-in (T-047, 2026-12-07; email/password T-102, D-19; Google wired T-107, D-21; account edit D-22):** The first screen is email and password log in, plus Continue/Sign up with Google when a Google client id is configured. `POST /api/auth/register` and `POST /api/auth/login` (also under `/api/v1/auth/*`) store `user.password_hash` as PBKDF2-HMAC-SHA256 (stdlib; ADR-029) and return the same access and refresh tokens as Google sign-in. `POST /api/auth/google` accepts a Google ID token (iss, aud, exp). Tests use an HMAC seam; production also checks RS256 against Google JWKS (`www.googleapis.com/oauth2/v1/certs`) when `ENGLISH_COACH_GOOGLE_CLIENT_ID` is set. The app then issues its own HMAC access token (15 min `[E]`) and a refresh token stored only as a hash (30 days `[E]`). Presenting a revoked refresh token returns 401 and issues nothing. `POST /api/auth/ws-ticket` returns a ticket that expires in 60 s, carried in the existing `coach.token` subprotocol (T-105: both profiles; `local-offline` requires a valid access bearer, else 401). Personal routes take `user_id` from the bearer; another user's session is 404. CORS origins come from `ENGLISH_COACH_CORS_ORIGINS` on `hosted` (no wildcard); `local-offline` also allows Flutter web on port 8080. In-memory limits: 10 sign-ins per minute per IP and 60 other calls per minute per user `[E]`. `local-offline`: register, login, refresh, and logout work without the launch token; a valid bearer selects that user; otherwise the launch token and `app.state.user_id` apply; `POST /api/auth/google` is served (HMAC then JWKS); GET and PATCH `/api/me` are served (D-22); DELETE `/api/me` and `/api/me/*` stay 404. Email change (`PATCH /me`) and password change (`POST /auth/password`) require the current password on password accounts; Google accounts cannot change email or password in-app. Never log email or password. The WebSocket accepts a ticket as that user, or the launch token as the auto user. `DELETE /api/me` marks the user deleted and revokes refresh tokens; it does not `VACUUM`. Access tokens remain valid until they expire. **Web client (T-052):** `hosted` does not serve the UI or inject a token. The hosted build stores the refresh token in `sessionStorage` (`coach.refresh`), not a cookie. Google Identity Services loads only when `NEXT_PUBLIC_GOOGLE_CLIENT_ID` is set (D-21). `local-offline` still injects the launch token into HTML. **Flutter (T-106, D-20; T-107, D-21):** Android persists `coach.refresh` in `flutter_secure_storage`. Cold start hydrates then `POST /auth/refresh`. Google Sign-In uses `google_sign_in` and `GOOGLE_SERVER_CLIENT_ID` (same web client id as `aud`). Never log tokens.

**Gemini (ADR-023, postponed 2026-12-10; do not implement):** key only in the env var named by `credentials_env`; never in YAML, logs, responses or client builds; sent as a header, not a URL query. Egress adds only `generativelanguage.googleapis.com`. Before any session on a non-loopback conversation provider, the user grants consent for that provider (`PUT /api/v1/me/consent`; stored in `app_setting`); without it `POST /sessions` is 409 `CONSENT_REQUIRED`. Revoking consent blocks new sessions only. What Gemini receives per turn: the brief (profile facts, level, topic), recent history (`text_live`) and the learner's turn text; no audio. Google's data-use terms for the chosen API tier must be recorded before production `[V]`. Recorded-response tests only; no live Google call in CI. `local-offline` never constructs the provider.
**Temp audio in `hosted` (ADR-024):** bucket prefix `tmp/` is private; no presigned GET is issued for learner audio any more; lifecycle rule on `tmp/` as backstop.

**Backups and DB role (T-058):** hosted Postgres backups are operator-run `scripts/backup` dumps of `127.0.0.1:5434` encrypted with `ENGLISH_COACH_BACKUP_PASSPHRASE`; API and worker use the non-superuser `english_coach_app` login while migrate keeps the image superuser URL.
