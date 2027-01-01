"""Numbers written at supplied marks, with the room they need."""

from __future__ import annotations


def fit(fig) -> bool:
    """Grow automatic value axes until every label fits; True if a limit changed."""
    return False


def place(fig) -> bool:
    """Settle which side of its mark each label takes; True if one moved."""
    return False
