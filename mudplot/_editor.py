"""Renderer-bound editor metadata, imported only at the rendering boundary.

Measure positions from the saved preview's artists, never from panel order.
Text anchors use Matplotlib numeric data coordinates, including UTC days on
temporal axes. Source timestamps and observations are not converted or edited.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import sys
from collections import Counter
from contextlib import suppress
from dataclasses import replace
from datetime import UTC, datetime, timedelta

from . import actions as A
from ._facet import panel_columns
from ._layout import allocated_ids
from ._layout_render import native_axes, panel_legend
from ._legend_style import FIGURE_LOCATIONS, TAG_STYLES
from ._mpl_context import matplotlib_context
from ._panel_tags import tag_text
from ._series_style import (
    _UNNAMED,
    SeriesColors,
    layer_cue,
    present_groups,
    series_names,
)
from ._temporal import temporal_coordinates, temporal_timezone
from .capabilities import LAYER_TYPES
from .reducer import reduce_all
from .spec import LayerSpec, LegendSpec, PanelSpec, PanelTagSpec, SeriesStyleSpec

# Choices and wording that the Python and the Rust editor both show.
CHOICES = {
    "legend_locations": [
        ["best", "Automatic"],
        ["upper right", "Upper right"],
        ["upper left", "Upper left"],
        ["lower left", "Lower left"],
        ["lower right", "Lower right"],
        ["right", "Right"],
        ["center left", "Center left"],
        ["center right", "Center right"],
        ["lower center", "Lower center"],
        ["upper center", "Upper center"],
        ["center", "Center"],
        ["outside right", "Outside right"],
        ["outside top", "Outside top"],
        ["outside bottom", "Outside bottom"],
        ["direct", "Direct: names beside the curves"],
    ],
    "shared_locations": [[name, name.capitalize()] for name in FIGURE_LOCATIONS],
    "tag_styles": [["", "No tags"], *([style, style] for style in TAG_STYLES)],
    "tag_positions": [
        ["above", "Above the panel"],
        ["below", "Below the axis name"],
        ["xlabel", "In front of the axis name"],
    ],
    "markers": [
        ["", "Automatic"],
        ["o", "Circle"],
        ["s", "Square"],
        ["^", "Triangle up"],
        ["v", "Triangle down"],
        ["D", "Diamond"],
        ["P", "Plus"],
        ["X", "Cross"],
        ["*", "Star"],
        ["none", "No marker"],
    ],
    "policies": [
        ["", "None: draw the sizes as set"],
        ["smart", "Smart: tidy names, numbers and legends"],
        ["smart-print", "Smart print: smart, readable in grey"],
        ["balanced", "Balanced: fit text and lines to the panel"],
    ],
    "formats": ["g", ".0f", ".1f", ".2f", ",.0f", ".1f%", ".1%"],
}
_MAX_SERIES = 60
_ERROR_COLUMNS = (
    ("yerr", "Error column (±)"),
    ("y_lower", "Lower column"),
    ("y_upper", "Upper column"),
)
_COLUMNS = {
    "errorbar": (*_ERROR_COLUMNS, ("xerr", "x error column (±)")),
    "bar": _ERROR_COLUMNS,
    "band": (("y", "Lower column"), ("y2", "Upper column")),
}
_VALUE_LABELS = {"bar", "barh", "errorbar", "line", "scatter"}
# Drawn with circles unless a marker is set.
_DOTS = {"scatter", "regplot", "stripplot", "errorbar"}


def day_text(day: float, timezone: str | None = None) -> str:
    """Write one UTC day coordinate as a date in the clock of its axis.

    A day that no date names exactly stays a number, so reading the text back
    never moves it.
    """
    zone = temporal_timezone(timezone) or UTC
    try:
        stamp = datetime(1970, 1, 1) + timedelta(days=day)
        stamp += zone.utcoffset(None)
    except OverflowError:
        return repr(day)
    clock = stamp.time()
    if clock == clock.min:
        text = stamp.date().isoformat()
    else:
        whole = clock.second == clock.microsecond == 0
        text = stamp.isoformat(timespec="minutes" if whole else "auto")
    exact = temporal_coordinates([text], timezone=timezone or "UTC") == [day]
    return text if exact else repr(day)


def column_text(name: str) -> str:
    """A column name as a one-line field shows it.

    A field drops line breaks, so a name with control characters is written as
    JSON, and so is one that would read as JSON.
    """
    if re.match('"', name) or re.search(r"[\x00-\x1f\x7f]", name):
        return json.dumps(name, ensure_ascii=False)
    return name


def _column(text: str) -> str:
    """The column that ``column_text`` or a person wrote."""
    try:
        name = json.loads(text) if text.startswith('"') else text
    except ValueError:
        return text
    return name if isinstance(name, str) else text


def _newlines(text: str) -> str:
    """Line breaks as they arrive from a browser."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _coordinate(text: str, name: str, axis) -> float:
    """Read a number, or a date on a date axis."""
    try:
        value = float(text)
        if math.isfinite(value):
            return value
    except ValueError:
        pass
    if axis is None or axis.temporal is None:
        raise ValueError(f"{name} must be a number")
    zone = axis.temporal.timezone or "UTC"
    try:
        (day,) = temporal_coordinates([text.strip()], timezone=zone)
    except ValueError:
        raise ValueError(
            f"{name} must be a date such as 2024-01-31 or 2024-01-31T09:30"
        ) from None
    assert day is not None
    return day


