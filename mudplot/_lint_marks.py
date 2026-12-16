"""Source-local publication mark checks. Configuration is not a rendered proof."""

from __future__ import annotations

import math
from collections import Counter
from contextlib import suppress
from dataclasses import dataclass

import numpy as np

from ._facet import panel_columns
from ._lint import LintIssue
from ._native_geometry import extended_geometry
from .color import convert as cv
from .color.cvd import simulate
from .color.distance import delta_e2000
from .theme import (
    _BAR_EDGE,
    STROKE_PROFILES,
    _bar_line_width,
    _bar_outline,
    _layer_cue_slots,
    _palette_colors,
)

CODES = {
    "color-separation": "Change a series colour or choose a different palette.",
    "grayscale-separation": (
        'Use palette(profile="mono-lightstep") for distinct grey levels, or '
        '"mono-pattern" with grouped marks and hatches instead of lightness.'
    ),
    "background-contrast": "Choose a stronger colour against the panel background.",
    "noncolor-cues": "Differentiate the marker, dash or hatch; or label data directly.",
}
RAW = {"line", "scatter", "bar"}
ABSENT = (None, "none", "None", "", " ")
_HATCH_SYMBOLS = frozenset(r"-+|/\xXoO.*")


def bar_cue(hatch: str | None) -> tuple | None:
    """Count the primitives Matplotlib tiles; aliases and order do not add a cue."""
    if not hatch:
        return ("bar",)
    counts = Counter(hatch)
    if not counts.keys() <= _HATCH_SYMBOLS:
        return None
    grid = counts["+"]
    cross = counts["x"] + counts["X"]
    return (
        "bar",
        counts["-"] + grid,
        counts["|"] + grid,
        counts["/"] + cross,
        counts["\\"] + cross,
        counts["o"],
        counts["O"],
        counts["."],
        counts["*"],
    )


@dataclass
class Mark:
    panel: int
    layer: int
    group: str | None = None
    slot: int | None = None
    rgb: tuple | None = None
    background: tuple | None = None
    cue: tuple | None = None
    reason: str = "no single visible data-mark style could be resolved"
    group_repr: str | None = None  # typed source key; references use string keys

    def where(self):
        text = f"panel {self.panel} layer {self.layer}"
        if self.group is not None:
            text += f" group {self.group_repr or repr(self.group)}"
        if self.slot is not None:
            text += f" legend entry {self.slot}"
        return text


def composite(rgba, background):
    if rgba is None or rgba[3] == 0:
        return None
    if rgba[3] == 1:
        return tuple(rgba[:3])
    if background is None:
        return None
    return tuple(
        a * rgba[3] + b * (1 - rgba[3])
        for a, b in zip(rgba[:3], background, strict=True)
    )


def _literal(color, alpha, cycle):
    if color is None:
        return None
    if isinstance(color, str) and color.startswith("C") and color[1:].isdigit():
        if not cycle:
            return None
        color = cycle[int(color[1:]) % len(cycle)]
    try:
        from matplotlib.colors import to_rgba
    except ImportError:  # colour-only installation; an unknown name isn't black
        if not isinstance(color, str) or not color.startswith("#"):
            return None
        digits = color[1:]
        if len(digits) in (3, 4):
            digits = "".join(c * 2 for c in digits)
        if len(digits) not in (6, 8):
            return None
        try:
            rgba = bytes.fromhex(digits[:6] + (digits[6:] or "ff"))
        except ValueError:
            return None
        return (*[c / 255 for c in rgba[:3]], rgba[3] / 255 if alpha is None else alpha)
    try:
        return to_rgba(color, alpha)
    except ValueError:
        return None


def _simple(layer, panel):
    y = panel.y2 if layer.axis == "y2" else panel.y
    return (
        layer.type in RAW
        and panel.projection == "2d"
        and y is not None
        and layer.semantics is None
        and layer.c is None
        and layer.orient == "v"
        and layer.line is None
        and layer.order is None
        and not layer.transforms
        and not extended_geometry(layer)
        and all(
            a.scale == "linear" and a.limits is None and a.temporal is None
            for a in (panel.x, y)
        )
    )


