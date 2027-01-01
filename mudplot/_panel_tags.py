"""Panel tags such as ``a)`` or ``(a)``."""

from __future__ import annotations


def letters(index: int) -> str:
    # a, b, c, ... z, aa, ab, ... (spreadsheet-style, in case of >26 panels)
    text = ""
    n = index
    while True:
        n, r = divmod(n, 26)
        text = chr(97 + r) + text
        if n == 0:
            break
        n -= 1
    return text


def draw_tag(ax, spec, panel, index: int) -> None:
    import matplotlib.pyplot as plt

    label = panel.label
    if label is None and spec.auto_label_panels:
        label = letters(index)
    if label:
        # Read the *effective* title size from the active rcParams rather
        # than spec.theme.font.title_size directly: a journal preset
        # overrides the theme's font sizes via rcParams (see theme.py), and
        # this function runs inside that rc_context, so this keeps panel
        # labels visually consistent with the (possibly journal-overridden)
        # panel titles instead of silently ignoring the override.
        fontsize = plt.rcParams.get("axes.titlesize", spec.theme.font.title_size)
        text = ax.text2D if panel.projection == "3d" else ax.text
        text(
            -0.12,
            1.05,
            f"{label})",
            transform=ax.transAxes,
            fontsize=fontsize,
            fontweight="bold",
            ha="left",
            va="bottom",
        )
