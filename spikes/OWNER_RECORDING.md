# Owner recording guide (S2 + S5)

Use headphones and a quiet room. Audio stays on this laptop only (`~/.local/share/english_coach/recordings/`).

## Before you start

```bash
export PATH="$HOME/.local/bin:$PATH" UV_PYTHON="$HOME/.local/bin/python3.12"
cd ~/Projects/english_coach
PYTHONPATH=. uv run python spikes/record_items.py --check-mic
```

If levels look quiet or clipped, fix the mic gain and run `--check-mic` again.

## S2 read-aloud (~15 min)

Read **exactly** what is on screen, **including deliberate mistakes** (they are part of the test).

```bash
PYTHONPATH=. uv run python spikes/record_items.py --set s2
```

Keys: Enter = record/stop, `p` = playback, `r` = redo, `s` = skip, `q` = quit. Already-recorded items are skipped automatically.

## S5 pronunciation (~12 min)

Each item is recorded **twice**:

- **CAREFUL** — say the normal word in “I say … again.”
- **PLANTED** — say the hinted mispronunciation on purpose (e.g. *west* instead of *vest*).

```bash
PYTHONPATH=. uv run python spikes/record_items.py --set s5
```

Example: CAREFUL → “I say vest again.” PLANTED → “I say west again.” (v/w contrast).

## After recording

```bash
PYTHONPATH=. uv run --group speech --group pron python spikes/run_s2_fidelity.py --source owner
PYTHONPATH=. uv run --group speech --group pron python spikes/run_s5_pron.py --source owner
```

Reports with **aggregate scores only** land in `spikes/reports/`. Allow ~25–30 minutes for the full recording session.
