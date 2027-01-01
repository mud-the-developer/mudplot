"""Fit a drawn figure into its fixed canvas, in one order for every figure.

Axis text, value labels and legends all change the space that is left for the
others. Each helper reads the measurements of the last draw and repairs in one
direction only, so the loop settles; labels inside the axes come last because they
cannot move anything.
"""

from __future__ import annotations

import warnings
from typing import Any

from . import _axis_text, _direct_labels, _legend_place, _value_labels
from ._layout_render import draw_quietly, native_axes

PASSES = 4
PAD_INCHES = 0.02


def _settle(fig) -> tuple[bool, list]:
    """Return convergence and warnings for the last draw of this layout.

    The last state is always drawn. Only that state may warn: a name too long for the
    canvas collapses the layout of the first draw, and then wraps.
    """
    for left in reversed(range(PASSES + 2)):
        raised = draw_quietly(fig)
        # No short circuit: every helper must see the same drawn state.
        settled = left > 0 and not any(
            [
                _axis_text.fit(fig),
                _value_labels.fit(fig),
                _legend_place.place(fig, PAD_INCHES * fig.dpi),
            ]
        )
        if settled or not left:
            break
    return settled, raised


def _tick_spacing_size(_axis_name) -> float:
    return 10.0


def _hold_tick_count(fig) -> None:
    """Measure with the ticks that the finished figure will show.

    Matplotlib fits the number of ticks to the label size of the *current* rc.
    Files and screens are drawn after the theme's rc has been left, so without this
    they get other ticks than those that tags, legends and labels were fitted to.
    """
    for ax in native_axes(fig):
        for name in ("xaxis", "yaxis", "zaxis"):
            axis = getattr(ax, name, None)
            if axis is not None and "labelsize" not in axis._major_tick_kw:
                axis._get_tick_label_size = _tick_spacing_size


def finish(fig, spec, axes, policy: str | None, *, flat: bool = True) -> list[str]:
    """Settle the layout, then place the labels that depend on it.

    The canvas keeps its exact configured size, which TeX column widths rely on.
    ``flat=False`` leaves spacing to Matplotlib's tight layout, as 3-D axes need.
    Returns what a ``smart`` policy repaired.
    """
    from ._quality import merge_legends, name_axes

    if _legend_place.measured(fig, spec):
        _hold_tick_count(fig)
    repairs = name_axes(fig, spec, axes) if policy is not None else []
    _legend_place.shared_legend(fig, spec, axes)
    raised = []
    settled = True
    if flat:
        settled, raised = _settle(fig)
    else:
        _legend_place.tight(fig, PAD_INCHES * fig.dpi)
        _value_labels.fit(fig)  # of the 2-D panels beside them
    if _direct_labels.decide(fig, spec, axes):
        if flat:
            settled, raised = _settle(fig)
        else:
            fig.canvas.draw()
    if policy is not None:
        merged = merge_legends(fig, spec, axes, policy)
        if merged:
            repairs += merged
            if flat:
                settled, raised = _settle(fig)
    # Bitwise on purpose: both must run before the final draw.
    if _value_labels.place(fig) | _direct_labels.place(fig, spec, axes):
        if flat:
            raised = draw_quietly(fig)
        else:
            fig.canvas.draw()
    if flat:
        for item in raised:
            warnings.warn_explicit(
                item.message, item.category, item.filename, item.lineno
            )
        _warn_unfit(fig, settled)
    return repairs


def _intersects(a, b) -> bool:
    return (
        min(a.x1, b.x1) - max(a.x0, b.x0) > 1 and min(a.y1, b.y1) - max(a.y0, b.y0) > 1
    )


def _warn_unfit(fig, settled: bool) -> None:
    """Say so when automatic text still leaves the canvas or overlaps."""
    from matplotlib.layout_engine import TightLayoutEngine

    renderer = fig.canvas.get_renderer()
    statistic_guides = getattr(fig, "_mudplot_statistic_guide_check", None)
    if statistic_guides is not None:
        statistic_guides.set_visible(True)
        statistic_guides.draw(renderer)
    automatic: list[Any] = [ax.title for ax in native_axes(fig) if ax.title.get_text()]
    if fig._suptitle is not None and fig._suptitle.get_text():
        automatic.append(fig._suptitle)
    for ax in native_axes(fig):
        legend = ax.get_legend()
        if legend is not None and getattr(legend, "_mudplot_auto_margin", False):
            automatic.append(legend)
    automatic += [
        legend for legend in fig.legends if getattr(legend, "_mudplot_auto_margin", 0)
    ]
    tight = isinstance(fig.get_layout_engine(), TightLayoutEngine)
    eligible = set()
    if tight:
        from ._quality import drawn_texts

        eligible = {id(text) for text in drawn_texts(fig)}
        for ax in native_axes(fig):
            for name in ("xaxis", "yaxis", "zaxis"):
                axis = getattr(ax, name, None)
                if axis is not None and id(axis.label) in eligible:
                    automatic.append(axis.label)
        automatic = list({id(artist): artist for artist in automatic}.values())
    boxes = [artist.get_window_extent(renderer) for artist in automatic]
    outside = any(
        bb.x0 < fig.bbox.x0 - 1
        or bb.y0 < fig.bbox.y0 - 1
        or bb.x1 > fig.bbox.x1 + 1
        or bb.y1 > fig.bbox.y1 + 1
        for bb in boxes
    )
    unfit = (not settled or outside) or any(
        _intersects(a, b) for index, a in enumerate(boxes) for b in boxes[index + 1 :]
    )
    if tight and boxes and not unfit:
        unfit = _hits_ticks(fig, boxes, eligible, renderer)
    if unfit:
        warnings.warn(
            "automatic layout text cannot fit the fixed canvas without clipping or "
            "overlap; add explicit line breaks, increase figure size or reduce text/"
            "font size. Canvas size is unchanged; "
            "manual positions remain caller-owned.",
            UserWarning,
            stacklevel=3,
        )


def _hits_ticks(fig, boxes, eligible, renderer) -> bool:
    from matplotlib.transforms import Bbox

    # Reuse drawn_texts eligibility; never compare all tick pairs. One
    # union per native axis/side rejects unrelated decoration candidates.
    for ax in native_axes(fig):
        for axis in (ax.xaxis, ax.yaxis):
            ticks = [*axis.get_major_ticks(), *axis.get_minor_ticks()]
            for side in ("label1", "label2"):
                members = [
                    getattr(tick, side).get_window_extent(renderer)
                    for tick in ticks
                    if id(getattr(tick, side)) in eligible
                ]
                if not members:
                    continue
                broad = Bbox.union(members)
                if any(
                    _intersects(decoration, broad)
                    and any(_intersects(decoration, member) for member in members)
                    for decoration in boxes
                ):
                    return True
    return False
