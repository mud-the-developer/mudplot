"""The Matplotlib figure of a rendered spec."""

import matplotlib as mpl
from matplotlib.figure import Figure


class SpecFigure(Figure):
    """Draws itself with the settings that Matplotlib reads only while drawing.

    Files, screens and redraws come after the theme's rcParams are gone. Without
    these the same figure would change its math face, and before Matplotlib 3.10 its
    hatch width, between the layout and the saved file.
    """

    draw_rc: dict

    def draw(self, renderer):
        with mpl.rc_context(getattr(self, "draw_rc", {})):
            super().draw(renderer)

    def savefig(self, *args, **kwargs):
        # SVG writes its hatches after the drawing.
        with mpl.rc_context(getattr(self, "draw_rc", {})):
            super().savefig(*args, **kwargs)