def _middle(low: float, high: float, scale: str) -> float:
    """A short number near the middle of the visible range."""
    if scale == "log":
        middle = math.sqrt(low) * math.sqrt(high)
        short = float(f"{middle:.2g}")
    else:
        middle = low + (high - low) / 2
        step = 10.0 ** (math.floor(math.log10(abs(high - low))) - 1)
        short = float(f"{round(middle / step) * step:.12g}")
    return short if min(low, high) < short < max(low, high) else middle


def _marker_choice(marker: str | None) -> str:
    """The choice that shows a stored marker; no marker has several spellings."""
    if marker is None:
        return ""
    return "none" if marker.strip().lower() in ("", "none") else marker


def _series(spec) -> list[dict]:
    """Looks of the compared series, and the layers whose own look hides them."""
    styles = spec.theme.series_styles or {}
    rows = {}
    for name in series_names(spec):
        style = styles.get(name) or SeriesStyleSpec()
        rows[name] = {
            "name": name,
            # Unlike the name itself, this text reaches the server unchanged.
            "key": json.dumps(name),
            "color": style.color or "",
            "marker": _marker_choice(style.marker),
            "has_color": False,
            "has_marker": False,
            "own": [],
        }
    for pi, panel in enumerate(spec.panels):
        columns = panel_columns(spec.data.columns, panel)
        for li, layer in enumerate(panel.layers):
            if layer.type in _UNNAMED or layer.semantics is not None:
                continue
            names = (
                map(str, present_groups(columns, layer, panel))
                if layer.group
                else [layer.label]
            )
            marked = "marker" in LAYER_TYPES[layer.type]["optional"]
            # Points coloured by a data column use no other colour.
            colored = layer.c is None
            own = [
                (field, native, value)
                for field in ("color", "marker")
                if field == "marker" or colored
                for native, source in ((False, layer), (True, layer.native_style))
                if source is not None
                # Empty text names no marker, but it is no colour at all.
                and (value := getattr(source, field)) is not None
                and (value or field == "marker")
            ]
            for name in names:
                if name not in rows:
                    continue
                row = rows[name]
                row["has_color"] |= colored
                row["has_marker"] |= marked
                for field, native, value in own:
                    row[field] = value if field == "color" else _marker_choice(value)
                    row["own"].append((pi, li, field, native, value))
    return [row for row in rows.values() if row["has_color"] or row["has_marker"]]


def _panel_name(panel, index: int) -> str:
    name = panel.title or panel.panel_id
    count = len(panel.layers)
    layers = f"{count or 'no'} layer{'' if count == 1 else 's'}"
    quoted = f" “{' '.join(name.split())}”" if name else ""
    return f"panel {index}{quoted} ({layers})"


