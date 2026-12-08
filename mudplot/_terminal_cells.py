"""Display-cell sizing and wrapping for mudplot's foreground-only terminal text."""

from __future__ import annotations

import os
import re
import sys
import unicodedata
from collections.abc import Iterator

_RESET = "\x1b[39m"
_INK = re.compile(r"\x1b\[(?:38;2;[0-9]{1,3};[0-9]{1,3};[0-9]{1,3}|39)m")


def wide_terminal() -> bool:
    # A redirected snapshot must not depend on the originating terminal's settings.
    return sys.stdout.isatty() and os.environ.get("VTE_CJK_WIDTH") == "2"


def _width(char: str, wide: bool) -> int:
    if char.isascii():
        return 1
    if unicodedata.combining(char) or unicodedata.category(char) in {"Mn", "Me"}:
        return 0
    return 1 + (unicodedata.east_asian_width(char) in ("WFA" if wide else "WF"))


def cell_width(text: str, *, wide: bool) -> int:
    """Width of an already sanitised, unstyled label."""
    return len(text) if text.isascii() else sum(_width(char, wide) for char in text)


def wrap_cells(text: str, columns: int, *, wide: bool) -> Iterator[str]:
    """Wrap one safe logical line. A scrolled row never inherits the previous ink."""
    if text.isascii() and "\x1b" not in text:
        for i in range(0, max(1, len(text)), columns):
            yield text[i : i + columns]
        return
    parts: list[str] = []
    active = ""
    used = i = 0
    while i < len(text):
        char = text[i]
        if char == "\x1b":
            match = _INK.match(text, i)
            if match is not None:
                token = match[0]
                active = "" if token == _RESET else token
                parts.append(token)
                i = match.end()
                continue
            char = " "
        size = _width(char, wide)
        if size > columns:  # Only possible on a one-column viewport.
            char, size = "?", 1
        if used + size > columns:
            if active:
                parts.append(_RESET)
            yield "".join(parts)
            parts = [active] if active else []
            used = 0
        parts.append(char)
        used += size
        i += 1
    if active:
        parts.append(_RESET)
    yield "".join(parts)
