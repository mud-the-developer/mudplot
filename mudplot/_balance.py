"""Fit unpinned marks to the physical space left by the actual axes and guides."""

from __future__ import annotations

import re
import warnings
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
from functools import cached_property
from itertools import pairwise
from math import inf, sqrt
from typing import Any

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.collections import PathCollection
from matplotlib.container import BarContainer, ErrorbarContainer
from matplotlib.lines import Line2D
from numpy.typing import NDArray

from ._layout_render import native_axes, panel_axes
from ._lint import LintReport
from ._lint_artists import RenderTrace, _inside
from ._lint_marks import ABSENT
from ._native_bars import _bar_has_ink
from ._quality import assess
from .spec import AxesSpec, FigureSpec, FontSpec, TicksSpec
from .theme import PAPER_STYLES

_MARKS = {"line", "scatter", "errorbar", "bar", "barh"}
_RULES = {"hline", "vline"}
_WORDS = {"text", "annotate"}
# Tick and label sizes to try in a roomy figure, largest first; the last trial
# keeps the original type, so larger words alone never cost the better marks.
_TYPE_SIZES = ((10.0, 11.0), (9.25, 10.5), None)
# Distances beyond this many points no longer limit a symbol.
_REACH = 12.0


def _eligible(spec):
    # Never run inference, repack a swarm, or resize one part of a mapped scale.
    if spec.panel_layout or spec.shared_guides:
        return False
    for panel in spec.panels:
        if panel.projection != "2d" or panel.y2 is not None:
            return False
        for layer in panel.layers:
            if (
                layer.type not in _MARKS | _RULES | _WORDS
                or layer.semantics is not None
                or layer.raw_guide_id is not None
                or layer.c is not None
                or layer.line is not None
                or layer.transforms
                or (layer.path_effects and layer.type not in _WORDS)
            ):
                return False
    return True


def _low(values):
    """Tenth percentile: the closest of a few, but never one outlier of many."""
    ordered = np.sort(values)
    return float(ordered[int(0.1 * (len(ordered) - 1))]) if len(ordered) else inf


def _pitches(series):
    """Typical close distance from each series to any other centre, and the count.

    Square bounds protect square as well as circular marks. An exact tie is left
    out: no symbol size can separate it.
    """
    if not series:
        return [], 0
    everything = np.unique(np.concatenate(series), axis=0)
    pitches = []
    for points in series:
        own = np.unique(points, axis=0)
        # A few hundred centres settle the percentile of any cloud.
        own = own[np.linspace(0, len(own) - 1, min(len(own), 300)).astype(int)]
        nearest = []
        for x, y in own:
            low, high = np.searchsorted(everything[:, 0], (x - _REACH, x + _REACH))
            near = everything[low:high]
            distance = np.maximum(abs(near[:, 0] - x), abs(near[:, 1] - y))
            nearest.append(float(np.min(distance, where=distance > 0, initial=_REACH)))
        pitches.append(_low(nearest))
    return pitches, len(everything)