def _is_empty(panel) -> bool:
    return replace(panel, panel_id=None, placement=None) == PanelSpec()


def _layer_identity(layer) -> str:
    """What a reader tells a layer by; the same for layers that look alike."""
    shown = ("type", "label", "text", "matrix", "value", "x", "y", "z", "c", "group")
    columns = ("y2", "yerr", "xerr", "y_lower", "y_upper")
    return json.dumps([getattr(layer, name) for name in (*shown, *columns)])


def _layer_forms(layers) -> list[dict]:
    """Quick-edit forms with the identity their unapplied text belongs to.

    Layers that look alike are told apart by all they hold and by how many there
    are, so text typed for one of them never moves to another.
    """
    identities = [_layer_identity(layer) for layer in layers]
    alike = Counter(identities)
    for i, identity in enumerate(identities):
        if alike[identity] > 1:
            digest = hashlib.sha256(repr(layers[i]).encode()).hexdigest()
            identities[i] = f"{identity} {alike[identity]} {digest}"
    twins, seen = Counter(identities), Counter()
    forms = []
    for index, (layer, identity) in enumerate(zip(layers, identities, strict=True)):
        if twins[identity] > 1:
            seen[identity] += 1
            identity = f"{identity} {seen[identity]} of {twins[identity]}"
        forms.append({**_layer_form(index, layer), "identity": identity})
    return forms


def _layer_form(index: int, layer) -> dict:
    """The everyday fields of one layer; its JSON form holds all of them."""
    optional = LAYER_TYPES[layer.type]["optional"]
    fields = []
    if layer.type in ("text", "annotate"):
        fields.append(["text", "Text", "text", layer.text or ""])
    if "label" in optional and (layer.label or not layer.group):
        fields.append(["label", "Legend label", "text", layer.label or ""])
    for name, label in _COLUMNS.get(layer.type, ()):
        fields.append([name, label, "column", column_text(getattr(layer, name) or "")])
    if layer.type in _VALUE_LABELS:
        fields.append(["value_labels", "Value labels", "check", layer.value_labels])
        fields.append(["label_format", "Number format", "format", layer.label_format])
    return {
        "index": index,
        "fields": [
            {"name": name, "label": label, "kind": kind, "value": value}
            for name, label, kind, value in fields
        ],
    }


def _tag_form(spec) -> dict:
    """The tags as drawn; a figure without its own style has bold ``a)`` tags."""
    drawn = any(tag_text(spec, panel, i) for i, panel in enumerate(spec.panels))
    tags = spec.panel_tags
    if tags is None:
        tags = PanelTagSpec(style="a)", bold=drawn)
    return {
        "style": tags.style if drawn else "",
        "position": tags.position,
        "bold": tags.bold,
        "own": ", ".join(str(i) for i, p in enumerate(spec.panels) if p.label),
    }


def _shared_legend_form(spec) -> dict:
    legend = spec.shared_legend or LegendSpec(location="outside top")
    return {
        "show": spec.shared_legend is not None,
        "title": legend.title or "",
        "location": legend.location,
        "ncols": "" if legend.ncols is None else str(legend.ncols),
        "frame": legend.frame,
        "moved": legend.bbox_to_anchor is not None,
    }


def form_data(spec, index: int, *, series=None) -> dict:
    """Current values of the forms both editors offer for panel ``index``."""
    panel = spec.panels[index]
    legend = panel.legend
    dates = {}
    for name in ("x", "y", "y2"):
        axis = getattr(panel, name)
        if axis is not None and axis.temporal is not None:
            zone = axis.temporal.timezone or "UTC"
            limits = [day_text(day, zone) for day in axis.limits or ()]
            dates[name] = {"zone": zone, "limits": limits or ["", ""]}
    return {
        "choices": CHOICES,
        "columns": [column_text(name) for name in spec.data.columns],
        "legend": {
            "show": legend.show,
            "title": legend.title or "",
            "location": legend.location,
            "ncols": "" if legend.ncols is None else str(legend.ncols),
            "frame": legend.frame,
            "moved": legend.bbox_to_anchor is not None,
        },
        "shared_legend": _shared_legend_form(spec),
        "tags": _tag_form(spec),
        "policy": spec.layout_policy or "",
        "series": (_series(spec) if series is None else series)[:_MAX_SERIES],
        "layers": _layer_forms(panel.layers),
        "dates": dates,
        "center": ["0", "0"],
        "grid": list(spec.layout or [1, max(len(spec.panels), 1)]),
        "panels": [
            {"name": _panel_name(item, i), "empty": _is_empty(item)}
            for i, item in enumerate(spec.panels)
        ],
    }


