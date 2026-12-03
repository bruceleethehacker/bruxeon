"""Startup banner and the colour palette shared by the CLI and the GUI."""

from __future__ import annotations

import os
import sys

from rich.console import Console
from rich.text import Text

from . import __author__, __version__

# cyan -> violet -> magenta -> orange -> lime
GRADIENT: tuple[str, ...] = ("#00E5FF", "#7C4DFF", "#FF2E88", "#FF9F1C", "#B6FF3B")

ART = (
    "██████╗ ██████╗ ██╗   ██╗██╗  ██╗███████╗ ██████╗ ███╗   ██╗",
    "██╔══██╗██╔══██╗██║   ██║╚██╗██╔╝██╔════╝██╔═══██╗████╗  ██║",
    "██████╔╝██████╔╝██║   ██║ ╚███╔╝ █████╗  ██║   ██║██╔██╗ ██║",
    "██╔══██╗██╔══██╗██║   ██║ ██╔██╗ ██╔══╝  ██║   ██║██║╚██╗██║",
    "██████╔╝██║  ██║╚██████╔╝██╔╝ ██╗███████╗╚██████╔╝██║ ╚████║",
    "╚═════╝ ╚═╝  ╚═╝ ╚═════╝ ╚═╝  ╚═╝╚══════╝ ╚═════╝ ╚═╝  ╚═══╝",
)


def _rgb(color: str) -> tuple[int, int, int]:
    return tuple(int(color[i : i + 2], 16) for i in (1, 3, 5))  # type: ignore[return-value]


def lerp_hex(a: str, b: str, t: float) -> str:
    ra, rb = _rgb(a), _rgb(b)
    return "#" + "".join(f"{round(x + (y - x) * t):02X}" for x, y in zip(ra, rb, strict=True))


def gradient(t: float, stops: tuple[str, ...] = GRADIENT) -> str:
    """Colour at position ``t`` (wraps around at 1.0) along the gradient."""
    t %= 1.0
    seg = t * (len(stops) - 1)
    i = min(int(seg), len(stops) - 2)
    return lerp_hex(stops[i], stops[i + 1], seg - i)


def render_banner() -> Text:
    """The Metasploit-style logo block as a coloured rich ``Text``."""
    text = Text()
    width = max(len(line) for line in ART)
    for row, line in enumerate(ART):
        for col, ch in enumerate(line):
            if ch == " ":
                text.append(ch)
            else:
                color = gradient(col / width * 0.9 + row * 0.04, GRADIENT[:3])
                text.append(ch, style=f"bold {color}")
        text.append("\n")
    text.append(f"\n       =[ BRUXEON v{__version__} ]\n", style="bold #00E5FF")
    text.append("  +-- --=[ ", style="#7C4DFF")
    text.append("Encrypt anything. Trust nothing.", style="italic #FFFFFF")
    text.append(" ]\n", style="#7C4DFF")
    text.append("  +-- --=[ ", style="#7C4DFF")
    text.append("AES-256-GCM | ChaCha20 | Argon2id | ML-KEM-768", style="#B6FF3B")
    text.append(" ]\n", style="#7C4DFF")
    text.append("  +-- --=[ ", style="#7C4DFF")
    text.append("Author: ", style="#FF9F1C")
    text.append(__author__, style="bold #FF9F1C")
    text.append(" ]\n", style="#7C4DFF")
    return text


def show_banner(force: bool = False) -> None:
    """Print the banner to stderr (so piped stdout stays clean).

    Skipped when stderr is not a terminal, or when ``BRUXEON_NO_BANNER`` is set,
    unless ``force`` is True.
    """
    if not force:
        if os.environ.get("BRUXEON_NO_BANNER"):
            return
        if not sys.stderr.isatty():
            return
    Console(stderr=True, highlight=False).print(render_banner())