def _geometry(columns, layer):
    """Match raw hue reservations and finite-row omission, without native axes."""
    # Native typed orders can name reserved/empty levels. Do not merge two
    # distinct typed levels that stringify to the same reference key.
    from ._semantics import category_key

    groups = columns[layer.group] if layer.group else None
    levels = (
        layer.hue_order
        if layer.hue_order is not None
        else (list(dict.fromkeys(groups)) if groups is not None else [None])
    )
    key = category_key if layer.hue_order is not None else lambda v: v
    # last point, any finite point, any nonzero segment, any nonzero bar.
    rows = {key(level): [None, False, False, False] for level in levels}
    for i, (x, y) in enumerate(zip(columns[layer.x], columns[layer.y], strict=True)):
        bucket = rows.get(key(groups[i] if groups is not None else None))
        if bucket is None:
            continue
        if isinstance(x, str):
            with suppress(ValueError):  # non-numeric strings are categorical positions
                x = float(x)
        valid = x is not None and (isinstance(x, str) or math.isfinite(x))
        point = (x, y) if valid and y is not None and math.isfinite(y) else None
        if point is not None:
            bucket[1] = True
            bucket[2] |= bucket[0] is not None and bucket[0] != point
            bucket[3] |= y != 0
        bucket[0] = point
    for level in levels:
        _, present, stroke, area = rows[key(level)]
        if present or layer.hue_order is not None:
            yield level, present, stroke, area


def _configured(
    mark, layer, theme, index, count, color, cycle, rc, stroke, area, layer_slot
):
    style = layer.native_style
    alpha = layer.alpha if style is None or style.alpha is None else style.alpha
    if style is not None and style.color is not None:
        color = style.color
    rgba = _literal(color, alpha, cycle)
    if alpha <= 0 or (rgba is not None and rgba[3] == 0) or layer.path_effects:
        return
    grouped = theme.redundant_encoding and (
        layer.group is not None or layer_slot is not None
    )
    if layer_slot is not None:
        index = layer_slot

    def trait(name, fallback):
        v = getattr(style, name, None)
        return fallback if v is None else v

    marker = trait("marker", layer.marker)
    if marker is None and grouped and theme.markers:
        marker = theme.markers[index % len(theme.markers)]
    ms = trait("marker_size", layer.marker_size)
    if layer.type == "bar":
        edge, width = _bar_outline(layer, color, theme)
        if width > 0 and (edge != _BAR_EDGE or width != _bar_line_width(theme)):
            mark.reason = "independent bar edge ink requires the rendered patch"
            return
        if not area or layer.bar_width == 0 or layer.yerr or layer.y_lower:
            return
        hatch = (
            theme.hatches[index % len(theme.hatches)]
            if grouped and (count > 1 or layer_slot is not None) and theme.hatches
            else ""
        )
        if hatch:
            ink = rc.get("hatch.color")
            if ink == "edge":
                ink = edge
            hatch_rgba = _literal(ink, alpha, cycle)
            if hatch_rgba is None:
                mark.reason = "hatch ink requires the rendered patch"
            else:
                body = composite(rgba, mark.background)
                visible = (
                    (theme.stroke is not None or rc.get("hatch.linewidth", 0) > 0)
                    and hatch_rgba[3] > 0
                    and composite(hatch_rgba, body) != body
                )
                mark.cue = bar_cue(hatch if visible else None)
        else:
            mark.cue = bar_cue(None)
    else:
        if layer.type == "scatter":
            marker = "o" if marker is None else marker
            ms = 6 if ms is None else ms
        else:
            marker = rc.get("lines.marker") if marker is None else marker
            ms = rc.get("lines.markersize") if ms is None else ms
        if marker in ABSENT or ms is None or ms <= 0:
            marker = None
        dash = None
        if layer.type == "line" and stroke:
            width = trait("line_width", layer.line_width)
            if width is None:
                width = (
                    STROKE_PROFILES[theme.stroke].line
                    if theme.stroke
                    else rc.get("lines.linewidth")
                )
            dash = trait("line_style", layer.line_style)
            if dash is None:
                dash = (
                    theme.line_styles[index % len(theme.line_styles)]
                    if grouped and theme.line_styles
                    else "-"
                )
            if width is None or width <= 0 or dash in ABSENT:
                dash = None
            else:
                aliases = {"solid": "-", "dashed": "--", "dotted": ":", "dashdot": "-."}
                dash = aliases.get(str(dash), dash)
        if not marker and not dash:
            return
        if (
            layer.edge_color
            or (style and (style.face_color or style.edge_color))
            or (
                layer.type == "scatter"
                and rc.get("scatter.edgecolors", "face") != "face"
            )
            or (
                marker
                and layer.type == "line"
                and any(
                    rc.get(k, "auto") != "auto"
                    for k in ("lines.markerfacecolor", "lines.markeredgecolor")
                )
            )
        ):
            mark.reason = "independent marker face/edge colours require native artists"
            return
        edge_width = (
            trait("line_width", layer.line_width)
            if layer.type == "scatter"
            else trait("marker_edge_width", rc.get("lines.markeredgewidth"))
        )
        if marker and marker in ("x", "+") and edge_width == 0:
            return
        mark.cue = ("glyph", marker, dash)
    mark.rgb = composite(rgba, mark.background)
    if mark.rgb is None or mark.rgb == mark.background:
        mark.cue = None
        if mark.rgb is not None:
            mark.reason = "mark matches the panel background"


