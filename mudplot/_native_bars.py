"""Supplied heights and literal wedge geometry, never estimates."""

import math
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from itertools import pairwise
from struct import pack, unpack

from ._components import BODY_FIELDS, _color, apply_component_style, style_issues
from ._ecdf import finite_number
from ._semantics import categorical, category_key, raw_key
from ._stat import is_missing
from .spec import AxisSpec, BarGeometrySpec, PieGeometrySpec
from .theme import _bar_outline, _bar_width

VALUE_FORMATS = {"g", ".0f", ".1f", ".2f"}


def _format_value(value, fmt):
    if type(value) is int:
        return str(value) if fmt == "g" else format(Decimal(value), fmt)
    return format(value, fmt)


def _body_styles(styles, n, kind):
    if styles is not None:
        if not isinstance(styles, (list, tuple)) or len(styles) != n:
            raise ValueError(
                f"{kind} styles need one optional entry per original source row"
            )
        for item in styles:
            if item is not None:
                issues = style_issues(item, BODY_FIELDS, f"{kind} style", kind)
                if issues:
                    raise ValueError("; ".join(issues))
    return styles


def _texts(values, n, name):
    if (
        not isinstance(values, (list, tuple))
        or len(values) != n
        or any(
            value is not None and (not isinstance(value, str) or len(value) > 256)
            for value in values
        )
    ):
        raise ValueError(
            f"{name} need one bounded text or null per original source row"
        )
    return values


def default_width(column, axis: AxisSpec) -> float:
    """0.8 of a category slot, or of the smallest spacing of a number column.

    ``column`` is the whole source column, so every facet draws equal widths.
    Nonlinear and date axes keep 0.8 units.
    """
    if axis.temporal is not None or axis.scale != "linear":
        return 0.8
    found = set()
    for value in column:
        if is_missing(value):
            continue
        if not finite_number(value):
            return 0.8
        found.add(float(value))
    return 0.8 * min((b - a for a, b in pairwise(sorted(found))), default=1.0)


@dataclass
class BarRows:
    cfg: BarGeometrySpec
    width: float
    pos_axis: AxisSpec
    val_axis: AxisSpec
    # Every named category in source order, also where the value is missing.
    categories: list
    positions: dict
    values: list
    bottoms: list | None
    labels: list | tuple | None
    styles: list | tuple | None
    groups: list
    dodged: bool
    horizontal: bool
    top_down = False

    @property
    def shift(self) -> float:
        """From a slot's left edge to its tick, for edge-aligned bars."""
        return self.width / 2 if self.cfg.align == "edge" else 0.0


@dataclass
class _CategoryAxis:
    members: tuple[tuple[int, str], ...]
    ordinal_columns: set[str]
    slots: dict = field(default_factory=dict)
    supplied_count: int = 0
    tick_offset: float = 0.0
    has_bars: bool = False
    # Slots that hold a mark of a supplied layer.
    filled: set = field(default_factory=set)
    # Lists without bars read from the top, so slot 0 is the highest.
    top_down: bool = False

    @property
    def owner(self):
        return self.members[0]

    def slot(self, key):
        return self.slots.setdefault(key, len(self.slots))

    def place(self, slot: int) -> int:
        return self.supplied_count - 1 - slot if self.top_down else slot

    def raw_position(self, value):
        return self.place(self.slot(raw_key(value))) + self.tick_offset

    def claims(self, values):
        """Whether a raw column of another name holds one of these text categories.

        Such a column is categorical here even when its text looks numeric
        (``"02"`` is the category, not the number 2). Text that matches no
        category leaves the column to its caller's native reading.
        """
        limit = self.supplied_count
        return any(
            isinstance(value, str) and self.slots.get(("str", value), limit) < limit
            for value in values
        )

    def install_ticks(self, panel_axes):
        from matplotlib.ticker import FixedLocator

        index, role = self.owner
        ax = panel_axes[index]
        if role == "y2":
            ax = ax._mudplot_secondary_axis
        axis = ax.xaxis if role == "x" else ax.yaxis
        positions = [self.place(i) + self.tick_offset for i in self.slots.values()]
        # Points need half a slot beside them, and an empty first or last category
        # still belongs to the automatic view.
        half = 0.4 if self.has_bars else 0.5
        empty = [
            edge
            for slot, position in zip(self.slots.values(), positions, strict=True)
            if slot < self.supplied_count
            and not (self.has_bars and slot in self.filled)
            for edge in (position - half, position + half)
        ]
        if empty:
            ax.update_datalim(
                [(edge, edge) for edge in empty],
                updatex=role == "x",
                updatey=role != "x",
            )
            ax.autoscale_view(scalex=role == "x", scaley=role != "x")
        # Axis.set_ticks would expand explicitly configured view limits.
        axis.set_major_locator(FixedLocator(positions))
        axis.set_ticklabels([str(raw) for _, raw in self.slots])