def _visible_center(ax, panel) -> list[str]:
    result = []
    for name in ("x", "y"):
        low, high = map(float, getattr(ax, f"get_{name}lim")())
        temporal = getattr(panel, name).temporal
        if temporal is None:
            scale = getattr(ax, f"get_{name}scale")()
            middle = _middle(low, high, scale)
            short = f"{middle:.15g}"
            inside = min(low, high) < float(short) < max(low, high)
            result.append(short if inside else repr(middle))
        else:
            middle = low + (high - low) / 2
            # The coarsest clock step that stays in view reads best.
            steps = (round(middle * n) / n for n in (1440, 86400, 86400 * 10**6))
            shown = (day for day in steps if min(low, high) < day < max(low, high))
            result.append(day_text(next(shown, middle), temporal.timezone))
    return result


def _number(fields: dict, name: str, kind=int):
    try:
        return kind(fields[name])
    except (KeyError, ValueError):
        word = "a whole number" if kind is int else "a number"
        raise ValueError(f"{name} must be {word}") from None


def _add_layer(spec, fields: dict, panel: int) -> LayerSpec:
    kind = fields["layer_type"]
    layer = LayerSpec(
        type=kind,
        citation=fields.get("citation") or None,
        href=fields.get("href") or None,
    )
    if kind in ("text", "annotate"):
        axes = spec.panels[panel]
        at = [_coordinate(fields.get(n, ""), n, getattr(axes, n)) for n in ("x", "y")]
        return replace(layer, text=fields.get("text", ""), at=at)
    layer = replace(
        layer,
        x=_column(fields.get("x", "")),
        y=_column(fields.get("y", "")),
        group=_column(fields.get("group", "")) or None,
        label=fields.get("label") or None,
    )
    if kind not in ("band", "errorbar"):
        return layer
    yerr, xerr, lower, upper = (
        _column(fields.get(name, "")) or None
        for name in ("yerr", "xerr", "y_lower", "y_upper")
    )
    if (lower is None) != (upper is None) or (kind == "band" and lower is None):
        raise ValueError(f"{kind} needs both a lower and an upper column")
    if kind == "band":
        return replace(layer, y=lower, y2=upper)
    if not (lower or yerr or xerr):
        raise ValueError(
            "errorbar needs an error column, or a lower and an upper column"
        )
    return replace(layer, yerr=yerr, xerr=xerr, y_lower=lower, y_upper=upper)


def _update_layer(spec, fields: dict, panel: int) -> list:
    index = _number(fields, "layer_index")
    layers = spec.panels[panel].layers
    if not 0 <= index < len(layers):
        raise ValueError(f"panel {panel} has no layer {index}")
    params = {}
    for item in _layer_form(index, layers[index])["fields"]:
        name, kind = item["name"], item["kind"]
        if kind == "check":
            value = name in fields
        else:
            value = fields.get(name, "") or ("g" if kind == "format" else "")
        stored = item["value"]
        if kind == "text":
            stored = _newlines(stored)
        if value != stored:
            if kind == "column":
                value = _column(str(value))
            # Empty text stays text in an annotation; elsewhere it means unset.
            params[name] = None if value == "" and name != "text" else value
    return [A.UpdateLayer(index, params, panel)] if params else []


def _legend_params(legend, fields: dict) -> dict:
    """What a legend form changes, apart from whether the legend shows."""
    title = fields.get("title") or None
    if legend.title and title == _newlines(legend.title):
        title = legend.title
    params = {
        "title": title,
        "location": fields.get("location", legend.location),
        "frame": "frame" in fields,
        "ncols": _number(fields, "ncols") if fields.get("ncols") else None,
    }
    if params["location"] != legend.location:
        # A dragged position would hide the location chosen here.
        params["bbox_to_anchor"] = None
    return {k: v for k, v in params.items() if getattr(legend, k) != v}


