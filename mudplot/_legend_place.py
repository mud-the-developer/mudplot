"""Panel and figure legends: what they list, who draws them, and where they sit."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ._layout_render import native_axes
from .theme import _raw_legend_source

_OUTSIDE = {
    "outside right": {"loc": "center left", "bbox_to_anchor": (1.02, 0.5)},
    "outside top": {"loc": "lower center", "bbox_to_anchor": (0.5, 1.02), "ncol": 99},
    "outside bottom": {"loc": "upper center", "bbox_to_anchor": (0.5, -0.18)},
}


@dataclass
class LegendEntries:
    """What one panel offers to any kind of legend: original artists, no copies."""

    handles: list = field(default_factory=list)
    labels: list[str] = field(default_factory=list)
    handlers: dict = field(default_factory=dict)
    # The axes that draws an ordinary legend (y2 when it holds data).
    owner: Any = None


def raw_handles(ax, ax2=None):
    handles, labels = ax.get_legend_handles_labels()
    if ax2 is not None:
        other_handles, other_labels = ax2.get_legend_handles_labels()
        handles, labels = handles + other_handles, labels + other_labels
    return handles, labels


def mark_source(layer, handles, previous, colors=None) -> None:
    """Tag the legend handles ``layer`` just drew with what they stand for.

    The SVG href is recorded on the handle rather than looked up by visible
    label, so it survives deduplication, twin-axis merging and any legend
    order. The source key lets repeated raw series collapse to one entry.
    ``colors`` is the panel's ``SeriesColors``: a curve and the range that
    describes it share one entry, which the curve owns.
    """
    from ._render import _FMT, _LINT_TRACE, _legend_href

    drawn = [handle for handle in handles if id(handle) not in previous]
    if (
        (trace := _LINT_TRACE.get()) is not None
        and layer.group is None
        and len(drawn) == 1
        and layer.semantics is None
    ):
        trace.source(drawn[0])
    if _FMT.get() == "svg":
        for handle in drawn:
            href = _legend_href(layer, handle.get_label())
            if href:
                handle._mudplot_legend_href = href
    key = _raw_legend_source(layer)
    if key is not None:
        for handle in drawn:
            handle._mudplot_legend_source = key
    if (
        colors is not None
        and (role := colors.role()) is not None
        and len(colors.drawn) == len(drawn)
    ):
        for handle, pair in zip(drawn, colors.drawn, strict=True):
            handle._mudplot_pair = role, pair


def unique_handles(handles, labels):
    """Drop repeats of one raw series and ranges whose curve is listed."""
    owned = {
        pair
        for role, pair in (getattr(h, "_mudplot_pair", (None, None)) for h in handles)
        if role == "centre"
    }
    seen = set()
    result_handles, result_labels = [], []
    for handle, label in zip(handles, labels, strict=True):
        role, pair = getattr(handle, "_mudplot_pair", (None, None))
        if role == "range" and pair in owned:
            continue
        key = getattr(handle, "_mudplot_legend_source", None)
        if key is None or key not in seen:
            result_handles.append(handle)
            result_labels.append(label)
            if key is not None:
                seen.add(key)
    return result_handles, result_labels


def link_texts(legend_artist, handles) -> None:
    """Point each legend entry's text at its own handle's href (SVG only).

    ``handles`` are the ones the legend was built from, in that order. The
    href travels with the handle (see ``mark_source``), so entries
    that read the same keep their own link, and an entry whose layer has no
    href stays plain. Matplotlib lays out one text per handle it has a
    handler for.
    """
    from ._render import _FMT, _LINT_TRACE, _set_url

    trace = _LINT_TRACE.get()
    if trace is None and _FMT.get() != "svg":
        return
    handler_map = legend_artist.get_legend_handler_map()
    entries = [
        handle
        for handle in handles
        if legend_artist.get_legend_handler(handler_map, handle) is not None
    ]
    if trace is not None:
        trace.legends.append((legend_artist, entries))
        if _FMT.get() != "svg":
            return
    for text, handle in zip(legend_artist.get_texts(), entries, strict=True):
        _set_url(text, getattr(handle, "_mudplot_legend_href", None))


def collect(ax, ax2=None, guide_collector=None) -> LegendEntries:
    """Every legend entry of a finished panel, without those a shared guide owns."""
    handles, labels = unique_handles(*raw_handles(ax, ax2))
    if guide_collector is not None:
        local = [
            (handle, label)
            for handle, label in zip(handles, labels, strict=True)
            if not getattr(handle, "_mudplot_shared_raw_handle", False)
        ]
        handles, labels = map(list, zip(*local, strict=True)) if local else ([], [])
    return LegendEntries(
        handles,
        labels,
        {
            **getattr(ax, "_mudplot_legend_handlers", {}),
            **getattr(ax2, "_mudplot_legend_handlers", {}),
        },
        ax2 if ax2 is not None and ax2.has_data() else ax,
    )


def legend_kwargs(config, *, fig) -> tuple[dict, bool]:
    """Build ax.legend() placement kwargs, honouring a dragged/explicit
    ``bbox_to_anchor`` override in figure-fraction coordinates (independent
    of the axes' own position, so it stays put if the axes later resize).

    Returns ``(kwargs, auto_margin)``: ``auto_margin`` tells the caller
    whether canvas space must be reserved for this legend. An
    explicit ``bbox_to_anchor`` (e.g. dragged in the interactive editor) is
    trusted as-is -- the user may deliberately want it overlapping the plot
    -- so only the named "outside ..." locations get automatic margin.
    """
    if config.bbox_to_anchor is not None:
        kw = {
            "loc": "center",
            "bbox_to_anchor": tuple(config.bbox_to_anchor),
            "bbox_transform": fig.transFigure,
        }
        auto = False
    else:
        # "direct" reaches this function only as its ordinary fallback.
        location = "best" if config.location == "direct" else config.location
        kw = dict(_OUTSIDE.get(location, {"loc": location}))
        auto = location in _OUTSIDE
    if config.ncols is not None:
        kw.pop("ncol", None)
        kw["ncols"] = config.ncols
    return kw, auto


def draw_ordinary(ax, ax2, entries: LegendEntries, config):
    """Draw the panel's own legend: inside, outside or where it was dragged."""
    kw, auto_margin = legend_kwargs(config, fig=ax.figure)
    handlers = entries.handlers
    if config.handler is not None:
        from ._legend_style import legend_handlers

        handlers = legend_handlers(entries.handles, config, handlers)
    if handlers:
        kw["handler_map"] = handlers
    legend = entries.owner.legend(
        entries.handles,
        entries.labels,
        title=config.title,
        frameon=config.frame,
        **kw,
    )
    legend._mudplot_auto_margin = auto_margin
    if ax2 is not None and auto_margin and config.location == "outside right":
        legend._mudplot_secondary_axis = ax2
    link_texts(legend, entries.handles)
    return legend


def panel_legend(ax, ax2, panel, spec, guide_collector=None) -> None:
    """Record the panel's entries and draw its legend unless another owner does.

    Order of ownership: named shared guides, the figure's shared legend, a hidden
    legend, a dragged position, direct labels, then an ordinary or outside legend.
    """
    entries = collect(ax, ax2, guide_collector)
    ax._mudplot_legend_entries = entries
    config = panel.legend
    if not entries.handles or spec.shared_legend is not None or not config.show:
        return
    draw_ordinary(ax, ax2, entries, config)


def shared_legend(fig, spec, axes) -> None:
    """Draw ``spec.shared_legend`` from the recorded entries of every panel."""


def place(fig, pad_px: float) -> bool:
    """Recompute positions and margins of automatic legends; True if any moved.

    Reads measurements of the last draw. Each position follows from them alone, so
    repeated calls settle instead of adding up.
    """
    moved = _align_secondary(fig, pad_px)
    return _reserve_margins(fig, pad_px) or moved


def _align_secondary(fig, pad_px: float) -> bool:
    from matplotlib.transforms import ScaledTranslation

    renderer = fig.canvas.get_renderer()
    moved = False
    for ax in native_axes(fig):
        legend = ax.get_legend()
        secondary = getattr(legend, "_mudplot_secondary_axis", None)
        if legend is None or secondary is None or ax.bbox.width <= 0:
            continue
        texts = [
            secondary.yaxis.label,
            secondary.yaxis.get_offset_text(),
            *secondary.get_yticklabels(),
        ]
        edge = max(
            (
                text.get_window_extent(renderer).x1
                for text in texts
                if text.get_visible() and text.get_text()
            ),
            default=ax.bbox.x1,
        )
        shift = edge + pad_px - legend.get_window_extent(renderer).x0
        if shift > 1:
            # Keep the decoration gap physical while constrained layout resizes axes.
            offset = (edge + pad_px - ax.bbox.x1) / fig.dpi
            transform = ax.transAxes + ScaledTranslation(offset, 0, fig.dpi_scale_trans)
            legend.set_bbox_to_anchor((1, 0.5), transform=transform)
            moved = True
    return moved


def _reserve_margins(fig, pad_px: float) -> bool:
    """Shrink the layout rectangle where an automatic legend leaves the canvas."""
    from matplotlib.layout_engine import TightLayoutEngine

    from ._shared_guides import shared_guide_bounds

    engine = fig.get_layout_engine()
    if engine is None:
        return False
    renderer = fig.canvas.get_renderer()
    fig_w, fig_h = fig.bbox.width, fig.bbox.height
    old = getattr(fig, "_mudplot_layout_rect", (0.0, 0.0, 1.0, 1.0))
    left, bottom, right, top = old
    for ax in native_axes(fig):
        legend = ax.get_legend()
        if legend is None or not getattr(legend, "_mudplot_auto_margin", False):
            continue
        bb = legend.get_window_extent(renderer).transformed(fig.transFigure.inverted())
        # Overflow is measured at the current rectangle; half a pixel is rounding.
        slack_x, slack_y = 0.5 / fig_w, 0.5 / fig_h
        if bb.x1 > 1 + slack_x:
            right = min(right, old[2] - (bb.x1 - 1) - pad_px / fig_w)
        if bb.x0 < -slack_x:
            left = max(left, old[0] - bb.x0 + pad_px / fig_w)
        if bb.y1 > 1 + slack_y:
            top = min(top, old[3] - (bb.y1 - 1) - pad_px / fig_h)
        if bb.y0 < -slack_y:
            bottom = max(bottom, old[1] - bb.y0 + pad_px / fig_h)
    guides = shared_guide_bounds(fig, renderer, pad_px)
    left, bottom = max(left, guides[0]), max(bottom, guides[1])
    right, top = min(right, guides[2]), min(top, guides[3])
    rect = (left, bottom, right, top)
    if (
        right <= left
        or top <= bottom
        or max(abs(a - b) for a, b in zip(rect, old, strict=True))
        <= 1 / max(fig_w, fig_h)
    ):
        return False
    fig._mudplot_layout_rect = rect
    engine.set(
        rect=rect
        if isinstance(engine, TightLayoutEngine)
        else (left, bottom, right - left, top - bottom)
    )
    return True