def bar_domains(spec, pending):
    """Pool eligible categories in panel/layer/source order on each actual axis."""
    from ._layout import shared_groups, twin_value_groups

    if not pending:
        return
    axes = {}
    for role in ("x", "y"):
        for indices in shared_groups(spec, role):
            members = tuple((i, role) for i in indices)
            for member in members:
                axes[member] = members
    for group in twin_value_groups(spec):
        members = tuple(group)
        for member in members:
            axes[member] = members
    by_axis = defaultdict(list)
    for (pi, li), rows in pending.items():
        layer = spec.panels[pi].layers[li]
        axis = (pi, layer.axis if rows.horizontal else "x")
        linked = axes.get(axis)
        owner = linked[0] if linked is not None else axis
        by_axis[owner].append(((pi, li), layer.x, rows))
    for owner, members in by_axis.items():
        # A numeric-only subset of a mixed category column is still ordinal.
        # A different, genuinely numeric column on this axis stays numeric.
        ordinal = {
            column
            for _, column, rows in members
            if rows.pos_axis.temporal is None
            and any(not finite_number(value) for value in rows.categories)
        }
        joined = [
            (key, rows, column in ordinal and rows.pos_axis.temporal is None)
            for key, column, rows in members
        ]
        domain = None
        if ordinal:
            # Claim every slot first: a top-down list counts from the last one.
            domain = _CategoryAxis(axes.get(owner, (owner,)), ordinal)
            domain.top_down = all(rows.top_down for _, rows, joins in joined if joins)
            for _, rows, joins in joined:
                if joins:
                    domain.has_bars = domain.has_bars or isinstance(rows, BarRows)
                    if rows.categories and not domain.slots:
                        domain.tick_offset = rows.shift
                    for raw in rows.categories:
                        # A drawn row without a usable name is reported in place.
                        if categorical(raw):
                            domain.slot(category_key(raw))
            # Raw overlays may append ticks later, but cannot claim other columns.
            domain.supplied_count = len(domain.slots)
        for key, rows, joins in joined:
            yield key, rows, domain if joins else None


@dataclass(frozen=True)
class BarPlaces:
    """Room of one bar, and how far the bars of each group stand off their category."""

    pitch: float
    offsets: dict  # by ``raw_key`` of the group; all zero where groups share a place

    @property
    def dodged(self) -> bool:
        return any(self.offsets.values())


def bar_places(columns, bar, panel, ids, width=None) -> BarPlaces:
    """Where the bars of one layer stand, for themselves and for what sits on them.

    ``width`` overrides the span of a category. Invalid native bars raise
    ``ValueError``.
    """
    if bar.type == "bar" and bar.bar_geometry is None:
        width = bar.bar_width if width is None else width
        if width is None:
            width = default_width(columns.get(bar.x, ()), panel.x)
        series = _raw_series(columns, bar, panel, ids)
    else:
        rows = bars(columns, bar, panel, ids)
        width = rows.width
        series = [[raw_key(key)] for key, _ in rows.groups]
    # Groups that are the categories themselves have nothing beside them.
    count = 1 if bar.group == bar.x else max(len(series), 1)
    pitch = width / count
    return BarPlaces(
        pitch,
        {
            key: (index - (count - 1) / 2) * pitch if count > 1 else 0.0
            for index, keys in enumerate(series)
            for key in keys
        },
    )


def _raw_series(columns, bar, panel, ids) -> list:
    """Group keys of each raw bar series; a group without any value has none.

    Raw layers tell groups apart by equality, so ``True`` and ``1`` are one series.
    """
    if bar.group is None or bar.y not in columns:
        return []
    if bar.hue_order is not None:
        return [[raw_key(level)] for level in bar.hue_order]
    axis = panel.y2 if bar.axis == "y2" and panel.y2 is not None else panel.y
    dates, heights = panel.x.temporal is not None, axis.temporal is not None

    def drawn(at, height):
        if is_missing(at) or is_missing(height):
            return False
        try:
            return heights or math.isfinite(float(height))
        except (TypeError, ValueError, OverflowError):
            return False  # reported by the bars themselves

    series: dict = {}
    for row in ids:
        level = columns[bar.group][row]
        shown = drawn(columns[bar.x][row], columns[bar.y][row])
        if (dates or heights) and (is_missing(level) or not shown):
            continue  # a date axis drops such a row before it looks for groups
        keys, seen = series.get(level, ({}, False))
        keys[raw_key(level)] = None
        series[level] = keys, seen or shown
    return [list(keys) for keys, shown in series.values() if shown]


