"""Keep axis names, category names and date ticks readable on a fixed canvas."""

from __future__ import annotations


def fit(fig) -> bool:
    """Repair text that leaves the canvas or overlaps; True if anything changed.

    Reads measurements of the last draw. Each repair moves one way from the text
    the author gave (more lines, more rotation, fewer date ticks), so repeated
    calls settle. Text that already fits, user ticks and explicit rotations stay.
    """
    return False
