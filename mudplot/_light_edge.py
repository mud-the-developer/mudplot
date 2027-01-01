"""A light edge below error bars that a dark fill would hide."""

from matplotlib.artist import Artist
from matplotlib.container import BarContainer
from matplotlib.patheffects import Stroke

from ._ink import ERROR_INK, contrast, paper

_CONTRAST = 2.5  # of an error bar in its default ink on the fill


class LightEdge(Artist):
    """Draws the lines and caps of error bars wider and white, below them all.

    An edge per artist would not do: that of a cap cuts through the line.
    """

    def __init__(self, parts, zorder: float):
        super().__init__()
        self._parts = parts
        self.set(zorder=zorder, label="_nolegend_", in_layout=False)

    def draw(self, renderer):
        for part, width in self._parts if self.get_visible() else ():
            effects = part.get_path_effects()
            part.set_path_effects([Stroke(linewidth=width + 1, foreground="white")])
            part.draw(renderer)
            part.set_path_effects(effects)
        self.stale = False


def note_errors(ax, errors) -> None:
    """Remember error bars in the default ink that stand on bars."""
    if errors is not None:
        ax.__dict__.setdefault("_mudplot_errors_on_bars", []).append(errors)


def edge_errors(ax) -> None:
    """One dark fill gives all error bars of the panel the edge, so they match."""
    found = ax.__dict__.get("_mudplot_errors_on_bars")
    if not found:
        return
    fills = {
        bar.get_facecolor()
        for container in ax.containers
        if isinstance(container, BarContainer)
        for bar in container.patches
    }
    if all(contrast(ERROR_INK, fill, paper(ax)) >= _CONTRAST for fill in fills):
        return
    parts = []
    for _, caps, ranges in found:
        parts += [(lines, lines.get_linewidth()[0]) for lines in ranges]
        parts += [(cap, cap.get_markeredgewidth()) for cap in caps]
    if parts:
        ax.add_artist(LightEdge(parts, min(p.get_zorder() for p, _ in parts) - 0.1))
