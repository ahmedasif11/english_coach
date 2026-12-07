from __future__ import annotations

from backend.core.config import load_settings
from backend.storage.db import run_migrations


def main() -> None:
    run_migrations(load_settings())


if __name__ == "__main__":
    main()