def _update_legend(spec, fields: dict, panel: int) -> list:
    legend = spec.panels[panel].legend
    params = _legend_params(legend, fields)
    if ("show" in fields) != legend.show:
        params["show"] = "show" in fields
    return [A.UpdateLegend(params, panel)] if params else []


def _set_shared_legend(spec, fields: dict) -> list:
    current = spec.shared_legend
    legend = current or LegendSpec(location="outside top")
    params = _legend_params(legend, fields)
    if "show" not in fields:
        if current is None and params:
            raise ValueError("tick “One legend for all panels” to draw this legend")
        return [A.SetSharedLegend(None)] if current is not None else []
    if current is not None and not params:
        return []
    return [A.SetSharedLegend(replace(legend, **params))]


def _set_tags(spec, fields: dict) -> list:
    current = _tag_form(spec)
    style = fields.get("style", "")
    position = fields.get("position", current["position"])
    bold = "bold" in fields
    look = (position, bold) != (current["position"], current["bold"])
    if not style:
        if not current["style"]:
            if look:
                raise ValueError("choose a tag style to draw tags")
            return []
        # A letter set on one panel is drawn without the figure's setting too.
        own = [
            A.SetPanelLabel(None, panel=i)
            for i, panel in enumerate(spec.panels)
            if panel.label
        ]
        return [A.SetPanelTags(None), A.SetAutoLabel(False), *own]
    if style == current["style"] and not look:
        return []
    tags = PanelTagSpec.from_dict({"style": style, "position": position, "bold": bold})
    return [A.SetPanelTags(tags), A.SetAutoLabel(True)]


def _marker_look(theme, layer, key, index, layer_slot) -> str:
    """Resolve the named or automatic marker in this series' drawing slot."""
    for source in (layer.native_style, layer):
        if source is not None and source.marker is not None:
            return _marker_choice(source.marker)
    slot = index if layer_slot is None else layer_slot
    cycle = theme.redundant_encoding and (
        layer.group is not None or layer_slot is not None
    )
    marker = layer_cue(theme, "markers", layer, key, slot, cycle)
    return _marker_choice(marker or ("o" if layer.type in _DOTS else ""))


def _looks(spec, names) -> dict:
    """Colour and marker that each layer draws for the series ``names``."""
    from matplotlib.colors import to_hex

    from ._render import _count_colors
    from ._semantics import raw_key, shared_scale_domains
    from .theme import _layer_cue_slots, _palette_colors

    theme, looks = spec.theme, {}
    domains = shared_scale_domains(spec)
    shared = sum(domain["colors"] for domain in domains.values())
    cycle = _palette_colors(theme.palette, max(3, _count_colors(spec, domains=domains)))
    for pi, panel in enumerate(spec.panels):
        columns = panel_columns(spec.data.columns, panel)
        colors = SeriesColors(theme, cycle[shared:] or cycle, panel, columns)
        slots = _layer_cue_slots(theme, panel)
        for li, layer in enumerate(panel.layers):
            if layer.type in _UNNAMED or layer.semantics is not None:
                continue
            colors.enter(li)
            levels = present_groups(columns, layer, panel)
            shown = set(map(raw_key, levels))
            marked = "marker" in LAYER_TYPES[layer.type]["optional"]
            native = layer.native_style
            for index, key in enumerate(layer.hue_order or levels):
                # Reserved slots consume a colour even when they draw nothing.
                color = colors.take(layer, key) if layer.c is None else None
                name = str(key) if layer.group else layer.label
                if name not in names or raw_key(key) not in shown:
                    continue
                look = looks[pi, li, name] = {}
                if color is not None:
                    color = (native and native.color) or color
                    with suppress(ValueError):
                        color = to_hex(color, keep_alpha=True)
                    look["color"] = color
                if marked:
                    look["marker"] = _marker_look(
                        theme, layer, key, index, slots.get(li)
                    )
    return looks


