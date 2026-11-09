"""CLI recorder for S2/S5 owner read-aloud items (arecord/aplay subprocess)."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import wave
from pathlib import Path

from spikes.read_items import load_s2_items, load_s5_items, s5_carrier_for_take
from spikes.record_qa import qa_wav
from spikes.recording_io import (
    ManifestEntry,
    append_manifest_entry,
    list_pending_s2,
    list_pending_s5,
    s2_wav_path,
    s5_wav_path,
    set_dir,
    utc_now_iso,
)

ALSA_FORMAT = ("S16_LE", 16_000, 1)


def _wav_duration(path: Path) -> float:
    with wave.open(str(path), "r") as wf:
        return wf.getnframes() / float(wf.getframerate())


def _arecord_cmd(device: str | None, duration_s: float | None, out_path: Path) -> list[str]:
    fmt, rate, ch = ALSA_FORMAT
    cmd = ["arecord", "-q", "-f", fmt, "-r", str(rate), "-c", str(ch)]
    if device:
        cmd.extend(["-D", device])
    if duration_s is not None:
        cmd.extend(["-d", str(int(duration_s))])
    cmd.extend(["-t", "wav", str(out_path)])
    return cmd


def _aplay(path: Path, *, device: str | None) -> None:
    cmd = ["aplay", "-q", str(path)]
    if device:
        cmd.extend(["-D", device])
    subprocess.run(cmd, check=False)


def _clear_screen() -> None:
    sys.stdout.write("\033[2J\033[H")
    sys.stdout.flush()


def _prompt_line(msg: str) -> str:
    try:
        return input(msg).strip().lower()
    except EOFError:
        return "q"


def record_until_enter(device: str | None, out_path: Path) -> bool:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    partial = out_path.with_suffix(".part.wav")
    proc = subprocess.Popen(_arecord_cmd(device, None, partial))
    _ = _prompt_line("Press Enter to stop recording...")
    proc.terminate()
    try:
        proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        proc.kill()
    if not partial.is_file() or partial.stat().st_size < 44:
        return False
    partial.replace(out_path)
    return True


def run_check_mic(device: str | None) -> int:
    out = set_dir("s2").parent / "_mic_check.wav"
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = _arecord_cmd(device, 3.0, out)
    rc = subprocess.run(cmd, check=False).returncode
    if rc != 0:
        print("arecord failed; is a capture device available? (arecord -l)")
        return rc
    qa = qa_wav(out)
    print(
        f"Mic check: duration={qa.duration_s:.2f}s peak={qa.peak_abs:.3f} "
        f"RMS={qa.rms_dbfs:.1f} dBFS"
    )
    for w in qa.warnings:
        print(f"  warning: {w}")
    if qa.ok:
        print("OK for recording.")
    return 0


def _loop_s2(device: str | None, *, redo: str | None) -> int:
    items = load_s2_items()
    ids = [i.id for i in items]
    by_id = {i.id: i for i in items}
    base = set_dir("s2")
    pending = [redo] if redo else list_pending_s2(ids, base=base)
    if not pending:
        print("All S2 items already recorded.")
        return 0
    for item_id in pending:
        item = by_id[item_id]
        out = s2_wav_path(item_id, base=base)
        while True:
            _clear_screen()
            print(f"══ S2 item {item_id} ══\n")
            print(item.text)
            print("\n[Enter] record  [p] play  [s] skip  [q] quit")
            key = _prompt_line("> ")
            if key == "q":
                return 0
            if key == "s":
                break
            if key == "p" and out.is_file():
                _aplay(out, device=device)
                continue
            if key in ("", "r"):
                if not record_until_enter(device, out):
                    print("Recording failed.")
                    continue
                qa = qa_wav(out)
                for w in qa.warnings:
                    print(f"QA: {w}")
                if qa.warnings:
                    again = _prompt_line("Save anyway? [y/N] ")
                    if again != "y":
                        continue
                append_manifest_entry(
                    "s2",
                    ManifestEntry(
                        id=item_id,
                        path=str(out),
                        duration_s=_wav_duration(out),
                        take=None,
                        timestamp=utc_now_iso(),
                    ),
                    base=base,
                )
                break
    return 0


def _loop_s5(device: str | None, *, redo: str | None) -> int:
    items = load_s5_items()
    ids = [i.id for i in items]
    by_id = {i.id: i for i in items}
    base = set_dir("s5")
    pending: list[tuple[str, str]] = []
    pending = [(redo, "careful"), (redo, "planted")] if redo else list_pending_s5(ids, base=base)
    for item_id, take in pending:
        item = by_id[item_id]
        out = s5_wav_path(item_id, take, base=base)  # type: ignore[arg-type]
        while True:
            _clear_screen()
            print(f"══ S5 {item_id} — {take.upper()} take ══\n")
            print(s5_carrier_for_take(item, take))  # type: ignore[arg-type]
            if take == "planted":
                print(f"\n(hint: say «{item.planted_reading}» instead of «{item.word}»)")
            print("\n[Enter] record  [p] play  [s] skip  [q] quit")
            key = _prompt_line("> ")
            if key == "q":
                return 0
            if key == "s":
                break
            if key == "p" and out.is_file():
                _aplay(out, device=device)
                continue
            if key in ("", "r"):
                if not record_until_enter(device, out):
                    print("Recording failed.")
                    continue
                qa = qa_wav(out)
                for w in qa.warnings:
                    print(f"QA: {w}")
                if qa.warnings:
                    again = _prompt_line("Save anyway? [y/N] ")
                    if again != "y":
                        continue
                append_manifest_entry(
                    "s5",
                    ManifestEntry(
                        id=item_id,
                        path=str(out),
                        duration_s=_wav_duration(out),
                        take=take,
                        timestamp=utc_now_iso(),
                    ),
                    base=base,
                )
                break
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Record S2/S5 eval items to owner data dir")
    parser.add_argument("--set", choices=["s2", "s5"])
    parser.add_argument("--device", default=None, help="ALSA device (-D)")
    parser.add_argument("--redo", default=None, help="Re-record one item id")
    parser.add_argument("--check-mic", action="store_true")
    args = parser.parse_args(argv)

    if shutil.which("arecord") is None:
        print("arecord not found", file=sys.stderr)
        return 1

    if args.check_mic:
        return run_check_mic(args.device)

    if not args.set:
        parser.error("--set s2|s5 required unless --check-mic")
    if args.set == "s2":
        return _loop_s2(args.device, redo=args.redo)
    return _loop_s5(args.device, redo=args.redo)


if __name__ == "__main__":
    raise SystemExit(main())
