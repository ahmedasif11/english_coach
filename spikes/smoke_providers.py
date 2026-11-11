#!/usr/bin/env python3
"""Manual provider smoke (not CI). Requires speech (+ pron for ASR-B) groups and local models."""

from __future__ import annotations

import asyncio
import os
import struct
import sys
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
_DEFAULT_ROOT = _REPO / "spikes" / "out" / "models"


async def main() -> None:
    root = Path(os.environ.get("ENGLISH_COACH_MODELS_DIR", _DEFAULT_ROOT))
    os.environ.setdefault("ENGLISH_COACH_MODELS_DIR", str(root))

    from backend.app.providers.asr_parakeet import ParakeetAsrProvider
    from backend.app.providers.tts_kokoro import KokoroTtsProvider

    pcm = struct.pack("<" + "h" * 16_000, *([0] * 16_000))
    asr = ParakeetAsrProvider(models_root=root, timeout_s=120.0)
    tts = KokoroTtsProvider(models_root=root)
    tr = await asr.transcribe(pcm)
    print("ASR:", tr.text[:80], "avg_conf", tr.avg_conf)
    async for chunk in tts.synthesize("Hello.", voice="af_sarah", speed=1.0):
        print("TTS chunk bytes", len(chunk))
        break


if __name__ == "__main__":
    asyncio.run(main())
