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
- [ ] Prompts treat user text as data; outputs validated.
- [ ] Export & delete-all tested.

## 5. Out of scope
Multi-user auth, remote access, TLS (loopback only), formal threat-model audit. If the owner later wants LAN access (e.g. GPU box), a new ADR must add TLS + auth first.
