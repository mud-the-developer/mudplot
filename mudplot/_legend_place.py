"""Panel and figure legends: what they list, who draws them, and where they sit."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, cast

from ._layout_render import native_axes
from ._series_style import unlisted_layers
from .theme import _raw_legend_source

# Axes fractions only name the side; the distance is measured, see ``place``.
_OUTSIDE = {
    "outside right": {"loc": "center left", "bbox_to_anchor": (1, 0.5)},
    "outside top": {"loc": "lower center", "bbox_to_anchor": (0.5, 1)},
    "outside bottom": {"loc": "upper center", "bbox_to_anchor": (0.5, 0)},
}
_GAP_PT = 2.0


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

    Citation and href are recorded on the handle rather than looked up by visible
    label, so they survive deduplication, twin-axis merging and any legend
    order. The source key lets repeated raw series collapse to one entry.
    ``colors`` is the panel's ``SeriesColors``: a curve and the range that
    describes it share one entry, which the curve owns.
    """
    from ._render import _LINT_TRACE, _legend_source

    drawn = [handle for handle in handles if id(handle) not in previous]
    for handle in drawn:
        handle._mudplot_layer_type = layer.type
        handle._mudplot_source = _legend_source(layer, handle.get_label())
    if (
        (trace := _LINT_TRACE.get()) is not None
        and layer.group is None
        and len(drawn) == 1
        and layer.semantics is None
    ):
        trace.source(drawn[0])
    key = _raw_legend_source(layer)
    if key is not None:
        for handle in drawn:
            handle._mudplot_legend_source = key
    if colors is None:
        return
    pair = colors.pair()
    for handle in drawn:
        handle._mudplot_layer_index = colors.layer
        if pair is not None:
            handle._mudplot_pair = pair


def unique_handles(handles, labels):
    """Drop repeats of one raw series and ranges whose curve has the same name."""
    pairs = [getattr(handle, "_mudplot_pair", (None, None)) for handle in handles]
    # Two layers that share a source still mark it apart in a PGF label.
    names = [entry_name(None, label)[0] for label in labels]
    named = {
        (owner, name)
        for (role, owner), name in zip(pairs, names, strict=True)
        if role == "centre"
    }
    seen = set()
    result_handles, result_labels = [], []
    for handle, label, name, (role, owner) in zip(
        handles, labels, names, pairs, strict=True
    ):
        if role == "range" and (owner, name) in named:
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
    from ._render import _FMT, _LINT_TRACE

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
        link_text(text, handle)


def link_text(text, handle) -> None:
    """Make a written name the link of its legend entry (SVG only)."""
    from ._render import _set_url

    source = getattr(handle, "_mudplot_source", None)
    _set_url(text, None if source is None else source[1])