def configured_marks(spec):
    """Only consume the raw renderer's cycle while its cursor is known."""
    from ._render import _count_colors
    from ._semantics import shared_scale_domains

    try:
        from matplotlib import rcParams as rc
    except ImportError:
        rc = {}
    palette = spec.theme.palette
    try:
        domains = shared_scale_domains(spec)
        shared = sum(d["colors"] for d in domains.values())
        # Regression curve counts depend on a fit. Static lint never fits a model.
        needs_fit = any(
            l.type == "regplot" and l.semantics is not None and not l.color
            for p in spec.panels
            for l in p.layers
        )
        cycle = (
            []
            if needs_fit and palette.colors is None
            else _palette_colors(palette, max(3, _count_colors(spec, domains=domains)))
        )
    except (KeyError, TypeError, ValueError, OverflowError):
        shared, cycle = 0, []
    face = rc.get("savefig.facecolor", "auto")
    if face == "auto":
        face = rc.get("figure.facecolor")
    paper = composite(_literal(face, None, cycle), None)
    bg = (
        None
        if rc.get("savefig.transparent")
        else composite(_literal(rc.get("axes.facecolor"), None, cycle), paper)
    )
    for pi, panel in enumerate(spec.panels):
        marks = []
        cursor = 0
        local = cycle[shared:] or cycle
        columns = panel_columns(spec.data.columns, panel)
        layer_slots = _layer_cue_slots(spec.theme, panel)
        panel_bg = (
            bg
            if all(l.type in RAW | {"text", "annotate"} for l in panel.layers)
            else None
        )
        for li, layer in enumerate(panel.layers):
            if layer.type in ("text", "annotate"):
                if cursor is not None and not layer.color:
                    cursor += 1
                continue
            if not _simple(layer, panel):
                marks.append(
                    Mark(pi, li, reason=f"unsupported {layer.type} geometry or mapping")
                )
                cursor = None
                continue
            try:
                geometry = list(_geometry(columns, layer))
            except (KeyError, TypeError, ValueError, OverflowError):
                geometry = []
                cursor = None
            if not any(present for _, present, _, _ in geometry):
                marks.append(Mark(pi, li, reason="no confirmed visible data"))
            for i, (group, present, stroke, area) in enumerate(geometry):
                color = layer.color
                if color is None:
                    if layer.raw_guide_id and cycle:
                        color = cycle[i % len(cycle)]
                    elif cursor is not None and local:
                        color = local[cursor % len(local)]
                    if cursor is not None and not layer.raw_guide_id:
                        cursor += 1
                if present:
                    mark = Mark(
                        pi,
                        li,
                        str(group) if layer.group is not None else None,
                        background=panel_bg,
                        group_repr=repr(group),
                    )
                    _configured(
                        mark,
                        layer,
                        spec.theme,
                        i,
                        len(geometry),
                        color,
                        cycle,
                        rc,
                        stroke,
                        area,
                        layer_slots.get(li),
                    )
                    marks.append(mark)
        yield marks


