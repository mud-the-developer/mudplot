"""One look per named series, shared by the renderer, static lint and the API.

A series is named as the reader sees it: a group value as text, or the label of
an ungrouped layer. Dependency-free; colours are compared as written.
"""

from __future__ import annotations

import itertools
from dataclasses import replace

from ._semantics import category_key
from ._style_names import is_color, is_hatch, is_line_style, is_marker
from .spec import LayerSpec, PanelSpec, SeriesStyleSpec, ThemeSpec

# Theme cycle -> the field of a named style that overrides it.
CUES = {"markers": "marker", "line_styles": "line_style", "hatches": "hatch"}
# Distinct enough from white for a 3:1 line; markers and dashes separate them.
GREYS = ("#6B7280", "#8A9099", "#4B5563", "#7C838D", "#5B6470")

_CENTRES = {"line", "scatter"}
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


def series_cue(theme: ThemeSpec, kind: str, name, slot: int) -> str:
    """Marker, dash or hatch of one series; ``kind`` names the theme cycle.

    Unlisted series skip the values that listed series own, so a method without
    a style never passes for one that has it.
    """
    cycle = getattr(theme, kind)
    styles = theme.series_styles
    if styles:
        field = CUES[kind]
        own = None if name is None else styles.get(str(name))
        value = None if own is None else getattr(own, field)
        if value is not None:
            return value
        taken = {getattr(style, field) for style in styles.values()}
        cycle = [item for item in cycle if item not in taken] or cycle
    return cycle[slot % len(cycle)]


def free_colors(theme: ThemeSpec, palette) -> list[str]:
    """Palette colours that no listed series owns; all of them if none is left."""
    colors = list(palette)
    if not theme.series_styles:
        return colors
    taken = {s.color.lower() for s in theme.series_styles.values() if s.color}
    return [c for c in colors if str(c).lower() not in taken] or colors


def companions(panel: PanelSpec) -> dict[int, int]:
    """Supplied ranges that describe exactly one supplied curve of the panel.

    The pair shares colours per group and one legend entry. Anything that maps
    colour or position on its own, or could belong to two curves, stays apart.
    """

    def plain(layer):
        style = layer.native_style
        return (
            layer.group is not None
            and not layer.color
            and (style is None or style.color is None)
            and layer.semantics is None
            and layer.c is None
            and layer.raw_guide_id is None
            and layer.transforms is None
        )

    def orient(layer):
        return layer.orient if layer.interval is None else layer.interval.orient

    pairs = {}
    for index, layer in enumerate(panel.layers):
        if layer.type not in _RANGES or not plain(layer):
            continue
        # Groups beside each other do not sit on the curve.
        if layer.interval is not None and layer.interval.dodge != 0:
            continue
        owners = [
            i
            for i, curve in enumerate(panel.layers)
            if curve.type in _CENTRES
            and plain(curve)
            and (curve.group, curve.x, curve.axis) == (layer.group, layer.x, layer.axis)
            and orient(curve) == orient(layer)
            and (layer.type == "band" or curve.y == layer.y)
            and (not layer.references or layer.references == curve.references)
        ]
        if len(owners) == 1:
            pairs[index] = owners[0]
    return pairs


class SeriesColors:
    """Colour cycle of one panel; named and paired series do not advance it."""

    def __init__(self, theme: ThemeSpec, palette, pairs: dict[int, int] | None = None):
        self._theme = theme
        self._cycle = itertools.cycle(free_colors(theme, palette))
        self._pairs = pairs or {}
        self._owners = set(self._pairs.values())
        self._shared: dict[tuple, str] = {}
        self.layer = -1
        # Pair identity of each series the current layer drew, in draw order.
        self.drawn: list[tuple | None] = []

    def __iter__(self):
        return self

    def __next__(self) -> str:
        return next(self._cycle)

    def enter(self, layer_index: int) -> None:
        self.layer = layer_index
        self.drawn = []

    def role(self) -> str | None:
        """Whether the current layer owns the shared legend entry or follows it."""
        if self.layer in self._pairs:
            return "range"
        return "centre" if self.layer in self._owners else None

    def take(self, name, key=None) -> str:
        pair = None
        if key is not None and self.role() is not None:
            pair = (self._pairs.get(self.layer, self.layer), category_key(key))
        self.drawn.append(pair)
        style = style_of(self._theme, name)
        if style is not None and style.color is not None:
            return style.color
        if pair is None:
            return next(self._cycle)
        if pair not in self._shared:
            self._shared[pair] = next(self._cycle)
        return self._shared[pair]


def take_color(colors, layer: LayerSpec, name, key=None) -> str:
    """The layer's own colour, then the named look, then the panel's cycle.

    ``colors`` is usually a ``SeriesColors``; a plain iterator keeps its order.
    """
    if layer.color:
        return layer.color
    take = getattr(colors, "take", None)
    return next(colors) if take is None else take(name, key)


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
        raise ValueError(f"no series named {unknown[0]!r}; this figure has {names}")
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