def _style_series(spec, fields: dict) -> list:
    """Make every submitted series look as the form says.

    A colour or marker stored in a layer wins over the named look, so it moves
    into the named look of every series it covers when one of them changes,
    also of those the form has no room to list. A name can hold one look only,
    so a move that would repaint another layer of that name is refused.
    """
    numbers = {v: k[5:] for k, v in fields.items() if k.startswith("name_")}
    rows = []
    for row in _series(spec):
        number = numbers.get(row["key"])
        changes = {}
        for field in ("color", "marker"):
            value = fields.get(f"{field}_{number}")
            if value is None or not row[f"has_{field}"]:
                continue
            old = row[field]
            if field == "color":
                value, old = value.strip(), old.strip()
            if value != old:
                changes[field] = value or None
        rows.append((row, changes))
    moved = {
        own[:4] for row, changes in rows for own in row["own"] if own[2] in changes
    }
    styles = dict(spec.theme.series_styles or {})
    kept: dict = {}
    for row, changes in rows:
        name = row["name"]
        for *own, value in row["own"]:
            if tuple(own) in moved and own[2] not in changes:
                # The native value comes last and is the one drawn. Empty text
                # is no marker in a layer, but may mean circles in a name.
                kept.setdefault(name, {})[own[2]] = value or "none"
        changes |= kept.get(name, {})
        if changes:
            style = replace(styles.get(name) or SeriesStyleSpec(), **changes)
            styles[name] = style
            if style == SeriesStyleSpec():
                del styles[name]
    updates: dict = {}
    for pi, li, field, native in moved:
        params = updates.setdefault((pi, li), {})
        if native:
            current = (
                params.get("native_style") or spec.panels[pi].layers[li].native_style
            )
            params["native_style"] = replace(current, **{field: None})
        else:
            params[field] = None
    actions: list = [
        A.UpdateLayer(li, updates[pi, li], pi) for pi, li in sorted(updates)
    ]
    if styles != (spec.theme.series_styles or {}):
        actions.append(A.SetSeriesStyles(styles or None))
    if kept:
        after = _looks(reduce_all(spec, actions), kept)
        for place, look in _looks(spec, kept).items():
            name = place[2]
            for field in kept[name]:
                if field in look and look[field] != after[place][field]:
                    word = "colour" if field == "color" else "marker"
                    raise ValueError(
                        f"“{name}” is drawn with more than one {word}; give it one "
                        f"{word} in all its layers first"
                    )
    return actions


def _set_grid(spec, fields: dict) -> list:
    """Set the grid; panels beyond it go only after they have been named."""
    rows, cols = _number(fields, "rows"), _number(fields, "cols")
    if rows < 1 or cols < 1:
        raise ValueError("rows and columns must be 1 or more")
    grid = A.SetLayout(rows, cols)
    keep = rows * cols
    surplus = spec.panels[keep:]
    lost = [
        _panel_name(panel, i)
        for i, panel in enumerate(surplus, keep)
        if not _is_empty(panel)
    ]
    # The consent names the panels it was given for.
    if lost and fields.get("remove") != ", ".join(lost):
        raise ValueError(
            f"a {rows}x{cols} grid has no room for {', '.join(lost)}. "
            "Confirm the removal below the grid size, or choose a larger grid"
        )
    if not surplus:
        return [grid]
    ids = allocated_ids(spec)
    # Only named panels can be removed, and a grid of its own may hold insets.
    return [A.SetMosaic([ids]), *[A.RemovePanel(i) for i in ids[: keep - 1 : -1]], grid]


