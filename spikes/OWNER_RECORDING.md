# Owner recording guide (S2 + S5)

Use headphones and a quiet room. Audio stays on this laptop only (`~/.local/share/english_coach/recordings/`).

## Before you start

```bash
export PATH="$HOME/.local/bin:$PATH" UV_PYTHON="$HOME/.local/bin/python3.12"
cd ~/Projects/english_coach
uv run python -m spikes.record_items --check-mic
```

A mic check around **−37 dBFS** was OK in testing, but speak at **normal presentation volume**, about **15–20 cm** from the mic (not a whisper). If levels look quiet or clipped, fix gain and run `--check-mic` again.

## S2 read-aloud (~15 min)

Read **exactly** what is on screen, **including deliberate mistakes** — they are part of the test. Read **naturally**, as you would in a meeting; do **not** stress or over-pronounce the wrong words.

```bash
uv run python -m spikes.record_items --set s2
```

Keys: Enter = record/stop, `p` = playback, `r` = redo, `s` = skip, `q` = quit. Already-recorded items are skipped automatically.

## S5 pronunciation (~12 min)

Each item is recorded **twice**:

- **CAREFUL** — say the normal word in “I say … again.”
- **PLANTED** — say the hinted mispronunciation on purpose (e.g. *west* instead of *vest*).

```bash
uv run python -m spikes.record_items --set s5
```

Example: CAREFUL → “I say vest again.” PLANTED → “I say west again.” (v/w contrast).

## After recording

```bash
uv run --group speech --group pron python -m spikes.run_s2_fidelity --source owner
uv run --group speech --group pron python -m spikes.run_s5_pron --source owner
```

Reports with **aggregate scores only** land in `spikes/reports/`. Allow ~25–30 minutes for the full recording session.
