"""Measured boxes of a finished figure, as the legend, tag and label tests need them."""

from __future__ import annotations

from itertools import combinations

from mudplot._layout_render import native_axes
from mudplot._quality import drawn_texts


def drawn(figure):
    """Draw outside the theme, as writing a file does, and return the renderer."""
    figure.canvas.draw()
    return figure.canvas.get_renderer()


def legends(figure):
    own = [ax.get_legend() for ax in native_axes(figure)]
    return [legend for legend in [*own, *figure.legends] if legend is not None]


def overlap(a, b, tolerance=0.5):
    return (
        min(a.x1, b.x1) - max(a.x0, b.x0) > tolerance
        and min(a.y1, b.y1) - max(a.y0, b.y0) > tolerance
    )


def problems(figure):
    """Every clipped or overlapping text, and every legend that hits something."""
    renderer = drawn(figure)
    found = []
    inside = set()
    for legend in legends(figure):
        inside |= {*legend.get_texts(), legend.get_title()}
    boxes = [
        (text.get_text(), text.get_window_extent(renderer))
        for text in drawn_texts(figure)
        if text not in inside
    ]
    for legend in legends(figure):
        boxes.append(("legend", legend.get_window_extent(renderer)))
    frames = [(f"axes {i}", ax.bbox) for i, ax in enumerate(native_axes(figure))]
    for legend in legends(figure):
        if getattr(legend, "_mudplot_outside", None) is None:
            continue
        box = legend.get_window_extent(renderer)
        found += [("legend", name) for name, frame in frames if overlap(box, frame)]
    found += [(a, b) for (a, p), (b, q) in combinations(boxes, 2) if overlap(p, q)]
    canvas = figure.bbox
    found += [
        (name, "canvas")
        for name, box in boxes
        if box.x0 < canvas.x0 - 0.5
        or box.y0 < canvas.y0 - 0.5
        or box.x1 > canvas.x1 + 0.5
        or box.y1 > canvas.y1 + 0.5
    ]
    return found
