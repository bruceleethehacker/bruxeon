"""Per-user config location (used to remember that the first-run tour was seen)."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def config_dir() -> Path:
    override = os.environ.get("BRUXEON_CONFIG_DIR")
    if override:
        return Path(override)
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "bruxeon"


def tour_marker() -> Path:
    return config_dir() / "tour-seen"


def tour_seen() -> bool:
    try:
        return tour_marker().exists()
    except OSError:
        return False


def mark_tour_seen() -> None:
    from . import __version__

    try:
        tour_marker().parent.mkdir(parents=True, exist_ok=True)
        tour_marker().write_text(__version__, encoding="utf-8")
    except OSError:
        pass  # not being able to remember is harmless: the tour just shows again
