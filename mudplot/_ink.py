"""Contrast between inks as they are drawn (WCAG ratio in linear sRGB)."""

from __future__ import annotations

from typing import Any

REFERENCE_INK = "#4b5563"  # lines and remarks that belong to no series
ERROR_INK = "#30343b"  # error bars drawn on bars


def _rgb(color, background=(1.0, 1.0, 1.0)) -> tuple[float, float, float]:
    """Opaque RGB of a colour; translucent ink is laid over ``background``."""
    from matplotlib.colors import to_rgba

    r, g, b, alpha = to_rgba(color)
    under = 1 - alpha
    return (
        alpha * r + under * background[0],
        alpha * g + under * background[1],
        alpha * b + under * background[2],
    )


def _luminance(rgb) -> float:
    linear = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb)
    return sum(w * c for w, c in zip((0.2126, 0.7152, 0.0722), linear, strict=True))


def contrast(ink, surface, background: Any = "white") -> float:
    """Ratio from 1 (invisible) to 21 (black on white)."""
    base = _rgb(background)
    below = _rgb(surface, base)
    a, b = sorted((_luminance(_rgb(ink, below)), _luminance(below)))
    return (b + 0.05) / (a + 0.05)


def paper(artist) -> tuple[float, float, float]:
    """The colour behind what is drawn on axes or on the figure itself."""
    return _rgb(artist.get_facecolor(), _rgb(artist.figure.get_facecolor()))


def text_on(surface, background: Any = "white") -> str:
    """Black or white, whichever reads better on ``surface``."""
    dark = contrast("black", surface, background)
    return "black" if dark >= contrast("white", surface, background) else "white"
