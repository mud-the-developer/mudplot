"""One look per named series, shared by the renderer, static lint and the API.

A series is named as the reader sees it: a group value as text, or the label of
an ungrouped layer. Dependency-free; colours are compared as written.
"""

from __future__ import annotations

import itertools
from dataclasses import replace

from ._ink import ERROR_INK
from ._semantics import raw_key
from ._stat import is_missing
from ._style_names import is_color, is_hatch, is_line_style, is_marker
from .spec import (
    FigureSpec,
    LayerSpec,
    LegendSpec,
    PanelSpec,
    SeriesStyleSpec,
    ThemeSpec,
)

# Theme cycle -> the field of a named style that overrides it.
CUES = {"markers": "marker", "line_styles": "line_style", "hatches": "hatch"}
# Distinct enough from white for a 3:1 line; markers and dashes separate them.
GREYS = ("#6B7280", "#8A9099", "#4B5563", "#7C838D", "#5B6470")

# Fills that leave the colour of a marker to its outline.
_HOLLOW = {"none", "white", "w", "#fff", "#ffffff"}
_CENTRES = {"line", "scatter"}
_BARS = {"bar", "barh"}
_RANGES = {"band", "errorbar"}
# Layers that name a guide or a remark, not a compared series.
_UNNAMED = {
    "hline",
    "vline",
    "hlines",
    "vlines",
    "hspan",
    "vspan",
    "text",
    "annotate",
    "patch",
    "table",
}


_CHECKS = {
    "color": is_color,
    "marker": is_marker,
    "line_style": is_line_style,
    "hatch": is_hatch,
}


def style_issues(spec) -> list[str]:
    """Problems of ``theme.series_styles``, including names two groups share."""
    styles = spec.theme.series_styles
    if styles is None:
        return []
    where = "theme.series_styles"
    if not isinstance(styles, dict):
        return [f"{where} must map series names to styles"]
    issues = []
    for name, style in styles.items():
        if not isinstance(name, str) or not (
            name.strip() or name in series_names(spec)
        ):
            issues.append(f"{where}: series names must be nonempty text")
            continue
        if not isinstance(style, SeriesStyleSpec):
            issues.append(f"{where}[{name!r}] must be a SeriesStyleSpec")
            continue
        for field, valid in _CHECKS.items():
            value = getattr(style, field)
            if value is not None and not valid(value):
                issues.append(f"{where}[{name!r}]: {value!r} is not a {field}")
    for pi, panel in enumerate(spec.panels):
        for li, layer in enumerate(panel.layers):
            if not isinstance(layer.group, str):
                continue
            kinds: dict[str, set] = {}
            for value in spec.data.columns.get(layer.group, ()):
                if value is not None and str(value) in styles:
                    kinds.setdefault(str(value), set()).add(raw_key(value)[0])
            for name, found in kinds.items():
                if len(found) > 1:
                    issues.append(
                        f"panel {pi} layer {li}: {where}[{name!r}] matches a text "
                        "group and another one that is no text; rename one of them"
                    )
    return issues


def style_of(theme: ThemeSpec, name) -> SeriesStyleSpec | None:
    styles = theme.series_styles
    return None if not styles or name is None else styles.get(str(name))


def own_cue(theme: ThemeSpec, kind: str, name) -> str | None:
    """The marker, dash or hatch that ``series_styles`` gives one series."""
    style = style_of(theme, name)
    return None if style is None else getattr(style, CUES[kind])


def series_cue(theme: ThemeSpec, kind: str, name, slot: int) -> str:
    """Marker, dash or hatch of one series; ``kind`` names the theme cycle.

    Unlisted series skip the values that listed series own, so a method without
    a style never passes for one that has it.
    """
    own = own_cue(theme, kind, name)
    if own is not None:
        return own
    cycle = getattr(theme, kind)
    if theme.series_styles:
        field = CUES[kind]
        taken = {getattr(style, field) for style in theme.series_styles.values()}
        cycle = [item for item in cycle if item not in taken] or cycle
    return cycle[slot % len(cycle)]


def layer_cue(
    theme: ThemeSpec, kind: str, layer: LayerSpec, key, slot: int, cycle: bool
) -> str | None:
    """Cue of one series of ``layer``: by its name, else from the theme cycle.

    ``key`` is the group level; ``cycle=False`` keeps undeclared series plain.
    """
    name = layer.label if layer.group is None else key
    if cycle:
        return series_cue(theme, kind, name, slot)
    return own_cue(theme, kind, name)