def collect(ax, ax2=None, guide_collector=None, without=()) -> LegendEntries:
    """Every legend entry of a finished panel, without those a shared guide owns.

    ``without`` are the indexes of layers that need no entry.
    """
    handles, labels = unique_handles(*raw_handles(ax, ax2))
    local = [
        (handle, label)
        for handle, label in zip(handles, labels, strict=True)
        if getattr(handle, "_mudplot_layer_index", None) not in without
        and (
            guide_collector is None
            or not getattr(handle, "_mudplot_shared_raw_handle", False)
        )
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
        if auto:
            kw["borderaxespad"] = 0
    if config.ncols is not None:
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
    if auto_margin:
        _prepare_outside(legend, config.location, repack=config.ncols is None)
    elif entries.owner is not ax:
        _avoid_data_of(legend, [ax, ax2])
    link_texts(legend, entries.handles)
    return legend


def _avoid_data_of(legend, axes) -> None:
    """Let "best" look at the marks of both y axes, not only of the legend's own."""
    own = getattr(legend, "_auto_legend_data", None)
    if own is None:
        return

    def data(*renderer):
        parent, found = legend.parent, ([], [], [])
        try:
            for ax in axes:
                legend.parent = ax
                for known, more in zip(found, own(*renderer), strict=True):
                    known.extend(more)
        finally:
            legend.parent = parent
        return found

    legend._auto_legend_data = data


def _prepare_outside(legend, side: str, *, repack: bool) -> None:
    """Leave the legend out of the layout until its place has been measured."""
    legend._mudplot_outside = side
    legend._mudplot_columns = None
    legend._mudplot_rows = None
    if repack:
        columns = legend.get_children()[0].get_children()[1].get_children()
        legend._mudplot_rows = [
            entry for column in columns for entry in column.get_children()
        ]
    legend.set_in_layout(False)


def panel_legend(ax, ax2, panel, spec, guide_collector=None) -> None:
    """Record the panel's entries and draw its legend unless another owner does.

    Order of ownership: named shared guides, the figure's shared legend, a hidden
    legend, a dragged position, direct labels, then an ordinary or outside legend.
    """
    domain = getattr(ax.xaxis, "_mudplot_bar_domain", None)
    entries = collect(ax, ax2, guide_collector, unlisted_layers(spec, panel, domain))
    ax._mudplot_legend_entries = entries
    config = panel.legend
    if (
        not entries.handles
        or spec.shared_legend is not None
        or not config.show
        or wants_direct(config)
    ):
        return
    draw_ordinary(ax, ax2, entries, config)


def wants_direct(config) -> bool:
    """Names go beside their curves, unless the legend was dragged somewhere."""
    return config.show and config.location == "direct" and config.bbox_to_anchor is None


def entry_name(handle, label: str) -> tuple[str, tuple | None]:
    """The name a reader sees and the sources behind it, in any file format."""
    from ._render import _FMT, split_references

    if _FMT.get() == "pgf":  # Its labels carry their references themselves.
        return split_references(label)
    return label, getattr(handle, "_mudplot_source", None)


def _look(handle) -> tuple:
    """What tells two legend keys apart; sizes and widths do not."""
    import numpy as np
    from matplotlib.collections import PathCollection
    from matplotlib.colors import to_hex, to_rgba

    if isinstance(handle, tuple):  # Bars, error bars and their like.
        return (type(handle).__name__, *map(_look, handle[:1]))
    look: list = [type(handle).__name__]
    for name in ("color", "facecolor", "edgecolor", "markerfacecolor"):
        getter = getattr(handle, f"get_{name}", None)
        if getter is None:
            continue
        value = getter()
        # A collection has one colour row per mark; its key shows the first.
        if isinstance(value, np.ndarray) and value.ndim == 2:
            value = value[0] if len(value) else "none"
        rgba = to_rgba(cast(Any, value), handle.get_alpha())
        look.append(to_hex(rgba, keep_alpha=True))
    look += [
        getattr(handle, f"get_{name}")()
        for name in ("marker", "hatch")
        if hasattr(handle, f"get_{name}")
    ]
    if isinstance(handle, PathCollection):
        path = handle.get_paths()[0] if handle.get_paths() else None
        look.append(
            None if path is None else np.asarray(path.vertices).round(6).tobytes()
        )
    elif hasattr(handle, "get_marker"):
        look.append(handle.get_linestyle())
    return tuple(map(str, look))


def _figure_entries(axes) -> list[list[tuple[Any, str]]]:
    """Entries of all panels in first-seen order, each with all of its handles.

    One name and look is one entry, and the handle with a source speaks for it. Panels
    that give it different sources keep an entry each, so none is lost.
    """
    found: dict[tuple, dict] = {}
    for ax in axes:
        entries = ax._mudplot_legend_entries
        for handle, label in zip(entries.handles, entries.labels, strict=True):
            name, source = entry_name(handle, label)
            sources = found.setdefault((name, _look(handle)), {})
            sources.setdefault(source, []).append((handle, label))
    result = []
    for sources in found.values():
        plain = sources.pop(None, [])
        first, *others = sources.values() or ([],)
        result += [[*first, *plain], *others]
    return result


def shared_legend(fig, spec, axes) -> None:
    """Draw ``spec.shared_legend`` from the recorded entries of every panel."""
    config = spec.shared_legend
    if config is None:
        return
    entries = _figure_entries(axes)
    if not entries:
        return
    from ._legend_style import legend_handlers

    handles, labels = map(list, zip(*(same[0] for same in entries), strict=True))
    handlers: dict = {}
    for ax in axes:
        handlers.update(ax._mudplot_legend_entries.handlers)
    dragged = config.bbox_to_anchor is not None
    legend = fig.legend(
        handles,
        labels,
        loc="center" if dragged else _SHARED[config.location],
        bbox_to_anchor=tuple(config.bbox_to_anchor) if dragged else (0.5, 0.5),
        bbox_transform=fig.transFigure,
        borderaxespad=0,
        title=config.title,
        frameon=config.frame,
        ncols=1,
        handler_map=legend_handlers(handles, config, handlers) or None,
    )
    legend._mudplot_auto_margin = not dragged
    # Every artist an entry speaks for, so a check can name all of them.
    legend._mudplot_entry_handles = [[handle for handle, _ in same] for same in entries]
    _prepare_outside(legend, config.location, repack=True)
    renderer = fig.canvas.get_renderer()
    width, height = fig.bbox.size - 2 * _GAP_PT * fig.dpi / 72
    if config.ncols is not None:
        _pack(legend, min(config.ncols, len(handles)))
    elif config.location == "outside right":
        _fit_height(legend, height, width / 2, renderer)
    else:
        _fit_width(legend, width, renderer)
    fig._mudplot_shared_legend = legend
    link_texts(legend, handles)


_SHARED = {
    "outside top": "upper center",
    "outside bottom": "lower center",
    "outside right": "center right",
}


def _pack(legend, columns: int) -> None:
    """Lay the entries out in rows that read from left to right."""
    from matplotlib.offsetbox import VPacker

    entries = legend._mudplot_rows
    if legend._mudplot_columns == columns:
        return
    legend._mudplot_columns = columns
    # Legend offers no public way to change its columns after it exists.
    table = legend.get_children()[0].get_children()[1]
    sep = legend.labelspacing * legend._fontsize
    table._children = [
        VPacker(pad=0, sep=sep, align="baseline", children=entries[first::columns])
        for first in range(columns)
    ]
    table.set_figure(legend.figure)
    legend.stale = True


def _fit_width(legend, limit: float, renderer) -> None:
    """The fewest rows that are no wider than ``limit``, evenly filled."""
    entries = legend._mudplot_rows
    title = legend.get_title()
    if title.get_text():
        pad = 2 * legend.borderpad * renderer.points_to_pixels(legend._fontsize)
        limit = max(limit, title.get_window_extent(renderer).width + pad)

    def fits(columns):
        _pack(legend, columns)
        return legend.get_window_extent(renderer).width <= limit

    # Columns only get fewer, so a layout that answers to the legend settles.
    most = legend._mudplot_columns or len(entries)
    columns = next((n for n in range(most, 1, -1) if fits(n)), 1)
    rows = -(-len(entries) // columns)
    fewest = -(-len(entries) // rows)
    _pack(legend, next((n for n in range(fewest, columns) if fits(n)), columns))


def _fit_height(legend, limit: float, widest: float, renderer) -> None:
    """One column, or more where it would be taller than ``limit``."""
    for columns in range(1, len(legend._mudplot_rows) + 1):
        _pack(legend, columns)
        box = legend.get_window_extent(renderer)
        if box.width > widest:
            break
        if box.height <= limit:
            return
    _pack(legend, 1)


def measured(fig, spec) -> bool:
    """Whether anything in the figure takes its place from the drawn decorations."""
    return (
        spec.shared_legend is not None
        or any(
            hasattr(ax, "_mudplot_tag_position")
            or hasattr(ax, "_mudplot_line_labels")
            or getattr(ax.get_legend(), "_mudplot_outside", None) is not None
            for ax in native_axes(fig)
        )
        or any(wants_direct(panel.legend) for panel in spec.panels)
    )


def place(fig, pad_px: float) -> bool:
    """Recompute positions and margins of tags and automatic legends.

    Reads measurements of the last draw. Each position follows from them alone, so
    repeated calls settle instead of adding up. True if anything moved.
    """
    from ._panel_tags import place as place_tags

    moved = place_tags(fig)
    renderer = fig.canvas.get_renderer()
    gap = _GAP_PT * fig.dpi / 72
    fresh = set()
    for ax in native_axes(fig):
        legend = ax.get_legend()
        if (
            getattr(legend, "_mudplot_outside", None) is not None
            and ax.bbox.width > 0
            and _place_outside(ax, legend, renderer, gap)
        ):
            fresh.add(legend)
    shared = getattr(fig, "_mudplot_shared_legend", None)
    if shared is not None and shared._mudplot_auto_margin:
        moved |= _place_shared(fig, shared, renderer, gap)
    return _reserve_margins(fig, pad_px, fresh) or moved or bool(fresh)


def tight(fig, pad_px: float) -> None:
    """Tight layout for 3-D axes, with room for tags and outside legends."""
    fig.tight_layout()
    for _ in range(3):
        if not place(fig, pad_px):
            return
        fig.tight_layout(rect=getattr(fig, "_mudplot_layout_rect", (0, 0, 1, 1)))


def _place_outside(owner, legend, renderer, gap: float) -> bool:
    """Put a panel's legend just beyond everything drawn on that side."""
    from ._panel_tags import decorated_box, set_offset

    ax = getattr(owner, "_mudplot_semantic_guide_axis", owner)
    frame = ax.bbox
    box = decorated_box(ax, renderer, legend)
    side = legend._mudplot_outside
    before = legend._mudplot_columns
    if side == "outside right":
        # Once: the legend takes its width from the panel it would be fitted to.
        if legend._mudplot_rows and before is None:
            _fit_height(legend, box.height, box.width / 2, renderer)
        height = legend.get_window_extent(renderer).height
        if height <= frame.height:
            # Beside the axes, so a wide title above them is not in the way.
            tag = getattr(ax, "_mudplot_tag_artist", None)
            without = (legend,) if tag is None else (legend, tag)
            box = decorated_box(ax, renderer, *without, beside=True)
        dx = box.x1 + gap - frame.x1
        dy = _centred(frame.y0, frame.y1, box.y0, box.y1, height)
    else:
        if legend._mudplot_rows:
            _fit_width(legend, box.width, renderer)
        width = legend.get_window_extent(renderer).width
        dx = _centred(frame.x0, frame.x1, box.x0, box.x1, width)
        dy = (
            box.y1 + gap - frame.y1
            if side == "outside top"
            else box.y0 - gap - frame.y0
        )
    anchor = _OUTSIDE[side]["bbox_to_anchor"]
    moved = set_offset(
        legend, ax, dx, dy, lambda where: legend.set_bbox_to_anchor(anchor, where)
    )
    legend.set_in_layout(True)
    return moved or legend._mudplot_columns != before


def _centred(low, high, outer_low, outer_high, size) -> float:
    """Shift from the centre of the axes that keeps ``size`` over its own panel."""
    middle = (low + high) / 2
    if size >= outer_high - outer_low:
        return (outer_low + outer_high) / 2 - middle
    return min(max(middle, outer_low + size / 2), outer_high - size / 2) - middle


def _place_shared(fig, legend, renderer, gap: float) -> bool:
    """Put the figure's legend at its edge, next to a title or a named guide."""
    from matplotlib.transforms import Bbox

    side = legend._mudplot_outside
    canvas = fig.bbox
    span = Bbox.union([ax.bbox for ax in _movable(fig)])
    title = fig._suptitle
    title = None if title is None or not title.get_text() else title
    taken = [
        artist.get_tightbbox(renderer)
        for artist in getattr(fig, "_mudplot_shared_guide_artists", ())
        if artist._mudplot_shared_guide_side == side
    ]
    width, height = legend.get_window_extent(renderer).size
    if side == "outside right":
        x = min([canvas.x1, *(box.x0 for box in taken)]) - gap
        y = min(
            max((span.y0 + span.y1) / 2, canvas.y0 + gap + height / 2),
            canvas.y1 - gap - height / 2,
        )
    else:
        # Under a figure title the legend shares its centre, else that of the axes.
        middle = (span.x0 + span.x1) / 2
        if title is not None:
            box = title.get_window_extent(renderer)
            middle = (box.x0 + box.x1) / 2
            if side == "outside top":
                taken.append(box)
        x = min(max(middle, canvas.x0 + gap + width / 2), canvas.x1 - gap - width / 2)
        y = (
            min([canvas.y1, *(box.y0 for box in taken)]) - gap
            if side == "outside top"
            else max([canvas.y0, *(box.y1 for box in taken)]) + gap
        )
    old = getattr(legend, "_mudplot_offset", None)
    if old is not None and max(abs(old[0] - x), abs(old[1] - y)) <= 0.5:
        return False
    legend._mudplot_offset = x, y
    legend.set_bbox_to_anchor((x / canvas.width, y / canvas.height), fig.transFigure)
    return True


def _movable(fig) -> list:
    """Axes that the layout places; a named guide keeps its own strip."""
    fixed = {id(a) for a in getattr(fig, "_mudplot_shared_guide_artists", ())}
    return [ax for ax in native_axes(fig) if id(ax) not in fixed]


def _shared_legend_rect(fig, renderer, pad_px: float, old) -> tuple:
    """The layout rectangle ``old``, moved until the panels just clear the legend.

    The distance is measured: each layout engine adds its own space for the figure
    title and around the panels.
    """
    from matplotlib.transforms import Bbox

    legend = getattr(fig, "_mudplot_shared_legend", None)
    if legend is None or not legend._mudplot_auto_margin:
        return old
    panels = [ax.get_tightbbox(renderer) for ax in _movable(fig)]
    panels = Bbox.union([box for box in panels if box is not None])
    box = legend.get_window_extent(renderer)
    width, height = fig.bbox.size
    left, bottom, right, top = old
    if legend._mudplot_outside == "outside right":
        right += (box.x0 - pad_px - panels.x1) / width
    elif legend._mudplot_outside == "outside bottom":
        bottom += (box.y1 + pad_px - panels.y0) / height
    else:
        top += (box.y0 - pad_px - panels.y1) / height
    return left, bottom, right, top


def _reserve_margins(fig, pad_px: float, fresh) -> bool:
    """Shrink the layout rectangle where an automatic legend leaves the canvas.

    The layout has not answered yet to the legends in ``fresh``; they wait a pass.
    """
    from matplotlib.layout_engine import PlaceHolderLayoutEngine, TightLayoutEngine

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
        if (
            legend is None
            or legend in fresh
            or not getattr(legend, "_mudplot_auto_margin", False)
        ):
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
    for strip in (
        shared_guide_bounds(fig, renderer, pad_px),
        _shared_legend_rect(fig, renderer, pad_px, old),
    ):
        left, bottom = max(left, strip[0]), max(bottom, strip[1])
        right, top = min(right, strip[2]), min(top, strip[3])
    rect = (left, bottom, right, top)
    if (
        right <= left
        or top <= bottom
        or max(abs(a - b) for a, b in zip(rect, old, strict=True))
        <= 1 / max(fig_w, fig_h)
    ):
        return False
    fig._mudplot_layout_rect = rect
    if isinstance(engine, PlaceHolderLayoutEngine):  # ``tight`` passes it on.
        return True
    engine.set(
        rect=rect
        if isinstance(engine, TightLayoutEngine)
        else (left, bottom, right - left, top - bottom)
    )
    return True
