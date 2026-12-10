from __future__ import annotations

import io
import shutil
import subprocess
import wave
from pathlib import Path

from backend.core.errors import (
    AudioTooLong,
    DecoderUnavailable,
    PayloadTooLarge,
    UnsupportedAudio,
)

_TARGET_RATE = 16_000
_MAX_UPLOAD_BYTES = 8 * 1024 * 1024
_MAX_DURATION_S = 30.0

ACCEPTED_AUDIO_TYPES = frozenset(
    {
        "audio/wav",
        "audio/x-wav",
        "audio/wave",
        "audio/ogg",
        "audio/opus",
        "application/ogg",
        "audio/mp4",
        "audio/m4a",
        "audio/aac",
        "audio/x-m4a",
    }
)


def check_upload_size(raw: bytes) -> None:
    if len(raw) > _MAX_UPLOAD_BYTES:
        raise PayloadTooLarge("upload exceeds 8 MiB limit")


def check_content_type(content_type: str | None) -> None:
    kind = content_type.split(";", 1)[0].strip().lower() if content_type else None
    if kind is None or kind not in ACCEPTED_AUDIO_TYPES:
        raise UnsupportedAudio("unsupported audio content type")


def wav_duration_seconds(data: bytes) -> float:
    with wave.open(io.BytesIO(data), "rb") as wf:
        rate = wf.getframerate()
        if rate <= 0:
            return 0.0
        return wf.getnframes() / float(rate)


def wav_duration_ms(data: bytes) -> int:
    return int(round(wav_duration_seconds(data) * 1000.0))


def is_target_wav(data: bytes) -> bool:
    try:
        with wave.open(io.BytesIO(data), "rb") as wf:
            return (
                wf.getnchannels() == 1
                and wf.getsampwidth() == 2
                and wf.getframerate() == _TARGET_RATE
                and wf.getcomptype() == "NONE"
            )
    except wave.Error:
        return False


def _run_ffmpeg(input_path: Path, output_path: Path) -> None:
    if shutil.which("ffmpeg") is None:
        raise DecoderUnavailable("ffmpeg not available")
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(input_path),
        "-ac",
        "1",
        "-ar",
        str(_TARGET_RATE),
        "-f",
        "wav",
        str(output_path),
    ]
    try:
        subprocess.run(cmd, check=True, capture_output=True)
    except (subprocess.CalledProcessError, OSError) as exc:
        raise DecoderUnavailable("audio decode failed") from exc


def decode_to_wav(raw: bytes, *, temp_dir: Path) -> bytes:
    """Decode accepted upload bytes to 16 kHz mono PCM16 WAV."""
    if is_target_wav(raw):
        return raw
    temp_dir.mkdir(parents=True, exist_ok=True)
    src = temp_dir / "upload.src"
    dst = temp_dir / "upload.out.wav"
    src.write_bytes(raw)
    try:
        _run_ffmpeg(src, dst)
        return dst.read_bytes()
    finally:
        src.unlink(missing_ok=True)
        dst.unlink(missing_ok=True)


def ingest_upload(content_type: str | None, raw: bytes, *, temp_dir: Path) -> bytes:
    check_upload_size(raw)
    check_content_type(content_type)
    wav = decode_to_wav(raw, temp_dir=temp_dir)
    if wav_duration_seconds(wav) > _MAX_DURATION_S:
        raise AudioTooLong("audio longer than 30 seconds")
    return wav


def extract_multipart_file(body: bytes, content_type: str) -> tuple[bytes, str | None]:
    """Parse a single ``file`` field from multipart/form-data without python-multipart."""
    if "boundary=" not in content_type.lower():
        msg = "field required"
        raise ValueError(msg)
    boundary = content_type.split("boundary=", 1)[1].strip().strip('"').strip()
    if not boundary:
        msg = "field required"
        raise ValueError(msg)
    delimiter = b"--" + boundary.encode("latin-1")
    for part in body.split(delimiter):
        if b'name="file"' not in part:
            continue
        header_blob, _, payload = part.partition(b"\r\n\r\n")
        if not payload:
            msg = "field required"
            raise ValueError(msg)
        if payload.endswith(b"\r\n"):
            payload = payload[:-2]
        file_ct: str | None = None
        for line in header_blob.split(b"\r\n"):
            if line.lower().startswith(b"content-type:"):
                file_ct = line.split(b":", 1)[1].strip().decode("latin-1")
        return payload, file_ct
    msg = "field required"
    raise ValueError(msg)


def _multipart_boundary(content_type: str) -> bytes:
    if "boundary=" not in content_type.lower():
        msg = "field required"
        raise ValueError(msg)
    boundary = content_type.split("boundary=", 1)[1].strip().strip('"').strip()
    if not boundary:
        msg = "field required"
        raise ValueError(msg)
    return b"--" + boundary.encode("latin-1")


def _parse_multipart_part(part: bytes) -> tuple[str | None, bytes | None, str | None]:
    """Return (field_name, payload_bytes, file_content_type)."""
    if not part or part in (b"--", b"--\r\n", b"\r\n"):
        return None, None, None
    header_blob, _, payload = part.partition(b"\r\n\r\n")
    if not payload:
        return None, None, None
    if payload.endswith(b"\r\n"):
        payload = payload[:-2]
    name: str | None = None
    file_ct: str | None = None
    for line in header_blob.split(b"\r\n"):
        if line.lower().startswith(b"content-disposition:"):
            text = line.decode("latin-1", errors="replace")
            if 'name="' in text:
                name = text.split('name="', 1)[1].split('"', 1)[0]
        if line.lower().startswith(b"content-type:"):
            file_ct = line.split(b":", 1)[1].strip().decode("latin-1")
    if name is None:
        return None, None, None
    return name, payload, file_ct


def extract_multipart_fields(
    body: bytes,
    content_type: str,
) -> tuple[dict[str, str], dict[str, tuple[bytes, str | None]]]:
    """Parse multipart form fields and file parts (no python-multipart)."""
    delimiter = _multipart_boundary(content_type)
    fields: dict[str, str] = {}
    files: dict[str, tuple[bytes, str | None]] = {}
    for part in body.split(delimiter):
        name, payload, file_ct = _parse_multipart_part(part)
        if name is None or payload is None:
            continue
        header = part.partition(b"\r\n\r\n")[0]
        if b"filename=" in header:
            files[name] = (payload, file_ct)
        else:
            fields[name] = payload.decode("utf-8", errors="replace")
    return fields, files