@dataclass
class _Space:
    """Distances in graphics points. A generous mean never cancels a tight pair."""

    width: float
    height: float
    points: list = field(default_factory=list)
    clouds: list[bool] = field(default_factory=list)  # one per entry of ``points``
    bars: dict = field(default_factory=lambda: defaultdict(list))
    length: float = 0
    edge: float = 0
    fixed_diameter: float = 0
    frame_room: list[NDArray[np.float64]] = field(default_factory=list)
    edge_caps: dict[int, float] = field(default_factory=dict)
    tip_room: list[NDArray[np.float64]] = field(default_factory=list)
    rule_room: list[NDArray[np.float64]] = field(default_factory=list)
    cap_positions: dict[int, list[NDArray[np.float64]]] = field(
        default_factory=lambda: defaultdict(list)
    )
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
            self.tip_room.append(np.min(delta, axis=1, where=delta > 0, initial=inf))
            self.cap_positions[dim].append(xy[:, 1 - dim])
            for rule, half_width in rules[dim]:
                distance = np.abs(np.column_stack((ends, xy[:, dim])) - rule)
                self.rule_room.append(
                    np.min(distance, axis=1, where=distance > 0, initial=inf)
                    - half_width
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
        self.clouds.append(isinstance(body, PathCollection))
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
        gaps = np.column_stack((points, (self.width, self.height) - points)).min(axis=1)
        fits = gaps > minimum_radius
        if not fits.all():
            cap = self.edge_caps.get(li, inf)
            self.edge_caps[li] = min(cap, diameter - edge)
        self.frame_room.append(gaps[fits])

    def symbol_limits(self, pitches):
        """Largest symbols that stay apart, or readable ones where none can."""
        for pitch, cloud in zip(pitches, self.clouds, strict=True):
            if cloud:
                # Chance neighbours may touch as long as both centres stay visible.
                yield max(4.5, 2 * pitch - self.edge)
                continue
            clear = min(
                pitch - self.edge - 1,
                2 * (pitch - 1) - self.fixed_diameter - self.edge,
            )
            # Symbols below this size would still touch, only harder to read.
            yield clear if clear >= 2.5 else 4.0
        yield max(4.0, 2 * (_low(_joined(self.frame_room)) - 0.75) - self.edge)

    def sizes(self):
        area = self.width * self.height
        pitches, count = _pitches(self.points)
        # Characteristic open span: room per glyph and between tracks. Sampling
        # an unmarked straight path more frequently must not make it thinner.
        room = min(
            min(self.width, self.height) / 4,
            sqrt(area / max(1, count)),
            area / max(1, self.length),
        )
        ratio = min(1.0, max(0.0, (room - 6) / 20))
        marker = min(2.5 + 3.5 * ratio, *self.symbol_limits(pitches))
        tip, rule = _low(_joined(self.tip_room)), _low(_joined(self.rule_room))
        bar = 1.45
        for spans in self.bars.values():
            spans.sort()
            width = min(b - a for a, b in spans)
            gaps = (c - b for (_, b), (c, _) in pairwise(spans))
            gap = min((g for g in gaps if g > 1e-6), default=inf)
            # One short bar must not thin the outline of all others.
            depth = max(0.8, self.bar_depth * 0.25)
            bar = min(bar, width * 0.13, gap * 0.6, depth)
        error = max(0.8, min(0.8 + 0.85 * ratio, tip / 2, rule))
        cap_pitch = inf
        for positions in self.cap_positions.values():
            separation = np.diff(np.unique(np.concatenate(positions)))
            cap_pitch = min(cap_pitch, float(np.min(separation, initial=inf)))
        return {
            "line": round(min(1.0 + 1.2 * ratio, marker * 0.5), 2),
            "marker": round(marker, 2),
            "bar": round(float(max(0.4, bar)), 2),
            "error": round(error, 2),
            "error_marker": round(
                max(
                    min(marker, 4.0),
                    min(
                        marker,
                        5.5,
                        2 * tip - error - self.edge - 1,
                        2 * rule - self.edge - 1,
                    ),
                ),
                2,
            ),
            "cap": round(max(2.0, min(2 + 2.5 * ratio, cap_pitch * 0.4)), 2),
        }


def _joined(parts):
    return np.concatenate(parts) if parts else np.empty(0)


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


def _size_changes(layer, sizes, pinned, edge_cap):
    """Use the same set of unpinned fields for fitting and final clearance."""
    if layer.type not in _MARKS:
        return {}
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
    return changes


def _frame(theme, spec, spaces, type_sizes):
    """Stronger axes, and larger words if the figure still has the default type."""
    if spec.journal or theme.context or theme.font.use_tex:
        return theme
    if any(s.width < 135 or s.height < 95 for s in spaces):
        return theme
    font = theme.font
    if type_sizes is not None and font == FontSpec(family=font.family):
        tick, label = type_sizes
        font = replace(font, tick_size=tick, label_size=label)
    axes, ticks = theme.axes, theme.ticks
    if theme.stroke is None:
        if axes == AxesSpec() or any(axes == p.axes for p in PAPER_STYLES.values()):
            axes = replace(axes, line_width=1.15)
        if ticks == TicksSpec() or any(ticks == p.ticks for p in PAPER_STYLES.values()):
            ticks = replace(ticks, width=1.0)
    return replace(theme, font=font, axes=axes, ticks=ticks)


def _risks(spec, figure, trace, report):
    """What each finding counts, so that a trial may not add to an old problem."""
    issues = list(report.issues)
    trace.check_marks(spec, figure, issues)
    risks = Counter()
    for issue in issues:
        if issue.level != "ok":
            counted = re.match(r"\d+", issue.message)
            key = issue.code, issue.panel, issue.layer, issue.group, issue.measured
            risks[key] += int(counted[0]) if counted else 1
    return risks


def _fitted(spec, theme, spaces):
    """The figure with every unpinned size fitted to ``spaces``, and the notes."""
    panels, notes = [], []
    pinned = theme.stroke is not None
    for i, (panel, space) in enumerate(zip(spec.panels, spaces, strict=True)):
        sizes = space.sizes()
        layers = []
        for li, layer in enumerate(panel.layers):
            cap = space.edge_caps.get(li, inf)
            changes = _size_changes(layer, sizes, pinned, cap)
            layers.append(replace(layer, **changes) if changes else layer)
        panels.append(replace(panel, layers=layers))
        notes.append(
            f"Panel {i}: {space.width:.0f} x {space.height:.0f} pt available; "
            f"unpinned targets (pt): {sizes}."
        )
        for li, cap in space.edge_caps.items():
            notes.append(
                f"Panel {i}, layer {li}: marker at frame; capped at {cap:g} pt."
            )
    return replace(spec, panels=panels, theme=theme), notes


def _crowded(spec, proposed, spaces):
    """First panel whose marks are larger than its final drawing has room for."""
    pinned = spec.theme.stroke is not None
    for i, space in enumerate(spaces):
        bounds = space.sizes()
        pairs = zip(proposed.panels[i].layers, spec.panels[i].layers, strict=True)
        for li, (layer, old) in enumerate(pairs):
            limits = _size_changes(old, bounds, pinned, space.edge_caps.get(li, inf))
            if any(getattr(layer, k) > v + 0.25 for k, v in limits.items()):
                return i
    return None


@dataclass
class _Trial:
    """One drawn version of the figure and the warnings it raised."""

    spec: FigureSpec
    figure: Any
    trace: RenderTrace
    report: LintReport
    warned: list

    def spaces(self):
        return [
            _measure(ax, self.spec.panels[i], i, self.trace)
            for i, ax in enumerate(panel_axes(self.figure))
        ]

    @cached_property
    def risks(self):
        return _risks(self.spec, self.figure, self.trace, self.report)

    @cached_property
    def written(self):
        """Names and numbers at the marks, which are left out where they lack room.

        Every version writes the numbers of a panel in the same order, so its place in
        that order tells which mark a number belongs to, also where two read the same.
        """
        found: Counter = Counter()
        for panel, ax in enumerate(native_axes(self.figure)):
            numbers = 0
            for text in ax.texts:
                kind = getattr(text, "_mudplot_generated", None)
                if kind is None:
                    continue
                name: Any = text.get_text()
                if kind == "value-label":
                    name = numbers = numbers + 1
                found[panel, kind, name] += text.get_visible()
        return found

    def adds_to(self, base: _Trial) -> str | None:
        """What this version makes worse, if anything."""
        if added := self.risks - base.risks:
            return "introduced " + ", ".join(sorted({key[0] for key in added}))
        return "hid a name or number" if base.written - self.written else None


def render_balanced(spec, fmt):
    """Keep the actual original for rollback. Never mix artists from two passes."""
    from ._render import _LINT_TRACE, render

    owned = []
    outer = _LINT_TRACE.get()

    def draw(source):
        trace = RenderTrace()
        token = _LINT_TRACE.set(trace)
        try:
            with warnings.catch_warnings(record=True) as warned:
                warnings.simplefilter("always")
                # Trials are plain: a stored policy would start this over.
                figure = render(source, fmt=fmt, layout_policy="off")
                owned.append(figure)
                report = assess(figure, source, trace=trace)
            return _Trial(source, figure, trace, report, warned)
        finally:
            _LINT_TRACE.reset(token)

    def finish(trial, notes):
        if outer is not None:
            vars(outer).update(vars(trial.trace))
        trial.figure.mudplot_quality = {
            **trial.report.to_dict(),
            "policy": "balanced",
            "repairs": notes,
        }
        # A warning about a discarded trial would describe a figure nobody gets.
        for item in trial.warned:
            warnings.warn_explicit(
                item.message, item.category, item.filename, item.lineno
            )
        owned.remove(trial.figure)  # Until here an error closes this one too.
        return trial.figure

    try:
        original = draw(spec)
        if not _eligible(spec):
            return finish(original, ["Kept the original: specialized layout or marks."])
        base, moved = original, []
        covering = _covering(original)
        if covering:
            cleared = draw(_legends_above(spec, covering))
            freed = covering - _covering(cleared)
            if freed and cleared.adds_to(original) is None:
                base = cleared
                moved = [
                    f"Panel {i}: moved the legend above the axes, off the data."
                    for i in sorted(freed)
                ]
        spaces = base.spaces()
        reason, previous = "every size is already set", None
        for type_sizes in _TYPE_SIZES:
            theme = _frame(base.spec.theme, base.spec, spaces, type_sizes)
            proposed, notes = _fitted(base.spec, theme, spaces)
            if proposed in (base.spec, previous):
                continue
            previous = proposed
            trial = draw(proposed)
            drawn = trial.spaces()
            if _crowded(base.spec, proposed, drawn) is not None:
                # Larger words took some room; fit the marks to what is left.
                proposed, notes = _fitted(base.spec, theme, drawn)
                trial = draw(proposed)
                crowded = _crowded(base.spec, proposed, trial.spaces())
                if crowded is not None:
                    reason = f"panel {crowded} lost clearance"
                    continue
            if (problem := trial.adds_to(base)) is not None:
                reason = f"sizing {problem}"
                continue
            return finish(trial, moved + notes)
        return finish(base, [*moved, f"Kept the original sizes: {reason}."])
    finally:
        for figure in owned:
            plt.close(figure)


def _covering(trial) -> set[int]:
    """Panels whose own legend lies on data, where the layout chose its place."""
    if trial.spec.shared_legend is not None:
        return set()
    covering = {i.panel for i in trial.report if i.code == "legend-data"}
    return {
        index
        for index, panel in enumerate(trial.spec.panels)
        if index in covering
        and panel.legend.bbox_to_anchor is None
        and panel.legend.location != "direct"
    }


def _legends_above(spec, panels):
    return replace(
        spec,
        panels=[
            replace(panel, legend=replace(panel.legend, location="outside top"))
            if i in panels
            else panel
            for i, panel in enumerate(spec.panels)
        ],
    )