def form_actions(spec, fields: dict) -> list:
    """Translate one submitted form of either editor into actions, one undo step.

    ``fields`` holds the text of every submitted control; ``type`` names the form.
    """
    fields = {name: text.replace("\r\n", "\n") for name, text in fields.items()}
    kind = fields.get("type")
    panel = _number({"panel": fields.get("panel") or "0"}, "panel")
    if not 0 <= panel < len(spec.panels):
        raise ValueError(f"no panel {panel}")
    match kind:
        case "add_layer":
            return [A.AddLayer(_add_layer(spec, fields, panel), panel=panel)]
        case "update_layer":
            actions = _update_layer(spec, fields, panel)
        case "update_legend":
            actions = _update_legend(spec, fields, panel)
        case "set_shared_legend":
            actions = _set_shared_legend(spec, fields)
        case "set_panel_tags":
            actions = _set_tags(spec, fields)
        case "set_series_styles":
            actions = _style_series(spec, fields)
        case "reset_legend_position":
            return [A.UpdateLegend({"bbox_to_anchor": None}, panel)]
        case "set_layout_policy":
            return [A.SetLayoutPolicy(fields.get("name") or None)]
        case "set_layout":
            return _set_grid(spec, fields)
        case "set_limits":
            name = fields["axis"]
            low, high = fields.get("lo", "").strip(), fields.get("hi", "").strip()
            if not low and not high:
                return [A.SetLimits(name, None, None, panel=panel)]
            if not low or not high:
                raise ValueError(
                    "both lower and upper limits are required; leave both empty "
                    "for automatic limits"
                )
            axis = getattr(spec.panels[panel], name, None)
            lo = _coordinate(low, "lower limit", axis)
            hi = _coordinate(high, "upper limit", axis)
            return [A.SetLimits(name, lo, hi, panel=panel)]
        case _:
            raise ValueError(f"unknown editor action type {kind!r}")
    if not actions:
        raise ValueError("nothing was changed in this form")
    return actions