def group_offsets(columns, layer, panel, ids) -> dict | None:
    """Distance of each group's bars from their category, for an interval layer.

    ``None`` unless the bars with the same groups on the same positions agree; the one
    layer that also shows the same values decides before the others.
    """
    kind = "barh" if layer.interval.orient == "h" else "bar"
    found = [
        bar
        for bar in panel.layers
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
    ]
    own = [bar for bar in found if bar.y == layer.y]
    try:
        places = [
            bar_places(columns, bar, panel, ids).offsets
            for bar in (own if len(own) == 1 else found)
        ]
    except ValueError:
        return None  # the bars report this themselves
    if not places or any(offsets != places[0] for offsets in places):
        return None
    return places[0]


def bars(columns, layer, panel, ids):
    from ._native_geometry import (
        _defined_column,
        _durations,
        _value_axes,
        cohorts,
    )

    cfg = layer.bar_geometry if layer.bar_geometry is not None else BarGeometrySpec()
    if (
        not isinstance(cfg, BarGeometrySpec)
        or cfg.align not in ("center", "edge")
        or cfg.multiple not in ("dodge", "stack", "layer")
    ):
        raise ValueError("bar geometry requires named alignment and dodge/stack/layer")
    if cfg.labels is not None and cfg.value_format is not None:
        raise ValueError("choose a raw label column or height formatting, not both")
    if cfg.value_format is not None and cfg.value_format not in VALUE_FORMATS:
        raise ValueError("bar requires a named finite value format")
    if not finite_number(cfg.label_padding) or not 0 <= cfg.label_padding <= 72:
        raise ValueError("bar label padding requires 0..72 points")
    if any(
        getattr(layer, f) is not None
        for f in (
            "y_lower",
            "y_upper",
            "xerr",
            "yerr",
            "error_magnitudes",
            "error_color",
            "error_line_width",
            "capsize",
            "capthick",
        )
    ):
        raise ValueError(
            "typed bar geometry cannot combine with legacy bar uncertainty; add "
            "errorbar explicitly"
        )
    category = _defined_column(columns, layer.x)
    values = _defined_column(columns, layer.y)
    n = len(category)
    axs = _value_axes(layer, panel)
    horizontal = layer.type == "barh"
    pos_axis, val_axis = axs[::-1] if horizontal else axs
    widths = (
        default_width(category, pos_axis)
        if layer.bar_width is None
        else layer.bar_width
    )
    if not finite_number(widths) or widths <= 0:
        raise ValueError("native bar width must be finite and positive")
    if val_axis.temporal is not None:
        raise ValueError("typed bar heights require a numeric value axis")
    if pos_axis.temporal is not None and layer.bar_width is not None:
        widths = _durations([widths], pos_axis)[0]
    widths = float(widths)
    if not widths > 0:
        raise ValueError("native bar width collapses after clock conversion")
    if isinstance(cfg.bottom, str):
        bottoms = _defined_column(columns, cfg.bottom)
    elif finite_number(cfg.bottom):
        bottoms = None
    else:
        raise ValueError("bar bottom must be finite or name a source column")
    labels = (
        None
        if cfg.labels is None
        else _texts(_defined_column(columns, cfg.labels), n, "bar labels")
    )
    styles = _body_styles(cfg.styles, n, "bar")
    groups = cohorts(columns, layer, ids)
    if len(groups) > 64:
        raise ValueError("native bar supports at most 64 raw groups")
    eligible = {
        i
        for _, rows in groups
        for i in rows
        if not is_missing(category[i])
        and not is_missing(values[i])
        and (bottoms is None or not is_missing(bottoms[i]))
    }
    named = {i for _, rows in groups for i in rows if not is_missing(category[i])}
    return BarRows(
        cfg,
        widths,
        pos_axis,
        val_axis,
        [category[i] for i in ids if i in named],
        {i: category[i] for i in ids if i in eligible},
        values,
        bottoms,
        labels,
        styles,
        groups,
        # Groups that are the categories themselves have nothing beside them.
        cfg.multiple == "dodge" and len(groups) > 1 and layer.group != layer.x,
        horizontal,
    )


