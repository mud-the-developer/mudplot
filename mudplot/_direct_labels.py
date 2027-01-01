"""Names written beside their curves instead of in a legend."""

from __future__ import annotations


def decide(fig, spec, axes) -> bool:
    """Give panels that cannot be labelled directly their ordinary legend.

    Runs on a settled layout and draws no labels. The choice is final; True if a
    legend was added.
    """
    return False


def place(fig, spec, axes) -> bool:
    """Write the direct labels against the final layout; True if any was drawn."""
    return False
