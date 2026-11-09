"""Kokoro synthesis for S2/S5 eval clips (cached under spikes/out)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from spikes.fixtures import OUT_DIR
from spikes.read_items import (
    load_s2_items,
    load_s5_items,
    s5_carrier_for_take,
)
from spikes.speech_fixtures import TARGET_SAMPLE_RATE, _float32_to_int16_wav
from spikes.tts_engines import KokoroTtsEngine, TtsEngine

S2_SYNTH_DIR = OUT_DIR / "s2_synth"
S5_SYNTH_DIR = OUT_DIR / "s5_synth"
SYNTH_VOICE = "af_sarah"


@dataclass(frozen=True)
class SynthClip:
    item_id: str
    path: Path
    text: str
    take: str | None = None


def _kokoro_synth(engine: TtsEngine, text: str, out_path: Path) -> None:
    result = engine.synth(text)
    import soundfile as sf

    audio, sr = sf.read(str(result.wav_path), dtype="float32", always_2d=False)
    if audio.ndim > 1:

        audio = audio.mean(axis=1)
    if sr != TARGET_SAMPLE_RATE:
        from spikes.speech_fixtures import _resample

        audio = _resample(audio, sr, TARGET_SAMPLE_RATE)
    _float32_to_int16_wav(out_path, audio, TARGET_SAMPLE_RATE)


def ensure_s2_synth(
    *,
    out_dir: Path | None = None,
    voice: str = SYNTH_VOICE,
    force: bool = False,
) -> list[SynthClip]:
    base = out_dir or S2_SYNTH_DIR
    manifest = base / "manifest.json"
    items = load_s2_items()
    if manifest.is_file() and not force:
        data = json.loads(manifest.read_text(encoding="utf-8"))
        clips = [
            SynthClip(item_id=r["id"], path=Path(r["path"]), text=r["text"])
            for r in data.get("clips", [])
        ]
        if len(clips) == len(items) and all(c.path.is_file() for c in clips):
            return clips
    base.mkdir(parents=True, exist_ok=True)
    engine = KokoroTtsEngine(voice=voice)
    engine.load()
    clips: list[SynthClip] = []
    try:
        for item in items:
            path = base / f"{item.id}.wav"
            if force or not path.is_file():
                _kokoro_synth(engine, item.text, path)
            clips.append(SynthClip(item_id=item.id, path=path, text=item.text))
    finally:
        engine.close()
    clip_rows = [{"id": c.item_id, "path": str(c.path), "text": c.text} for c in clips]
    payload = {"voice": voice, "clips": clip_rows}
    manifest.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return clips


# Nonwords where Kokoro planted take may not reflect intended phone error
S5_UNRELIABLE_PLANTED: frozenset[str] = frozenset(
    {
        "iskool",
        "ispeak",
        "istreet",
        "jero",
        "mejer",
        "vijon",
        "yoojual",
        "sing-ger",
        "ring-ging",
        "hang-ger",
    }
)


def ensure_s5_synth(
    *,
    out_dir: Path | None = None,
    voice: str = SYNTH_VOICE,
    force: bool = False,
) -> list[SynthClip]:
    base = out_dir or S5_SYNTH_DIR
    manifest = base / "manifest.json"
    items = load_s5_items()
    expected = len(items) * 2
    if manifest.is_file() and not force:
        data = json.loads(manifest.read_text(encoding="utf-8"))
        clips = [
            SynthClip(item_id=r["id"], path=Path(r["path"]), text=r["text"], take=r.get("take"))
            for r in data.get("clips", [])
        ]
        if len(clips) == expected and all(c.path.is_file() for c in clips):
            return clips
    base.mkdir(parents=True, exist_ok=True)
    engine = KokoroTtsEngine(voice=voice)
    engine.load()
    clips: list[SynthClip] = []
    try:
        for item in items:
            for take in ("careful", "planted"):
                text = s5_carrier_for_take(item, take)  # type: ignore[arg-type]
                path = base / f"{item.id}_{take}.wav"
                if force or not path.is_file():
                    _kokoro_synth(engine, text, path)
                clips.append(SynthClip(item_id=item.id, path=path, text=text, take=take))
    finally:
        engine.close()
    payload = {
        "voice": voice,
        "unreliable_planted_ids": sorted(
            i.id for i in items if i.planted_reading in S5_UNRELIABLE_PLANTED
        ),
        "clips": [
            {"id": c.item_id, "path": str(c.path), "text": c.text, "take": c.take} for c in clips
        ],
    }
    manifest.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return clips