def extract_layout(spec, fig, index: int, *, series=None) -> dict:
    if not 0 <= index < len(spec.panels):
        return {}
    ax = next(
        (a for a in native_axes(fig) if getattr(a, "_mudplot_panel", None) == index),
        None,
    )
    if ax is None:
        return {}
    panel = spec.panels[index]
    # PNG truncates fractional size * DPI. Normalize against the saved canvas,
    # keeping each native coordinate frame distinct from image fractions.
    width, height = fig.canvas.get_width_height()

    def image_bbox(transform):
        low, high = transform.transform(((0, 0), (1, 1)))
        return [
            float(low[0] / width),
            float(low[1] / height),
            float(high[0] / width),
            float(high[1] / height),
        ]

    result = {
        "is_3d": panel.projection == "3d",
        "panel": index,
        "panel_id": panel.panel_id,
        "suggested_panel_id": allocated_ids(spec)[index],
        "panel_bbox": image_bbox(ax.transAxes),
        "figure_bbox": image_bbox(fig.transFigure),
        "image_size": [width, height],
        "xlim": list(ax.get_xlim()),
        "ylim": list(ax.get_ylim()),
        "xscale": ax.get_xscale(),
        "yscale": ax.get_yscale(),
        "text_layers": [],
        "handles": [],
        "data_drag_disabled": panel.projection != "2d",
        "form": {
            **form_data(spec, index, series=series),
            "center": _visible_center(ax, panel),
        },
    }
    order = getattr(ax, "_mudplot_cluster_order", None)
    if order is not None and len(panel.layers) == 1:
        layer = panel.layers[0]
        cluster, display = layer.cluster, layer.heatmap
        derived = getattr(ax, "_mudplot_matrix_cuts", {})
        cuts = {}
        for name, plural, label_field in (
            ("row", "rows", "ylabels"),
            ("col", "cols", "xlabels"),
        ):
            count = len(order[plural])
            if count < 2 or (
                cluster is not None and not getattr(cluster, name + "_cluster")
            ):
                continue
            labels = None if display is None else getattr(display, label_field)
            config = None if cluster is None else getattr(cluster, name + "_cut")
            cuts[name] = {
                "items": [
                    {"index": i, "label": str(i) if labels is None else labels[i]}
                    for i in range(count)
                ],
                "height": None if config is None else config.height,
                "anchor": None if config is None else config.anchor,
                "partition": derived.get(name),
            }
        if cuts:
            result["matrix_cuts"] = cuts

    def handle(kind, display_point, *, layer_index=None):
        x, y = display_point[0] / width, display_point[1] / height
        if not all(math.isfinite(float(v)) for v in (x, y)):
            return
        result["handles"].append(
            {
                "kind": kind,
                "imgx": float(x),
                "imgy": float(y),
                "panel_id": panel.panel_id,
                "panel": index,
                "layer_index": layer_index,
            }
        )

    legend = panel_legend(ax)
    if legend is not None:
        box = legend.get_window_extent(fig.canvas.get_renderer())
        center = ((box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2)
        handle("legend", center)
    title = getattr(ax, "_mudplot_title_artist", None)
    if title is not None and panel.projection != "3d":
        handle("title", title.get_transform().transform(title.get_position()))
    # Never approximate non-Cartesian data transforms by Cartesian interpolation.
    # Polar titles retain axes fractions; legends retain figure fractions.
    if panel.projection != "2d":
        return result
    secondary = getattr(ax, "_mudplot_secondary_axis", None)
    reasons = []
    for target_name, target in (("primary", ax), ("y2", secondary)):
        if target is None:
            continue
        unsupported = [
            f"{name}={getattr(target, 'get_' + name + 'scale')()}"
            for name in ("x", "y")
            if getattr(target, "get_" + name + "scale")() not in ("linear", "log")
        ]
        reason = (
            f"{target_name} data-anchor dragging is unavailable for "
            + ", ".join(unsupported)
            + "; edit coordinates with JSON."
            if unsupported
            else None
        )
        if reason:
            reasons.append(reason)
            if target_name == "primary":
                result["data_drag_disabled"] = True
        for artist in target.texts:
            layer_index = getattr(artist, "_mudplot_layer_index", None)
            if layer_index is None:
                continue
            layer = panel.layers[layer_index]
            entry = {"index": layer_index, "type": layer.type, "at": list(layer.at)}
            if target is secondary:
                entry.update(ylim=list(target.get_ylim()), yscale=target.get_yscale())
            result["text_layers"].append(entry)
            frame = getattr(artist, "_mudplot_annotation_frame", None)
            if frame is not None:
                entry["coordinates"] = frame
                if frame != "data":
                    entry["drag_disabled_reason"] = (
                        f"{frame}-fraction anchors are editable through stored "
                        "values, not data drags."
                    )
                    continue
            if reason:
                entry["drag_disabled_reason"] = reason
                continue
            handle(
                "layer-at",
                artist.get_transform().transform(artist.get_position()),
                layer_index=layer_index,
            )
            if (
                result["handles"]
                and result["handles"][-1]["layer_index"] == layer_index
            ):
                result["handles"][-1].update(
                    bbox=image_bbox(target.transAxes),
                    xlim=list(target.get_xlim()),
                    ylim=list(target.get_ylim()),
                    xscale=target.get_xscale(),
                    yscale=target.get_yscale(),
                    label=f"{layer.type} layer {layer_index + 1}",
                )
    if reasons:
        result["data_drag_reason"] = " ".join(reasons)
    return result


@matplotlib_context()
def render_preview(spec):
    """Return PNG and all panel metadata from one bounded native figure render."""
    import io

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from ._render import _preview_dpi, _save_figure, render
    from .validate import assert_valid

    assert_valid(spec)
    preview = replace(spec, dpi=_preview_dpi(spec))
    fig = render(preview)
    try:
        buffer = io.BytesIO()
        _save_figure(fig, preview, buffer, "png")
        series = _series(spec)
        layouts = [
            extract_layout(spec, fig, i, series=series) for i in range(len(spec.panels))
        ]
        return buffer.getvalue(), layouts
    finally:
        plt.close(fig)


def _main(arguments: list[str]) -> int:
    """``SPEC FIELDS OUT``: apply one submitted form, for the Rust editor."""
    from .io import load_spec, save_spec
    from .reducer import reduce
    from .validate import assert_valid

    source, submitted, out = arguments
    try:
        spec = load_spec(source)
        with open(submitted, encoding="utf-8") as file:
            fields = json.load(file)
        for action in form_actions(spec, fields):
            spec = reduce(spec, action)
        assert_valid(spec)
    except (ValueError, TypeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    save_spec(spec, out)
    return 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
