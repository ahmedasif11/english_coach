from __future__ import annotations

import os
import secrets
from pathlib import Path


def load_or_create_local_auth_secret(data_dir: Path) -> str:
    """Read or create ``auth_secret`` under the data dir (mode 0600). Never log the value."""
    path = data_dir / "auth_secret"
    if path.is_file():
        value = path.read_text(encoding="utf-8").strip()
        if value:
            return value
    data_dir.mkdir(parents=True, exist_ok=True)
    value = secrets.token_urlsafe(32)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    fd = os.open(path, flags, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            fd = -1
            handle.write(value)
            handle.write("\n")
    finally:
        if fd >= 0:
            os.close(fd)
    return value