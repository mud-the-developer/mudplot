"""Font choices that follow from the text family: math glyphs and embedding."""

from __future__ import annotations


def math_rc() -> dict:
    """rcParams that draw ``$math$`` in a face matching the text face.

    Reads the active rcParams, after a journal has pinned its available faces.
    """
    return {}


def embed_rc(fig) -> dict:
    """rcParams for embedding the figure's fonts in a PDF or PostScript file."""
    return {}
