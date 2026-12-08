# 11 — Security & Privacy

> **Status:** Draft v0.1. **Summary:** Highly personal data (your voice, mistakes, personal facts) stays on your machine. The attack surface is a loopback web server and downloaded model files. Rules below are testable (see doc 12).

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
2. **Retention controls**: default audio 90 days; configurable (0 / N / forever); one-click per-session delete; delete-all wipes DB + audio after typed confirmation.
3. **Export** everything as open formats (JSON + audio).
4. **Minimal collection**: only fields in doc 09; personal facts editable/pinnable/deletable; no inference of sensitive attributes.
5. **At-rest encryption**: rely on OS full-disk encryption (recommended); optional SQLCipher is *not* in MVP (decision pending, low priority).
6. Logs never contain transcripts/audio at INFO level; debug logs opt-in and rotate.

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

**Egress (T-042, 2026-12-07):** the socket guard’s extra hosts are non-loopback `urlparse.hostname` values from role endpoints and, when set, the blob endpoint. `local-offline` refuses any such host (and `ENGLISH_COACH_LLM_PROVIDER=openai`) with `ConfigError` before the guard installs, then installs with an empty extra list. `hosted` allows those names, plus the OpenAI base host only when that env is `openai`; every other destination still raises `OfflineViolation`. `GET /api/health` reports `profile` and per-role `providers` and no longer returns `offline`. The network-namespace E2E in §4 is still open.

**Sign-in (T-047, 2026-12-07):** `POST /api/auth/google` accepts a Google-shaped ID token (iss, aud, exp) checked with an injected HMAC key. It does not fetch Google's certificates and does not open a socket. The app then issues its own HMAC access token (15 min `[E]`) and a refresh token stored only as a hash (30 days `[E]`). Presenting a revoked refresh token returns 401 and issues nothing. `POST /api/auth/ws-ticket` returns a ticket that expires in 60 s, carried in the existing `coach.token` subprotocol. Personal routes take `user_id` from the bearer; another user's session is 404. CORS origins come from `ENGLISH_COACH_CORS_ORIGINS` (no wildcard). In-memory limits: 10 sign-ins per minute per IP and 60 other calls per minute per user `[E]`. `local-offline` is unchanged: launch token, loopback Host/Origin, and 404 for `/api/auth/*` and `/api/me`. `DELETE /api/me` marks the user deleted and revokes refresh tokens; it does not `VACUUM`. Access tokens remain valid until they expire. **Web client (T-052):** `hosted` does not serve the UI or inject a token. The hosted build stores the refresh token in `sessionStorage` (`coach.refresh`), not a cookie, and does not load Google's script. `local-offline` still injects the launch token into HTML.

**Backups and DB role (T-058):** hosted Postgres backups are operator-run `scripts/backup` dumps of `127.0.0.1:5434` encrypted with `ENGLISH_COACH_BACKUP_PASSPHRASE`; API and worker use the non-superuser `english_coach_app` login while migrate keeps the image superuser URL.