def free_colors(theme: ThemeSpec, palette) -> list[str]:
    """Palette colours that no listed series owns; all of them if none is left."""
    colors = list(palette)
    if not theme.series_styles:
        return colors
    taken = {s.color.lower() for s in theme.series_styles.values() if s.color}
    return [c for c in colors if str(c).lower() not in taken] or colors


def companions(panel: PanelSpec, columns) -> dict[int, int]:
    """Supplied ranges that describe exactly one supplied mark layer of the panel.

    The pair shares a colour per group and one legend entry. Anything that maps
    colour or position on its own, has a source or a band colour of its own, or could
    belong to two curves, stays apart. ``columns`` tells which of several curves runs
    inside a band, and whether grouped intervals leave their curve: they sit beside
    each other on categories but not on numbers.
    """

    def free(layer):
        return (
            layer.semantics is None
            and layer.c is None
            and layer.raw_guide_id is None
            and layer.transforms is None
        )

    def orient(layer):
        if layer.type in _BARS:
            return "h" if layer.type == "barh" else "v"
        return layer.orient if layer.interval is None else layer.interval.orient

    def source(layer):
        return layer.citation or None, layer.href or None, layer.references or None

    def ends_at_value(bar):
        """Whether the free end of each bar is its own value."""
        cfg = bar.bar_geometry
        return cfg is None or (cfg.multiple, cfg.align, cfg.bottom) == (
            "dodge",
            "center",
            0,
        )

    def beside(layer):
        """Whether the groups of an interval move away from a curve."""
        if layer.interval is None or layer.group is None or layer.interval.dodge == 0:
            return False
        return layer.interval.dodge is not None or any(
            isinstance(value, (str, bool)) for value in columns.get(layer.x, ())
        )

    pairs = {}
    for index, layer in enumerate(panel.layers):
        if layer.type not in _RANGES or not free(layer):
            continue
        centres = set() if beside(layer) else set(_CENTRES)
        if layer.interval is not None and layer.interval.dodge is None:
            centres |= _BARS  # their groups sit on the same centres
        owners = [
            i
            for i, mark in enumerate(panel.layers)
            if mark.type in centres
            and free(mark)
            and (mark.group, mark.x, mark.axis) == (layer.group, layer.x, layer.axis)
            and orient(mark) == orient(layer)
            and (layer.type == "band" or mark.y == layer.y)
            and (mark.type not in _BARS or ends_at_value(mark))
            and source(layer) in ((None, None, None), source(mark))
            and (mark.type in _BARS or _ink(layer) in (None, _ink(mark)))
        ]
        if len(owners) > 1 and layer.type == "band":
            owners = [i for i in owners if _encloses(layer, panel.layers[i], columns)]
        if len(owners) == 1:
            pairs[index] = owners[0]
    return pairs


def _encloses(band: LayerSpec, curve: LayerSpec, columns) -> bool:
    """Whether a curve runs between the bounds of a band at every point of both."""
    found = False
    names = (band.y2, curve.y, band.y)
    for cells in zip(*(columns.get(name, ()) for name in names), strict=False):
        if any(map(is_missing, cells)):
            continue
        try:
            one, middle, other = map(float, cells)  # text such as "40" is drawn as 40
        except (TypeError, ValueError, OverflowError):
            return False
        if not min(one, other) <= middle <= max(one, other):
            return False
        found = True
    return found


def _ink(layer: LayerSpec) -> str | None:
    """The colour a layer sets itself."""
    style = layer.native_style
    if layer.type == "errorbar" and layer.error_color:
        marker = getattr(style, "marker", None) or layer.marker
        dash = getattr(style, "line_style", None) or layer.line_style
        joined = layer.interval is None or layer.interval.connect
        if layer.interval is not None and dash is None:
            dash = "-"
        if marker == "none" and (not joined or dash in (None, "none", "", " ")):
            return layer.error_color
    return layer.color or (None if style is None else style.color) or None


# Marks that stand on the names of their category axis.
_ON_NAMES = {
    "bar",
    "barh",
    "barplot",
    "countplot",
    "pointplot",
    "box",
    "boxenplot",
    "violin",
    "stripplot",
    "swarmplot",
    "errorbar",
}
# Of these, raw layers read text such as "02" as the number 2.
_READS_NUMBERS = {"bar", "errorbar", "stripplot", "swarmplot"}


def _names_category(layer: LayerSpec, values) -> bool:
    """Whether the axis names these values instead of counting with them."""
    if (
        layer.type not in _READS_NUMBERS
        or layer.bar_geometry is not None
        or layer.interval is not None
    ):
        return any(isinstance(value, (str, bool)) for value in values)
    for value in values:
        if isinstance(value, str):
            try:
                float(value)
            except ValueError:
                return True
    return False