def position_bars(rows, domain):
    from ._native_geometry import check_coordinate, coordinates

    cfg, widths = rows.cfg, rows.width
    groups, pos_axis, val_axis = rows.groups, rows.pos_axis, rows.val_axis
    coord = {}
    if domain is not None:
        if pos_axis.scale != "linear":
            raise ValueError(
                "literal native category bars require a linear position axis"
            )
        local = set()
        for i, raw in rows.positions.items():
            slot = domain.slot(category_key(raw))
            local.add(slot)
            if len(local) > 64:
                raise ValueError("native bars support at most 64 raw categories")
            coord[i] = domain.place(slot) + (domain.tick_offset - rows.shift)
        domain.filled |= local
    else:
        values = coordinates(rows.positions.values(), pos_axis)
        coord = dict(zip(rows.positions, values, strict=True))
    values, bottoms = rows.values, rows.bottoms
    labels, styles = rows.labels, rows.styles
    stacked = cfg.multiple == "stack"
    dodged = rows.dodged
    pitch = widths / len(groups) if dodged else widths
    widths = _bar_width(pitch, dodged)
    result = []
    anchors = {}
    running = defaultdict(list)
    # Row that ends each stack, per category and sign.
    outermost = {}
    for group_no, (key, members) in enumerate(groups):
        seen = set()
        marks = []
        offset = (
            0.0
            if not dodged
            else pitch
            * (group_no - ((len(groups) - 1) / 2 if cfg.align == "center" else 0))
        )
        for i in members:
            coordinate = coord.get(i)
            if coordinate is None:
                continue
            position = coordinate + offset
            a = position - widths / 2 if cfg.align == "center" else position
            b = a + widths
            check_coordinate(a, pos_axis.scale)
            check_coordinate(b, pos_axis.scale)
            if not a < b:
                raise ValueError("native bar position width collapses")
            val = values[i]
            if not finite_number(val):
                raise ValueError("native bar height must be a finite signed number")
            val = float(val)
            base = check_coordinate(
                cfg.bottom if bottoms is None else bottoms[i], val_axis.scale
            )
            ident = coordinate if domain is None else category_key(rows.positions[i])
            if stacked:
                if ident in seen:
                    raise ValueError(
                        "stack requires at most one row for each raw group/category"
                    )
                seen.add(ident)
                if anchors.setdefault(ident, base) != base:
                    raise ValueError(
                        "stacked groups must share the same explicit bottom per "
                        "category"
                    )
                side = (ident, val < 0)
                base = check_coordinate(
                    math.fsum((base, *running[side])), val_axis.scale
                )
                running[side].append(val)
                outermost[side] = i
            limit = check_coordinate(base + val, val_axis.scale)
            if val and limit == base:
                raise ValueError("native bar height collapses at endpoint precision")
            text = (
                labels[i]
                if labels is not None
                else _format_value(values[i], cfg.value_format)
                if cfg.value_format is not None
                else None
            )
            marks.append(
                (i, position, base, val, text, None if styles is None else styles[i])
            )
        result.append((key, marks))
    return rows, widths, result, outermost


