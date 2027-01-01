"""One look per named series, shared by the renderer, static lint and the API.

A series is named as the reader sees it: a group value as text, or the label of
an ungrouped layer. Dependency-free; colours are compared as written.
"""

from __future__ import annotations

import itertools
from dataclasses import replace

from ._ink import ERROR_INK
from ._semantics import category_key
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
        if not isinstance(name, str) or not name.strip():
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
                if str(value) in styles and value is not None:
                    kinds.setdefault(str(value), set()).add(
                        isinstance(value, str) or type(value) is bool
                    )
            for name, found in kinds.items():
                if len(found) > 1:
                    issues.append(
                        f"panel {pi} layer {li}: {where}[{name!r}] matches a number "
                        "and a text group; rename one of them"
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
    colour or position on its own, or could belong to two curves, stays apart.
    ``columns`` tells whether grouped intervals leave their curve: they sit beside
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
            and (not layer.references or layer.references == mark.references)
        ]
        if len(owners) == 1:
            pairs[index] = owners[0]
    return pairs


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


def names_on_axis(panel: PanelSpec, layer: LayerSpec, columns) -> bool:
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
    sideways = layer.type == "barh" or "h" in (
        layer.orient,
        None if layer.interval is None else layer.interval.orient,
    )
    axis = (panel.y2 if layer.axis == "y2" else panel.y) if sideways else panel.x
    ticks = None if axis is None else axis.major_ticks
    if ticks is not None and (ticks.locator or ticks.formatter):
        return False
    return any(isinstance(value, (str, bool)) for value in columns.get(group, ()))


def unlisted_layers(spec: FigureSpec, panel: PanelSpec) -> set[int]:
    """Layers that a legend left at its default omits: their ticks name them."""
    if spec.shared_legend is not None or panel.legend != LegendSpec():
        return set()
    return {
        index
        for index, layer in enumerate(panel.layers)
        if names_on_axis(panel, layer, spec.data.columns)
    }


class SeriesColors:
    """Colour cycle of one panel; named and paired series do not advance it."""

    def __init__(
        self, theme: ThemeSpec, palette, panel: PanelSpec | None = None, columns=None
    ):
        self._theme = theme
        self._cycle = itertools.cycle(free_colors(theme, palette))
        self._layers = [] if panel is None else panel.layers
        self._pairs = {} if panel is None else companions(panel, columns)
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

    @property
    def on_bars(self) -> bool:
        """Whether the current layer adds ranges to the bars of another one."""
        pair = self.pair()
        return (
            pair is not None
            and pair[0] == "range"
            and self._layers[pair[1]].type in _BARS
        )

    def take(self, layer: LayerSpec, key=None) -> str:
        pair = self.pair()
        own = layer.color
        if not own and self.on_bars:
            return ERROR_INK  # the fill itself would hide it
        if not own and pair is not None and pair[0] == "range":
            owner = self._layers[pair[1]]
            style = owner.native_style
            own = owner.color or (None if style is None else style.color)
        if own:
            return own
        shared = pair and (pair[1], None if key is None else category_key(key))
        if shared in self._shared:
            return self._shared[shared]
        named = style_of(self._theme, layer.label if layer.group is None else key)
        color = (named.color if named is not None else None) or next(self._cycle)
        if shared:
            self._shared[shared] = color
        return color


def take_color(colors, layer: LayerSpec, key=None) -> str:
    """The layer's own colour, then the named look, then the panel's cycle.

    ``key`` is the group level; the label names an ungrouped layer. ``colors`` is
    usually a ``SeriesColors``; a plain iterator keeps its order.
    """
    take = getattr(colors, "take", None)
    if take is not None:
        return take(layer, key)
    return layer.color or next(colors)


def _levels(columns, layer: LayerSpec) -> list[str]:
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
                names.update(dict.fromkeys(_levels(spec.data.columns, layer)))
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
            fields = {}
            if layer.color:
                fields["color"] = None
            if layer.native_style is not None and layer.native_style.color is not None:
                fields["native_style"] = replace(layer.native_style, color=None)
            if fields:
                changes[pi, li] = fields
    return styles, changes, mapped
