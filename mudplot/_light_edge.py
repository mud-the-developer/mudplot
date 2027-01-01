"""A light edge below error bars that a dark fill would hide."""

from matplotlib.artist import Artist
from matplotlib.patheffects import Stroke


class LightEdge(Artist):
    """Draws the lines and caps of one error bar wider and white, below them all.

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
