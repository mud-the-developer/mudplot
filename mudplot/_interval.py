"""Supplied estimates with their bounds beside categories or positions.

One prepared result serves validation, the category axis and the drawing. Nothing is
estimated here: bounds are absolute columns, a symmetric error, or absent.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import pairwise
from typing import Any

from ._ecdf import finite_number
from ._native_bars import BarRows, _bar_has_ink, bar_offsets, position_bars
from ._semantics import categorical, category_key, raw_key
from ._stat import is_missing
from .spec import AxisSpec, BarGeometrySpec, IntervalSpec

_SPAN = 0.5  # of a category slot, so that the groups of one category read together


@dataclass
class Point:
    at: float
    value: float | None  # None breaks a connecting line
    low: float | None = None
    high: float | None = None
    raw: float | None = None  # as supplied, so integers keep every digit


@dataclass
class IntervalRows:
    cfg: IntervalSpec
    pos_axis: AxisSpec
    val_axis: AxisSpec
    horizontal: bool
    categories: list
    positions: dict
    points: dict
    groups: list
    spacing: float
    apart: bool
    # A list down the page starts at the top; bars on the same axis overrule it.
    top_down: bool
    shift = 0.0


def _numbers(columns, name, axis):
    from ._native_geometry import _defined_column, coordinates

    column = _defined_column(columns, name)
    missing = [is_missing(value) for value in column]
    if any(
        not gone and not finite_number(value)
        for value, gone in zip(column, missing, strict=True)
    ):
        raise ValueError(
            f"interval column {name!r} needs finite numbers or missing cells"
        )
    return coordinates(
        [None if gone else value for value, gone in zip(column, missing, strict=True)],
        axis,
    )


def intervals(columns, layer, panel, ids) -> IntervalRows:
    from ._native_geometry import (
        _defined_column,
        _value_axes,
        check_coordinate,
        cohorts,
        coordinates,
    )

    cfg = layer.interval
    if not isinstance(cfg, IntervalSpec) or cfg.orient not in ("v", "h"):
        raise ValueError("interval needs an IntervalSpec with orient v or h")
    if type(cfg.connect) is not bool:
        raise ValueError("interval connect must be true or false")
    if cfg.dodge is not None and (
        not finite_number(cfg.dodge) or not 0 <= cfg.dodge < 1
    ):
        raise ValueError("interval dodge must be a fraction in [0, 1)")
    if layer.xerr is not None or layer.error_magnitudes is not None:
        raise ValueError("interval takes y_lower/y_upper or yerr, not other errors")
    if (layer.y_lower is None) != (layer.y_upper is None):
        raise ValueError("interval needs both y_lower and y_upper")
    if layer.y_lower is not None and layer.yerr is not None:
        raise ValueError("interval takes either y_lower/y_upper or yerr")
    horizontal = cfg.orient == "h"
    axes = _value_axes(layer, panel)
    pos_axis, val_axis = axes[::-1] if horizontal else axes
    if val_axis.temporal is not None:
        raise ValueError("interval values need a number axis, not dates")
    category = _defined_column(columns, layer.x)
    values = _numbers(columns, layer.y, val_axis)
    if layer.yerr is not None:
        errors = _numbers(columns, layer.yerr, AxisSpec())
        if any(error is not None and error < 0 for error in errors):
            raise ValueError("interval yerr must not be negative")
        lows, highs = (
            [
                None if v is None or e is None else v + sign * e
                for v, e in zip(values, errors, strict=True)
            ]
            for sign in (-1, 1)
        )
    elif layer.y_lower is not None:
        lows = _numbers(columns, layer.y_lower, val_axis)
        highs = _numbers(columns, layer.y_upper, val_axis)
    else:
        lows = highs = [None] * len(values)
    groups = cohorts(columns, layer, ids)
    if len(groups) > 64:
        raise ValueError("intervals support at most 64 groups")
    named = {i for _, rows in groups for i in rows if not is_missing(category[i])}
    shown = [category[i] for i in ids if i in named]
    if cfg.order is not None:
        keys = [category_key(value) for value in cfg.order]
        listed = set(keys)
        present = {category_key(value) for value in category if not is_missing(value)}
        if not keys or len(listed) != len(keys):
            raise ValueError("interval order must list each category once")
        if all(finite_number(value) for value in category if not is_missing(value)):
            raise ValueError("interval order needs text categories; numbers keep place")
        if not listed & present:
            raise ValueError("interval order matches no category of the data")
        named = {i for i in named if category_key(category[i]) in listed}
        shown = list(cfg.order)
    written = columns[layer.y]
    points = {}
    for i in named:
        value, low, high = values[i], lows[i], highs[i]
        if value is not None:
            if (low is None) != (high is None):
                raise ValueError(f"interval row {i} has only one bound")
            if low is not None and not low <= value <= high:
                raise ValueError(f"interval row {i} has its value outside the bounds")
            for bound in (low, high):
                if bound is not None:
                    check_coordinate(bound, val_axis.scale)
        else:
            low = high = None  # without an estimate there is nothing to bound
        points[i] = (value, low, high, written[i])
    # Groups that are the categories themselves have nothing beside them.
    apart = len(groups) > 1 and layer.group != layer.x
    spacing = 1.0
    if apart and cfg.dodge and pos_axis.scale == "linear":
        # Over every facet, so that they agree, but only where a chosen group stands.
        chosen = None if layer.hue_order is None else set(map(raw_key, layer.hue_order))
        places = [
            value
            for value, level in zip(category, columns[layer.group], strict=True)
            if not is_missing(value)
            and not is_missing(level)
            and (chosen is None or raw_key(level) in chosen)
        ]
        counted = pos_axis.temporal is not None or all(map(finite_number, places))
        at: list[Any] = coordinates(places, pos_axis) if counted else []
        steps = (b - a for a, b in pairwise(sorted(set(at))))
        spacing = min(steps, default=spacing)
    return IntervalRows(
        cfg,
        pos_axis,
        val_axis,
        horizontal,
        shown,
        {i: category[i] for i in ids if i in named},
        points,
        groups,
        spacing,
        apart,
        horizontal,
    )


# Supplied marks that share the category slots of their axis.
PLACED = (BarRows, IntervalRows)


def position(rows, domain, spec, pi, li, pending):
    """Admit supplied marks, including shifts across a scale boundary."""
    if isinstance(rows, BarRows):
        return position_bars(rows, domain)
    prepared = position_intervals(rows, domain)
    if rows.pos_axis.scale not in ("log", "logit"):
        return prepared

    panel = spec.panels[pi]

    def places(index):
        from ._facet import panel_columns
        from ._series_style import present_groups

        if (pi, index) in pending:
            return pending[pi, index].places()
        # Raw bars on nonlinear axes have fixed width. Explicit orders reserve
        # even empty slots; otherwise only groups with a complete point count.
        bar = panel.layers[index]
        columns = panel_columns(spec.data.columns, panel)
        levels = bar.hue_order or present_groups(columns, bar, panel)
        span = 0.8 if bar.bar_width is None else bar.bar_width
        _, offsets = bar_offsets(len(levels), span, bar.group != bar.x)
        if bar.hue_order is not None:
            return dict(zip(map(raw_key, levels), offsets, strict=True))
        by_level = dict(zip(levels, offsets, strict=True))
        return {
            raw_key(key): by_level[key]
            for key in columns[bar.group]
            if key in by_level and not is_missing(key)
        }

    return on_bars(prepared, panel, panel.layers[li], places)


def position_intervals(rows: IntervalRows, domain):
    """Place every point; return ``(rows, [(level, offset, points), ...])``.

    Points stand at their category; ``offset`` moves a whole group beside it.
    """
    from ._native_geometry import check_coordinate, coordinates

    cfg, groups = rows.cfg, rows.groups
    spacing = 1.0 if domain is not None else rows.spacing
    if domain is not None:
        if rows.pos_axis.scale != "linear":
            raise ValueError("interval categories need a linear position axis")
        slots = {
            i: domain.slot(category_key(raw))
            for i, raw in rows.positions.items()
            if rows.points[i][0] is not None or categorical(raw)
        }
        at = {i: domain.place(slot) + domain.tick_offset for i, slot in slots.items()}
        domain.filled |= {
            slot for i, slot in slots.items() if rows.points[i][0] is not None
        }
    else:
        placed = coordinates(rows.positions.values(), rows.pos_axis)
        at = dict(zip(rows.positions, placed, strict=True))
    step = 0.0
    if rows.apart and cfg.dodge is not None:
        if rows.pos_axis.scale != "linear" and cfg.dodge:
            raise ValueError("interval dodge needs a linear position axis")
        step = cfg.dodge * spacing / (len(groups) - 1)
    elif rows.apart and domain is not None:
        step = _SPAN / len(groups)
    # The first group leads in reading order: left, or on top of a list.
    if rows.horizontal and (domain is None or domain.top_down):
        step = -step
    result = []
    for index, (key, members) in enumerate(groups):
        offset = (index - (len(groups) - 1) / 2) * step
        points = []
        for i in members:
            if i not in at:
                continue
            value = rows.points[i][0]
            base = at[i]
            if base is None or (value is None and not cfg.connect):
                continue
            check_coordinate(base + offset, rows.pos_axis.scale)
            points.append(Point(base, *rows.points[i]))
        if cfg.connect:
            points = _joined(points, domain)
        result.append((key, offset, points))
    return rows, result


def on_bars(prepared, panel, layer, places):
    """Move the groups of an interval layer onto the bars that carry them.

    ``places(index)`` gives the centres of one bar layer. Only centred bars with the
    same groups on the same positions count. The one layer with the same values
    decides before the others; layers that disagree leave the intervals alone.
    """
    if layer.group is None or layer.interval.dodge is not None:
        return prepared
    kind = "barh" if layer.interval.orient == "h" else "bar"
    found = {
        index: bar.y == layer.y
        for index, bar in enumerate(panel.layers)
        if bar.type == kind
        and bar.group is not None
        and (bar.x, bar.group, bar.axis) == (layer.x, layer.group, layer.axis)
        and (
            (cfg := bar.bar_geometry) is None
            or (
                isinstance(cfg, BarGeometrySpec)
                and (cfg.multiple, cfg.align) == ("dodge", "center")
            )
        )
    }
    own = [index for index, same in found.items() if same]
    centres = [places(index) for index in (own if len(own) == 1 else found)]
    if not centres or any(other != centres[0] for other in centres):
        return prepared
    rows, groups = prepared
    from ._native_geometry import check_coordinate

    result = []
    for key, offset, points in groups:
        shift = centres[0].get(raw_key(key), offset)
        if shift != offset:
            for point in points:
                check_coordinate(point.at + shift, rows.pos_axis.scale)
        result.append((key, shift, points))
    return rows, result


def _joined(points, domain):
    """In axis order, with a break where a category between two points is absent."""
    points = sorted(points, key=lambda point: point.at)
    if domain is None:
        return points
    joined = points[:1]
    for before, point in pairwise(points):
        if point.at - before.at > 1.5:
            joined.append(Point((before.at + point.at) / 2, None))
        joined.append(point)
    return joined


def _draw_bounds(ax, container, at, bounds, horizontal) -> None:
    """Put the supplied bounds on the page; distances from the value round them."""
    import numpy as np

    _, caps, (ranges,) = container.lines
    for cap, ends in zip(caps, bounds, strict=True) if caps else ():
        (cap.set_xdata if horizontal else cap.set_ydata)(ends)
    corners = [(ends, at) if horizontal else (at, ends) for ends in bounds]
    segments = np.stack([np.column_stack(corner) for corner in corners], axis=1)
    ranges.set_segments(list(segments))
    ax.update_datalim(segments[np.isfinite(segments).all(axis=(1, 2))].reshape(-1, 2))


def _shows_end(bar) -> bool:
    """Whether a reader sees where a bar ends; a face needs some length for that."""
    outlined = bar.get_linewidth() > 0 and bar.get_edgecolor()[3] > 0
    return _bar_has_ink(bar) and (outlined or bar.get_width() * bar.get_height() != 0)


def drop_covered_marks(ax) -> None:
    """Keep automatic markers only where no bar of ``ax`` ends at the estimate."""
    import numpy as np
    from matplotlib.container import BarContainer

    found: dict[bool, list] = {True: [], False: []}
    for bars in ax.containers:
        if isinstance(bars, BarContainer):
            sideways = bars.orientation == "horizontal"
            for bar in filter(_shows_end, bars.patches):
                (x, y), wide, tall = bar.get_xy(), bar.get_width(), bar.get_height()
                found[sideways].append(
                    (y + tall / 2, tall, x + wide, wide)
                    if sideways
                    else (x + wide / 2, wide, y + tall, tall)
                )
    for line, horizontal in ax._mudplot_interval_marks:
        centres, widths, ends, lengths = np.array(found[horizontal]).reshape(-1, 4).T
        points = line.get_xydata()[:, ::-1] if horizontal else line.get_xydata()
        shown = np.flatnonzero(np.isfinite(points).all(axis=1))
        alone = []
        for index in shown:
            at, value = points[index]
            near = np.maximum(1e-6 * np.abs(widths), 4 * np.spacing(abs(at)))
            same = np.maximum(1e-9 * np.abs(lengths), 4 * np.spacing(abs(value)))
            if not ((abs(centres - at) <= near) & (abs(ends - value) <= same)).any():
                alone.append(int(index))
        if not alone:
            line.set_marker("none")
        elif len(alone) < len(shown):
            line.set_markevery(alone)


def draw_intervals(ax, layer, prepared, colors, theme, layer_slot) -> None:
    import numpy as np

    from ._light_edge import note_errors
    from ._render import _LINT_TRACE, _decorate_series_label
    from ._series_style import layer_cue, take_color
    from ._value_labels import label_points, label_size, texts
    from .theme import _error_strokes

    rows, groups = prepared
    trace = _LINT_TRACE.get()
    cycle = theme.redundant_encoding and (len(groups) > 1 or layer_slot is not None)
    width, cap_width = _error_strokes(layer, theme)
    size = 5 if layer.marker_size is None else layer.marker_size
    for index, (key, offset, points) in enumerate(groups):
        ink = take_color(colors, layer, key)
        if all(point.value is None for point in points):
            continue
        slot = index if layer_slot is None else layer_slot
        marker = layer.marker
        if marker is None:
            marker = layer_cue(theme, "markers", layer, key, slot, cycle) or "o"
        dash = "none"
        if rows.cfg.connect:
            dash = layer.line_style
            if dash is None:
                dash = layer_cue(theme, "line_styles", layer, key, slot, cycle) or "-"
        at = np.array([point.at for point in points]) + offset
        values = np.array(
            [np.nan if point.value is None else point.value for point in points]
        )
        # A point without bounds draws no range, not one of length zero.
        lows, highs = (
            np.array([np.nan if bound is None else bound for bound in side])
            for side in (
                [point.low for point in points],
                [point.high for point in points],
            )
        )
        bounded = np.isfinite(lows).any()
        errors = np.array([values - lows, highs - values]) if bounded else None
        container = ax.errorbar(
            *((values, at) if rows.horizontal else (at, values)),
            xerr=errors if rows.horizontal else None,
            yerr=None if rows.horizontal else errors,
            fmt="",
            marker=marker,
            linestyle=dash,
            label=_decorate_series_label(layer, key),
            color=ink,
            ecolor=layer.error_color,
            markersize=size,
            linewidth=layer.line_width,
            elinewidth=width,
            capsize=2.0 if layer.capsize is None else layer.capsize,
            capthick=cap_width,
            alpha=layer.alpha,
        )
        container._mudplot_estimates = np.column_stack(
            (values, at) if rows.horizontal else (at, values)
        )
        if bounded:
            _draw_bounds(ax, container, at, (lows, highs), rows.horizontal)
        if colors.on_bar(key) and not (layer.color or layer.error_color):
            note_errors(ax, container)
        own = layer.marker or (layer.native_style and layer.native_style.marker)
        if own is None:
            marks = ax.__dict__.setdefault("_mudplot_interval_marks", [])
            marks.append((container.lines[0], rows.horizontal))
        if trace is not None:
            trace.mark(key, container, layer.group is not None)
        if layer.native_style is not None:
            from ._components import apply_component_style

            apply_component_style(container.lines[0], layer.native_style)
        if layer.value_labels:
            label_points(
                ax,
                texts(layer, [None if p.value is None else p.raw for p in points]),
                at,
                values,
                lows,
                highs,
                radius=size / 2,
                horizontal=rows.horizontal,
                size=label_size(),
            )
