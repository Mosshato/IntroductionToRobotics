"""Logging to the console and to one file per session."""

import logging
from datetime import datetime
from pathlib import Path


def setup_logging(level: str, folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"session-{datetime.now():%Y%m%d-%H%M%S}.log"
    file = logging.FileHandler(path, encoding="utf-8")
    file.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    console = logging.StreamHandler()
    console.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
    logging.basicConfig(level=level, handlers=[file, console], force=True)
    return path