def _closest(rgb):
    """One witness per check. O(n) working memory, no list of pairs/reports."""
    labs = np.asarray(
        [
            cv.srgb_to_lab(rgb),
            *(cv.srgb_to_lab(simulate(rgb, kind)) for kind in ("protan", "deutan")),
        ]
    )
    order = np.argsort(labs[0, :, 0], kind="stable")
    gaps = np.diff(labs[0, order, 0])
    g = int(gaps.argmin())
    gray = float(gaps[g]), order[g], order[g + 1]
    best = (math.inf, 0, 1, 0)
    for i in range(1, len(rgb)):
        distances = delta_e2000(labs[:, i : i + 1], labs[:, :i])
        view, j = np.unravel_index(distances.argmin(), distances.shape)
        if distances[view, j] < best[0]:
            best = float(distances[view, j]), int(j), i, int(view)
            if best[0] == 0:
                break
    return best, gray


def assess_marks(panels, issues, mode):
    def emit(mark, code, level, message, measured=True):
        issues.append(
            LintIssue(
                level,
                f"{mode} {mark.where()}: {code}: {message}",
                code,
                CODES[code],
                mark.panel,
                mark.layer,
                mark.group,
                mark.slot,
                measured,
            )
        )

    for marks in panels:
        for mark in marks:
            for code in CODES:
                value = mark.cue if code == "noncolor-cues" else mark.rgb
                if (
                    code in ("color-separation", "grayscale-separation")
                    and value == mark.background
                ):
                    value = None
                if value is None or (
                    code == "background-contrast" and mark.background is None
                ):
                    emit(mark, code, "warning", f"unmeasured ({mark.reason}).", False)
            if mark.rgb is not None and mark.background is not None:
                lum = cv.srgb_to_linear([mark.rgb, mark.background]) @ [
                    0.2126,
                    0.7152,
                    0.0722,
                ]
                ratio = (max(lum) + 0.05) / (min(lum) + 0.05)
                emit(
                    mark,
                    "background-contrast",
                    "ok" if ratio >= 3 else "warning",
                    f"{cv.srgb_to_hex(mark.rgb)} on {cv.srgb_to_hex(mark.background)}: "
                    f"{ratio:.2f}:1 (3:1 heuristic, not WCAG certification).",
                )
        known = [m for m in marks if m.rgb is not None and m.rgb != m.background]
        if len(known) > 1:
            color, gray = _closest(np.asarray([m.rgb for m in known]))
            vision = ("normal", "protan", "deutan")[color[3]]
            for code, (value, i, j), threshold, metric in (
                (
                    "color-separation",
                    color[:3],
                    8,
                    f"ΔE00 ({vision}; normal/protan/deutan)",
                ),
                ("grayscale-separation", gray, 3, "L* gap"),
            ):
                if value < threshold or len(known) == len(marks):
                    emit(
                        known[i],
                        code,
                        "warning" if value < threshold else "ok",
                        f"vs {known[j].where()}: minimum {metric} {value:.2f} "
                        f"(threshold {threshold}).",
                    )
        seen = {}
        for mark in marks:
            if mark.cue is None:
                continue
            peer = seen.get(mark.cue)
            if peer is not None:
                emit(
                    peer,
                    "noncolor-cues",
                    "warning",
                    f"same marker/dash/hatch as "
                    f"{mark.where()}; not distinguished by those cues.",
                )
                break
            seen[mark.cue] = mark
        else:
            if len(seen) == len(marks) and len(seen) > 1:
                emit(
                    marks[0],
                    "noncolor-cues",
                    "ok",
                    f"all {len(seen)} measured "
                    "series in this panel have distinct marker/dash/hatch signatures.",
                )