def value_axis_first(layer: LayerSpec) -> bool:
    """Whether the values of a layer run along x and its positions along y."""
    config = layer.interval
    return layer.type == "barh" or "h" in (
        layer.orient,
        None if config is None else config.orient,
    )


def names_on_axis(panel: PanelSpec, layer: LayerSpec, columns, domain=None) -> bool:
    """Whether the ticks already name every group, so a legend would repeat them.

    References are only written in the legend, and numbers on an axis need not
    have a tick at every group.
    """
    roles = layer.semantics
    group = layer.group if roles is None else roles.hue
    if (
        layer.type not in _ON_NAMES
        or group is None
        or group != layer.x
        or layer.citation
        or layer.href
        or layer.references
    ):
        return False
    if roles is not None and (
        roles.size is not None
        or roles.style not in (None, group)
        or roles.hue_kind != "categorical"
    ):
        return False
    axis = panel.x
    if value_axis_first(layer):
        axis = panel.y2 if layer.axis == "y2" else panel.y
    ticks = None if axis is None else axis.major_ticks
    if ticks is not None and (ticks.locator or ticks.formatter):
        return False
    values = columns.get(group, ())
    if roles is None and layer.hue_order is not None:
        listed = set(map(raw_key, layer.hue_order))
        values = [value for value in values if raw_key(value) in listed]
    if (
        domain is not None
        and not value_axis_first(layer)
        and (group in domain.ordinal_columns or domain.claims(values))
    ):
        return True
    return _names_category(layer, values)


def unlisted_layers(spec: FigureSpec, panel: PanelSpec, domain=None) -> set[int]:
    """Layers that a legend left at its default omits: their ticks name them."""
    if spec.shared_legend is not None or panel.legend != LegendSpec():
        return set()
    return {
        index
        for index, layer in enumerate(panel.layers)
        if names_on_axis(panel, layer, spec.data.columns, domain)
    }


def present_groups(columns, layer, panel) -> list:
    """Observed groups in series order, without unused reserved slots."""
    from ._line import configured_line
    from ._temporal_data import select_line_rows

    levels = columns.get(layer.group, ())
    at, values = columns.get(layer.x), columns.get(layer.y)
    configured = configured_line(layer)
    if configured:
        rows = select_line_rows(columns, layer, panel, topology=False)
    elif at is not None and values is not None:
        rows = (
            i
            for i, (x, y) in enumerate(zip(at, values, strict=True))
            if not is_missing(x) and not is_missing(y)
        )
    else:
        rows = range(len(levels))
    if layer.group is None:
        if at is not None and values is not None and next(iter(rows), None) is None:
            return []
        return [None]
    if layer.hue_order is not None:
        seen = {raw_key(levels[i]) for i in rows if not is_missing(levels[i])}
        return [level for level in layer.hue_order if raw_key(level) in seen]
    # Plain series masks compare by equality and treat None as another group.
    raw = (
        layer.type in {"line", "bar", "scatter", "errorbar", "band", "stripplot"}
        and not configured
        and layer.interval is None
        and layer.bar_geometry is None
        and layer.semantics is None
    )
    if raw:
        present = {levels[i] for i in rows}
        return [level for level in dict.fromkeys(levels) if level in present]
    selected = {
        raw_key(levels[i]): levels[i] for i in rows if not is_missing(levels[i])
    }
    return list(selected.values())


