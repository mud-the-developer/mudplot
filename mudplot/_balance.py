"""Fit unpinned marks to the physical space left by the actual axes and guides."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
from itertools import chain, pairwise
from math import floor, inf, sqrt

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.collections import PathCollection
from matplotlib.container import BarContainer, ErrorbarContainer
from matplotlib.lines import Line2D

from ._layout_render import panel_axes
from ._lint_artists import RenderTrace, _inside, marker_overlaps, rendered_marks
from ._lint_marks import ABSENT, assess_marks
from ._native_bars import _bar_has_ink
from ._quality import assess
from .spec import AxesSpec, FontSpec, TicksSpec
from .theme import PAPER_STYLES

_MARKS = {"line", "scatter", "errorbar", "bar", "barh"}
_RULES = {"hline", "vline"}


def _eligible(spec):
    # Never run inference, repack a swarm, or resize one part of a mapped scale.
    if spec.panel_layout or spec.shared_guides:
        return False
    for panel in spec.panels:
        if panel.projection != "2d" or panel.y2 is not None:
            return False
        for layer in panel.layers:
            if (
                (layer.type not in _MARKS and layer.type not in _RULES)
                or layer.semantics is not None
                or layer.raw_guide_id is not None
                or layer.c is not None
                or layer.line is not None
                or layer.transforms
                or layer.path_effects
            ):
                return False
    return True


def _pitch(clouds):
    """Closest distinct centres (up to 12 pt) and number of occupied positions.

    Square bounds protect square as well as circular marks. Stop as soon as
    even the smallest legible glyph cannot fit, bounding bucket occupancy.
    """
    cells = defaultdict(list)
    nearest = 12.0
    count = 0
    for x, y in chain.from_iterable(clouds):
        col, row = floor(x / 12), floor(y / 12)
        cell = cells[col, row]
        if (x, y) in cell:
            continue  # Shrinking an exact tie cannot separate it.
        for i in (col - 1, col, col + 1):
            for j in (row - 1, row, row + 1):
                for a, b in cells.get((i, j), ()):
                    nearest = min(nearest, max(abs(x - a), abs(y - b)))
                    if nearest <= 2:
                        return 2.0, sum(map(len, clouds))
        cell.append((x, y))
        count += 1
    return float(nearest), count


@dataclass
class _Space:
    """Distances in graphics points. A generous mean never cancels a tight pair."""

    width: float
    height: float
    points: list = field(default_factory=list)
    bars: dict = field(default_factory=lambda: defaultdict(list))
    length: float = 0
    edge: float = 0
    fixed_diameter: float = 0
    frame_room: float = inf
    edge_caps: dict[int, float] = field(default_factory=dict)
    tip_room: float = inf
    rule_room: float = inf
    cap_positions: dict = field(default_factory=lambda: defaultdict(list))
    bar_depth: float = inf

    def intervals(self, errors, rules, scale, bars=None):
        line, _, stems = errors.lines
        if bars is not None:
            centers = np.array(
                [p.get_transform().transform((0.5, 1)) for p in bars.patches]
            )
        elif line is not None:
            centers = line.get_transform().transform(line.get_xydata())
        else:
            return
        for i, stem in enumerate(stems):
            paths = stem.get_paths()
            if not paths or len(paths) != len(centers):
                continue
            dim = 0 if i == 0 and errors.has_xerr else 1
            vertices = np.asarray([p.vertices for p in paths]).reshape(-1, 2)
            tips = stem.get_transform().transform(vertices)
            inside = _inside(tips, stem.axes.bbox).reshape(-1, 2).all(axis=1)
            inside &= _inside(centers, stem.axes.bbox)
            xy = centers[inside] * scale
            ends = tips.reshape(-1, 2, 2)[inside, :, dim] * scale
            if not len(ends):
                continue
            delta = np.abs(ends - xy[:, dim, None])
            # A side coincident with its estimate has no separate tip to expose.
            nearest = float(np.min(delta, where=delta > 0, initial=inf))
            self.tip_room = min(self.tip_room, nearest)
            self.cap_positions[dim].append(xy[:, 1 - dim])
            for rule, half_width in rules[dim]:
                for positions in (ends, xy[:, dim]):
                    distance = np.abs(positions - rule)
                    self.rule_room = min(
                        self.rule_room,
                        float(np.min(distance, where=distance > 0, initial=inf))
                        - half_width,
                    )

    def collect(self, body, layer, li, rules, scale, bounds):
        if isinstance(body, BarContainer):
            dim = int(layer.type == "barh")
            if body.errorbar is not None:
                self.intervals(body.errorbar, rules, scale, bars=body)
            for patch in body.patches:
                if not (
                    patch.get_width() and patch.get_height() and _bar_has_ink(patch)
                ):
                    continue
                box = patch.get_window_extent()
                if not bounds.overlaps(box):
                    continue
                span = box.intervaly if dim else box.intervalx
                self.bars[dim].append(tuple(sorted(span * scale)))
                depth = abs(box.width if dim else box.height) * scale
                self.bar_depth = min(self.bar_depth, depth)
            return
        if isinstance(body, ErrorbarContainer):
            self.intervals(body, rules, scale)
            body = body.lines[0]
        if isinstance(body, Line2D):
            xy = body.get_transform().transform(body.get_xydata())
            visible = _inside(xy, bounds)
            if body.get_linestyle() not in ABSENT and body.get_linewidth() > 0:
                delta = np.diff(xy, axis=0)[visible[1:] & visible[:-1]]
                self.length += float(np.hypot(delta[:, 0], delta[:, 1]).sum()) * scale
            if body.get_marker() in ABSENT or body.get_markersize() <= 0:
                return
            edge = body.get_markeredgewidth()
            diameter = body.get_markersize() + edge
        elif isinstance(body, PathCollection):
            xy = body.get_offset_transform().transform(
                np.ma.filled(body.get_offsets(), np.nan)
            )
            visible = _inside(xy, bounds)
            edge = float(np.max(body.get_linewidth(), initial=0))
            diameter = sqrt(float(np.max(body.get_sizes(), initial=0))) + edge
        else:
            return
        if not visible.any():
            return
        points = (xy[visible] - bounds.p0) * scale
        self.points.append(points)
        self.edge = max(self.edge, edge)
        if (
            layer.marker_size is not None
            or getattr(layer.native_style, "marker_size", None) is not None
        ):
            self.fixed_diameter = max(self.fixed_diameter, diameter)
            return
        # At the frame even the smallest glyph may be clipped. Do not enlarge
        # it, but don't shrink the other marks in a futile attempt to fit it.
        minimum_radius = (2.5 + edge) / 2
        for dim, span in enumerate((self.width, self.height)):
            for gaps in (points[:, dim], span - points[:, dim]):
                fits = gaps > minimum_radius
                if not fits.all():
                    cap = self.edge_caps.get(li, inf)
                    self.edge_caps[li] = min(cap, diameter - edge)
                nearest = float(np.min(gaps, where=fits, initial=inf))
                self.frame_room = min(self.frame_room, nearest)

    def sizes(self):
        area = self.width * self.height
        pitch, count = _pitch(self.points)
        # Characteristic open span: room per glyph and between tracks. Sampling
        # an unmarked straight path more frequently must not make it thinner.
        room = min(
            min(self.width, self.height) / 4,
            sqrt(area / max(1, count)),
            area / max(1, self.length),
        )
        ratio = min(1.0, max(0.0, (room - 6) / 20))
        marker = min(
            2.5 + 3.5 * ratio,
            pitch - self.edge - 1,
            2 * (pitch - 1) - self.fixed_diameter - self.edge,
            2 * (self.frame_room - 0.75) - self.edge,
        )
        marker = max(2.5, marker)
        bar = 1.45
        for spans in self.bars.values():
            spans.sort()
            width = min(b - a for a, b in spans)
            gaps = (c - b for (_, b), (c, _) in pairwise(spans))
            gap = min((g for g in gaps if g > 1e-6), default=inf)
            bar = min(bar, width * 0.13, gap * 0.6, self.bar_depth * 0.25)
        error = max(0.65, min(0.8 + 0.85 * ratio, self.tip_room / 2, self.rule_room))
        cap_pitch = inf
        for positions in self.cap_positions.values():
            separation = np.diff(np.unique(np.concatenate(positions)))
            cap_pitch = min(cap_pitch, float(np.min(separation, initial=inf)))
        return {
            "line": round(min(1.0 + 1.2 * ratio, marker * 0.5), 2),
            "marker": round(marker, 2),
            "bar": round(max(0.4, bar), 2),
            "error": round(error, 2),
            "error_marker": round(
                max(
                    2.0,
                    min(
                        marker,
                        5.5,
                        2 * self.tip_room - error - self.edge - 1,
                        2 * self.rule_room - self.edge - 1,
                    ),
                ),
                2,
            ),
            "cap": round(max(1.5, min(2 + 2.5 * ratio, cap_pitch * 0.4)), 2),
        }


def _measure(ax, panel, index, trace):
    scale = 72 / ax.figure.dpi
    space = _Space(float(ax.bbox.width * scale), float(ax.bbox.height * scale))
    rules = [[], []]
    for layer in panel.layers:
        if layer.type in _RULES:
            dim = int(layer.type == "hline")
            location = ax.transData.transform((layer.value, layer.value))[dim]
            width = 1.5 if layer.line_width is None else layer.line_width
            rules[dim].append((location * scale, width / 2))
    for li, layer in enumerate(panel.layers):
        if layer.alpha == 0:
            continue
        for _, artist in trace.bodies.get((index, li), ()):
            space.collect(artist, layer, li, rules, scale, ax.bbox)
    return space


def _fit_layer(layer, sizes, pinned, edge_cap):
    if layer.type not in _MARKS:
        return layer
    changes = {}

    def offer(key, width):
        if (
            getattr(layer, key) is None
            and getattr(layer.native_style, key, None) is None
        ):
            changes[key] = width

    bars = layer.type in ("bar", "barh")
    errors = layer.type == "errorbar"
    if not bars:
        target = sizes["error_marker" if errors else "marker"]
        offer("marker_size", min(target, edge_cap))
    if not pinned and (bars or layer.type == "line"):
        offer("line_width", sizes["bar" if bars else "line"])
    if errors or (bars and (layer.yerr or layer.y_lower)):
        offer("capsize", sizes["cap"])
        if not pinned:
            offer("error_line_width", sizes["error"])
            offer("capthick", sizes["error"])
    return replace(layer, **changes) if changes else layer


def _frame(theme, spec, spaces):
    if spec.journal or theme.context or theme.font.use_tex:
        return theme
    if any(s.width < 135 or s.height < 95 for s in spaces):
        return theme
    font = theme.font
    if font == FontSpec(family=font.family):
        font = replace(font, tick_size=10.0, label_size=11.0)
    axes, ticks = theme.axes, theme.ticks
    if theme.stroke is None:
        if axes == AxesSpec() or any(axes == p.axes for p in PAPER_STYLES.values()):
            axes = replace(axes, line_width=1.15)
        if ticks == TicksSpec() or any(ticks == p.ticks for p in PAPER_STYLES.values()):
            ticks = replace(ticks, width=1.0)
    return replace(theme, font=font, axes=axes, ticks=ticks)


def _risks(spec, figure, trace, report):
    issues = list(report.issues)
    slots = trace.displayed_slots(figure)
    assess_marks(rendered_marks(spec, figure, trace, slots), issues, "Rendered")
    issues.extend(marker_overlaps(spec, figure, trace))
    return Counter(
        (i.code, i.panel, i.layer, i.group, i.measured)
        for i in issues
        if i.level != "ok"
    )


def render_balanced(spec, fmt):
    """Keep the actual original for rollback. Never mix artists from two passes."""
    from ._render import _LINT_TRACE, render

    owned = []
    outer = _LINT_TRACE.get()

    def draw(source):
        trace = RenderTrace()
        token = _LINT_TRACE.set(trace)
        try:
            figure = render(source, fmt=fmt)
            owned.append(figure)
            return figure, trace, assess(figure, source)
        finally:
            _LINT_TRACE.reset(token)

    def finish(result, notes):
        figure, trace, report = result
        if outer is not None:
            vars(outer).update(vars(trace))
        figure.mudplot_quality = {
            **report.to_dict(),
            "policy": "balanced",
            "repairs": notes,
        }
        owned.remove(figure)
        return figure

    try:
        original = draw(spec)
        if not _eligible(spec):
            return finish(original, ["Kept the original: specialized layout or marks."])
        fig, trace, report = original
        spaces = [
            _measure(ax, spec.panels[i], i, trace)
            for i, ax in enumerate(panel_axes(fig))
        ]
        theme = _frame(spec.theme, spec, spaces)
        panels, notes, widths = [], [], {}
        pinned = theme.stroke is not None
        for i, (panel, space) in enumerate(zip(spec.panels, spaces, strict=True)):
            sizes = space.sizes()
            layers = []
            for li, layer in enumerate(panel.layers):
                fitted = _fit_layer(layer, sizes, pinned, space.edge_caps.get(li, inf))
                layers.append(fitted)
                if (
                    layer.type in ("bar", "barh")
                    and fitted.line_width != layer.line_width
                ):
                    widths[i, li] = fitted.line_width
            panels.append(replace(panel, layers=layers))
            notes.append(
                f"Panel {i}: {space.width:.0f} x {space.height:.0f} pt available; "
                f"unpinned targets (pt): {sizes}."
            )
            for li, cap in space.edge_caps.items():
                notes.append(
                    f"Panel {i}, layer {li}: marker at frame; capped at {cap:g} pt."
                )
        proposed = replace(spec, panels=panels, theme=theme)
        if proposed == spec:
            return finish(original, ["Kept the original: sizes already set."])
        candidate = draw(proposed)
        new, chosen, after = candidate
        chosen.bar_widths = widths
        for i, ax in enumerate(panel_axes(new)):
            final = _measure(ax, spec.panels[i], i, chosen)
            bounds = final.sizes()
            pairs = zip(panels[i].layers, spec.panels[i].layers, strict=True)
            for li, (layer, old) in enumerate(pairs):
                safe = _fit_layer(old, bounds, pinned, final.edge_caps.get(li, inf))
                for key in (
                    "marker_size",
                    "capsize",
                    "capthick",
                    "line_width",
                    "error_line_width",
                ):
                    if getattr(layer, key) != getattr(old, key) and (
                        getattr(layer, key) > getattr(safe, key) + 0.25
                    ):
                        reason = f"Kept original: panel {i} lost clearance."
                        return finish(original, [reason])
        risks = _risks(proposed, new, chosen, after) - _risks(spec, fig, trace, report)
        if risks:
            codes = ", ".join(sorted({key[0] for key in risks}))
            return finish(original, [f"Kept the original: sizing introduced {codes}."])
        return finish(candidate, notes)
    finally:
        for figure in owned:
            plt.close(figure)
