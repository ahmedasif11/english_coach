# WebSocket protocol v1

Path: `/ws/v1/session/{session_id}`

Authentication matches the unversioned socket: `hosted` accepts only a 60 s ticket in `coach.token.<ticket>`. `local-offline` accepts `coach.v1` plus exactly one `coach.token.<token>` that is either that ticket (signed-in user) or the per-launch API token (auto user).

## Hello (required first client text frame)

```json
{"t":"hello","v":1,"audio_in":"pcm16_16k","audio_out":["pcm16_24k"],"resume_after":null}
```

- `audio_out` may list other codecs, but must include `pcm16_24k`. The server always picks `pcm16_24k` (no opus encoder).
- Any other client frame before a valid hello yields `{"t":"error","code":"BAD_MESSAGE",...}` and the socket stays open.
- `v` other than `1` → `UNSUPPORTED_VERSION`, close `1003`.
- Unsupported codecs → `UNSUPPORTED_CODEC`, close `1003`.

## Hello OK

```json
{"t":"hello_ok","audio_out":"pcm16_24k","session_state":{"status":"<status>"}}
```

When `resume_after` is an integer, the server replays each coach turn with `idx` greater than that value as full-text `coach` / `coach_done` pairs (ascending `idx`, text only, no audio) before `hello_ok`.

## After hello

Client frames match `/ws/session/{id}`: binary PCM16 16 kHz (20 ms), `ptt`, `mode`, `text`, `end`.

## Server TTS audio (v1)

One binary message per chunk (no preceding `{"t":"audio"}` JSON):

| Offset | Size | Field |
|--------|------|-------|
| 0 | 1 | codec (`1` = pcm16_24k) |
| 1 | 4 | turn (uint32 BE) |
| 5 | 4 | seq (uint32 BE, starts at 0 per turn) |
| 9 | n | PCM16 bytes |

Other JSON server events (`state`, `asr`, `coach`, `metrics`, `analysis`, `error`) are unchanged from the unversioned protocol.

**Guided talk only:** when live grammar correction finds a non-style edit, the server may send:

```json
{"t":"correction","turn":<learner idx>,"original":"<str>","corrected":"<str>","note":"<str, optional>","explanation":"<str, optional>"}
```

Optional `note` is a deterministic summary of the first edits (no extra LLM). Optional `explanation` is a short curated hint from `guided_explanations.yaml` keyed by a one-shot type-classifier call on the top edit (fail-closed). Guided talk speaks a lead-in, the corrected sentence at `correction_tts_speed`, a short beat, then the coach reply. Default Talk (`conversation`) never sends `correction`.