class SeriesColors:
    """Colour cycle of one panel; named and paired series do not advance it."""

    def __init__(
        self, theme: ThemeSpec, palette, panel: PanelSpec | None = None, columns=None
    ):
        self._theme = theme
        self._cycle = itertools.cycle(free_colors(theme, palette))
        self._panel = panel
        self._layers = [] if panel is None else panel.layers
        self._pairs = {} if panel is None else companions(panel, columns)
        self._columns = columns
        self._groups: dict[int, set] = {}
        self._shared: dict[tuple, str] = {}
        self._layer = -1

    def __iter__(self):
        return self

    def __next__(self) -> str:
        return next(self._cycle)

    def enter(self, layer_index: int) -> None:
        self._layer = layer_index

    @property
    def layer(self) -> int:
        """Index of the layer being drawn."""
        return self._layer

    def pair(self) -> tuple[str, int] | None:
        """``("range" or "centre", index of the centre layer)`` of a paired layer."""
        if self._layer in self._pairs:
            return "range", self._pairs[self._layer]
        if self._layer in self._pairs.values():
            return "centre", self._layer
        return None

    def _owner(self, key) -> LayerSpec | None:
        """The mark that the current range of one group describes."""
        pair = self.pair()
        if pair is None or pair[0] != "range":
            return None
        return self._layers[pair[1]] if raw_key(key) in self._drawn(pair[1]) else None

    def _drawn(self, index: int) -> set:
        """Groups that one mark layer shows at all; ``None`` names an ungrouped one."""
        if index not in self._groups:
            layer, columns = self._layers[index], self._columns or {}
            levels = present_groups(columns, layer, self._panel)
            self._groups[index] = set(map(raw_key, levels))
        return self._groups[index]

    def on_bar(self, key=None) -> bool:
        """Whether the current layer adds a range to the bar of this group."""
        owner = self._owner(key)
        return owner is not None and owner.type in _BARS

    def _named(self, layer: LayerSpec, key) -> str | None:
        style = style_of(self._theme, layer.label if layer.group is None else key)
        return None if style is None else style.color

    def take(self, layer: LayerSpec, key=None) -> str:
        if layer.color:
            return layer.color
        if self.on_bar(key):
            return ERROR_INK  # the fill itself would hide it
        pair, owner = self.pair(), self._owner(key)
        # A name of its own wins over the curve; the two may be drawn in any order.
        alone = owner is None or (layer.group is None and layer.label != owner.label)
        color = self._named(layer, key) if alone else None
        if owner is not None:
            color = color or _ink(owner) or self._named(owner, key)
        if color:
            return color
        if pair is None or (pair[0] == "range" and owner is None):
            return next(self._cycle)
        shared = pair[1], None if key is None else raw_key(key)
        if shared not in self._shared:
            self._shared[shared] = next(self._cycle)
        return self._shared[shared]


def take_color(colors, layer: LayerSpec, key=None) -> str:
    """The layer's own colour, then the named look, then the panel's cycle.

    ``key`` is the group level; the label names an ungrouped layer. ``colors`` is
    usually a ``SeriesColors``; a plain iterator keeps its order.
    """
    take = getattr(colors, "take", None)
    if take is not None:
        return take(layer, key)
    return layer.color or next(colors)


def group_names(columns, layer: LayerSpec) -> list[str]:
    if layer.hue_order is not None:
        return [str(value) for value in layer.hue_order]
    values = columns.get(layer.group, ())
    return list(dict.fromkeys(str(value) for value in values if value is not None))


def series_names(spec) -> list[str]:
    """Names of every compared series now in the figure, in drawing order."""
    names: dict[str, None] = {}
    for panel in spec.panels:
        for layer in panel.layers:
            if layer.type in _UNNAMED or layer.semantics is not None:
                continue
            if layer.group is not None:
                names.update(dict.fromkeys(group_names(spec.data.columns, layer)))
            elif layer.label:
                names[layer.label] = None
    return list(names)


def highlight(spec, chosen, color: str | None = None):
    """Styles and layer changes that put ``chosen`` in colour and the rest in grey.

    Returns ``(styles, changes, mapped)``: the complete style map, ``{(panel,
    layer): fields}`` whose own colour would hide it, and the indexes of layers
    with a semantic colour mapping, which stay as they are.
    """
    names = series_names(spec)
    unknown = [name for name in chosen if name not in names]
    if unknown:
        known = f"this figure has {names}" if names else "give a layer a group or label"
        raise ValueError(f"no series named {unknown[0]!r}; {known}")
    palette = spec.theme.palette.colors or ["#1975FB"]
    accents = itertools.cycle([color] if color else palette)
    greys = itertools.cycle(GREYS)
    styles = dict(spec.theme.series_styles or {})
    for name in names:
        ink = next(accents) if name in chosen else next(greys)
        styles[name] = replace(styles.get(name) or SeriesStyleSpec(), color=ink)
    changes, mapped = {}, []
    for pi, panel in enumerate(spec.panels):
        for li, layer in enumerate(panel.layers):
            if layer.type in _UNNAMED:
                continue
            if layer.semantics is not None or layer.c is not None:
                mapped.append((pi, li))
                continue
            if layer.group is None and not layer.label:
                continue
            fields: dict = {}
            if layer.color:
                fields["color"] = None
            style = layer.native_style
            if style is not None:
                hiding = ["color"]
                if layer.type == "scatter":
                    hollow = str(style.face_color).lower() in _HOLLOW
                    hiding.append("edge_color" if hollow else "face_color")
                    if hollow and layer.edge_color:
                        fields["edge_color"] = None
                if any(getattr(style, name) for name in hiding):
                    fields["native_style"] = replace(style, **dict.fromkeys(hiding))
            if fields:
                changes[pi, li] = fields
    return styles, changes, mapped