def pie(columns, layer, panel, ids):
    from ._native_geometry import _defined_column, _value_axes

    cfg = layer.pie_geometry
    if not isinstance(cfg, PieGeometrySpec):
        raise ValueError("pie geometry requires PieGeometrySpec")
    if (
        layer.axis != "y"
        or any(
            axis.temporal is not None or axis.scale != "linear"
            for axis in _value_axes(layer, panel)
        )
        or layer.group is not None
    ):
        raise ValueError(
            "typed pie requires primary linear Cartesian axes and ungrouped rows"
        )
    labels, raw = (_defined_column(columns, k) for k in (layer.x, layer.y))
    n = len(raw)
    if n > 64:
        raise ValueError("typed pie supports at most 64 supplied wedges")
    _body_styles(cfg.styles, n, "pie")
    if cfg.annotations is not None:
        _texts(cfg.annotations, n, "pie annotations")
    if any(
        type(getattr(cfg, k)) is not bool
        for k in ("counterclock", "normalize", "labels", "rotate_labels")
    ):
        raise ValueError("pie flags must be true or false")
    if (
        not all(
            finite_number(v)
            for v in (
                cfg.start_angle,
                cfg.radius,
                cfg.label_distance,
                cfg.value_distance,
            )
        )
        or not -360 <= cfg.start_angle <= 360
        or not 0 < cfg.radius <= 10
        or not 0 <= cfg.label_distance <= 2
        or not 0 <= cfg.value_distance <= 2
    ):
        raise ValueError(
            "pie angle/radius/label and value distances are outside finite bounds"
        )
    if (
        not isinstance(cfg.center, (list, tuple))
        or len(cfg.center) != 2
        or any(not finite_number(v) or abs(v) > 10 for v in cfg.center)
    ):
        raise ValueError("pie center must be two finite coordinates in [-10,10]")
    if cfg.width is not None and (
        not finite_number(cfg.width) or not 0 < cfg.width <= cfg.radius
    ):
        raise ValueError("pie wedge width must be positive and at most the radius")
    if cfg.explode is not None and (
        not isinstance(cfg.explode, (list, tuple))
        or len(cfg.explode) != n
        or any(not finite_number(v) or not 0 <= v <= 1 for v in cfg.explode)
    ):
        raise ValueError(
            "pie explode needs one finite fraction in [0,1] per source row"
        )
    if cfg.text_color is not None and not _color(cfg.text_color):
        raise ValueError("pie text_color requires hex/basic/cycle color")
    if cfg.text_size is not None and (
        not finite_number(cfg.text_size) or not 0 < cfg.text_size <= 100
    ):
        raise ValueError("pie text_size must be in (0,100] points")
    if (
        cfg.value not in (None, "raw", "percent")
        or cfg.value_format not in VALUE_FORMATS
    ):
        raise ValueError("pie value annotation needs raw/percent and a named format")
    marks = []
    for i in ids:
        value = raw[i]
        label = labels[i]
        if is_missing(value) or is_missing(label):
            continue
        category_key(label)
        if len(str(label)) > 256 or not finite_number(value) or not value >= 0:
            raise ValueError(
                "pie needs finite nonnegative supplied values and bounded labels"
            )
        marks.append((i, value, str(label)))
    if not marks:
        return cfg, [], 0.0
    total = math.fsum(v for _, v, _ in marks)
    if not total > 0 or (not cfg.normalize and total > 1):
        raise ValueError("pie needs positive mass and total <= 1 when normalize=False")
    fractions = [v / total if cfg.normalize else v for _, v, _ in marks]
    if any(
        v and not unpack(">f", pack(">f", f))[0]
        for (_, v, _), f in zip(marks, fractions, strict=True)
    ):
        raise ValueError("pie wedge fraction collapses at native precision")
    return cfg, marks, total


def _bar_has_ink(patch):
    return patch.get_alpha() != 0 and (
        patch.get_facecolor()[3] > 0
        or bool(patch.get_hatch())
        or (patch.get_linewidth() > 0 and patch.get_edgecolor()[3] > 0)
    )


def _visible_bar_key(sample, bars):
    # Matplotlib normally copies patches[0], even if its row was hidden.
    for patch in bars.patches:
        if _bar_has_ink(patch) and patch.get_width() and patch.get_height():
            sample.update_from(patch)
            return
    sample.update_from(bars.patches[0])


def draw_bars(ax, layer, prepared, colors, theme, layer_slot):
    from ._render import _LINT_TRACE, _decorate_series_label
    from ._series_style import layer_cue, take_color
    from ._value_labels import label_bars, label_size, texts

    rows, width, groups, outermost = prepared
    cfg = rows.cfg
    trace = _LINT_TRACE.get()
    cycle = theme.redundant_encoding and (len(groups) > 1 or layer_slot is not None)
    for index, (key, marks) in enumerate(groups):
        ink = take_color(colors, layer, key)
        if not marks:
            continue
        ids, pos, base, value, text, styles = zip(*marks, strict=True)
        edge, stroke = _bar_outline(layer, ink, theme)
        options = {
            "align": cfg.align,
            "color": ink,
            "label": _decorate_series_label(layer, key),
            "alpha": layer.alpha,
            "edgecolor": edge,
            "linewidth": stroke,
            "snap": False if rows.dodged else None,
        }
        bars = (
            ax.barh(pos, value, height=width, left=base, **options)
            if rows.horizontal
            else ax.bar(pos, value, width=width, bottom=base, **options)
        )
        slot = index if layer_slot is None else layer_slot
        hatch = layer_cue(theme, "hatches", layer, key, slot, cycle)
        for patch, style in zip(bars, styles, strict=True):
            apply_component_style(patch, style, body=True)
            if (
                style is not None
                and style.color is not None
                and style.edge_color is None
            ):
                patch.set_edgecolor(_bar_outline(layer, style.color, theme)[0])
            if (
                hatch
                and (style is None or style.hatch is None)
                and patch.get_alpha() != 0
            ):
                patch.set_hatch(hatch)
        if not _bar_has_ink(bars.patches[0]):
            from matplotlib.legend_handler import HandlerPatch

            handlers = ax.__dict__.setdefault("_mudplot_legend_handlers", {})
            handlers[bars] = HandlerPatch(update_func=_visible_bar_key)
        if trace is not None:
            trace.mark(key, bars, layer.group is not None)
        if layer.value_labels:
            text = texts(layer, [rows.values[i] for i in ids])
        # A number in the next segment would read as that segment's. Author text on
        # the last segment may name the whole stack and stays above it.
        own = set(outermost.values()) if cfg.labels is not None else set()
        inner = [cfg.multiple == "stack" and i not in own for i in ids]
        shift = width / 2 if cfg.align == "edge" else 0.0
        for stacked in (False, True):
            words = [
                word if inside is stacked else None
                for word, inside in zip(text, inner, strict=True)
            ]
            label_bars(
                ax,
                bars,
                words,
                [p + shift for p in pos],
                [b + v for b, v in zip(base, value, strict=True)],
                [v >= 0 for v in value],
                horizontal=rows.horizontal,
                stacked=stacked,
                piled=layer.value_labels and cfg.multiple != "stack",
                gap=cfg.label_padding,
                size=label_size() if layer.value_labels else None,
            )


def draw_pie(ax, layer, prepared, colors):
    cfg, marks, total = prepared
    if not marks:
        return
    ids, values, labels = zip(*marks, strict=True)
    textprops = {}
    if cfg.text_color is not None:
        textprops["color"] = cfg.text_color
    if cfg.text_size is not None:
        textprops["fontsize"] = cfg.text_size
    vector = [v / total for v in values] if cfg.normalize else values
    pieces = ax.pie(
        vector,
        normalize=cfg.normalize,
        colors=[layer.color or next(colors) for _ in values],
        startangle=cfg.start_angle,
        counterclock=cfg.counterclock,
        radius=cfg.radius,
        center=tuple(cfg.center),
        explode=None if cfg.explode is None else [cfg.explode[i] for i in ids],
        labels=labels if cfg.labels else None,
        labeldistance=cfg.label_distance,
        rotatelabels=cfg.rotate_labels,
        textprops=textprops,
        pctdistance=cfg.value_distance,
        autopct=None if cfg.value is None else "%1.1f",
        wedgeprops={"width": cfg.width},
    )
    for index, (i, value, _) in enumerate(marks):
        wedge = pieces[0][index]
        wedge.set_alpha(layer.alpha)
        if cfg.styles is not None:
            apply_component_style(wedge, cfg.styles[i], body=True)
        if cfg.value is not None:
            text = pieces[2][index]
            result = (
                value
                if cfg.value == "raw"
                else 100 * (value / total if cfg.normalize else value)
            )
            text.set_text(
                _format_value(result, cfg.value_format)
                + ("%" if cfg.value == "percent" else "")
            )
        if cfg.annotations is not None and cfg.annotations[i] is not None:
            angle = math.radians((wedge.theta1 + wedge.theta2) / 2)
            direction = math.cos(angle), math.sin(angle)
            x, y = wedge.center
            xy = tuple(
                a + cfg.radius * d for a, d in zip((x, y), direction, strict=True)
            )
            point = tuple(15 * d for d in direction)
            ax.annotate(
                cfg.annotations[i],
                xy,
                xytext=point,
                xycoords="data",
                textcoords="offset points",
                va="center",
                ha="left" if direction[0] >= 0 else "right",
                arrowprops={"arrowstyle": "-", "color": cfg.text_color or "#30343b"},
                **textprops,
            )
    pad = cfg.radius * (max(1.12, cfg.label_distance + 0.18) if cfg.labels else 1.16)
    extent_x = [piece.center[0] for piece in pieces[0]]
    extent_y = [piece.center[1] for piece in pieces[0]]
    ax.set_xlim(min(extent_x) - pad, max(extent_x) + pad)
    ax.set_ylim(min(extent_y) - pad, max(extent_y) + pad)
