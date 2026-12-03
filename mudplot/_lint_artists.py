"""Inspect raw data artists on the same final canvas as visual layout lint."""

from collections import Counter, defaultdict
from dataclasses import dataclass, field

import matplotlib as mpl
import numpy as np
from matplotlib.collections import PathCollection
from matplotlib.colors import to_rgba
from matplotlib.container import BarContainer
from matplotlib.lines import Line2D
from matplotlib.markers import MarkerStyle
from matplotlib.patches import Patch
from matplotlib.path import Path

from ._layout_render import panel_axes, panel_legend
from ._lint_marks import ABSENT, RAW, Mark, bar_cue, composite


@dataclass
class RenderTrace:
    current: tuple[int, int] = (-1, -1)
    bodies: dict = field(default_factory=lambda: defaultdict(list))
    sources: dict = field(default_factory=dict)
    legends: list = field(default_factory=list)
    samples: dict = field(default_factory=dict)
    handle_slots: dict = field(default_factory=dict)
    replaced: set = field(default_factory=set)

    def mark(self, group, artist, grouped):
        self.bodies[self.current].append((group, artist))
        self.sources[artist] = (*self.current, str(group) if grouped else None)

    def source(self, artist):
        self.sources.setdefault(artist, (*self.current, None))

    def displayed_slots(self, figure):
        # A smart layout can remove or replace the original legend. Never borrow
        # a slot from a removed guide, or resolve its replacement by its text.
        live = {
            leg for ax in panel_axes(figure) if (leg := panel_legend(ax)) is not None
        }
        counts = Counter(self.sources.values())
        reference_slots = {}
        for legend, handles in self.legends:
            if legend not in live or not legend.get_visible():
                self.replaced.update(h for h in handles if h in self.sources)
                continue
            for i, (text, handle) in enumerate(zip(legend.texts, handles, strict=True)):
                if text.get_visible() and handle in self.sources:
                    self.handle_slots[handle] = i
                    key = self.sources[handle]
                    if counts[key] == 1:
                        reference_slots[key] = i
                    self.samples[handle] = legend.legend_handles[i]
        return reference_slots


def _path_key(path):
    return path.vertices.tobytes(), None if path.codes is None else path.codes.tobytes()


def _inside(points, bbox):
    return (
        np.isfinite(points).all(axis=1)
        & (points[:, 0] >= bbox.x0)
        & (points[:, 0] <= bbox.x1)
        & (points[:, 1] >= bbox.y0)
        & (points[:, 1] <= bbox.y1)
    )


def _one_color(colors):
    colors = {tuple(c) for c in colors if c[3] > 0}
    return colors.pop() if len(colors) == 1 else None


def _line(line):
    ax = line.axes
    xy = line.get_transform().transform(line.get_path().vertices)
    inside = _inside(xy, ax.bbox)
    lengths = np.linalg.norm(np.diff(xy, axis=0), axis=1)
    # A finely sampled long curve can have only tiny individual segments.
    # Compare dashes against the longest contiguous run inside the viewport.
    arc = np.r_[0.0, np.cumsum(np.where(inside[:-1] & inside[1:], lengths, 0.0))]
    breaks = np.r_[0, np.flatnonzero(~inside), len(arc) - 1]
    length = np.max(np.diff(arc[breaks]), initial=0)
    scale = ax.figure.dpi / 72
    alpha = line.get_alpha()
    colors = []
    dash = marker = None
    if (
        length > 0
        and line.get_linewidth() > 0
        and line.get_linestyle() not in ABSENT
        and (ink := to_rgba(line.get_color(), alpha))[3] > 0
    ):
        colors.append(ink)
        # Public get_linestyle() only reports a name; the scaled dash pattern
        # accounts for rc overrides and the physical length of an actual stroke.
        offset, pattern = line._dash_pattern
        dash = (offset, tuple(pattern)) if pattern is not None else "solid"
        short = pattern is not None and length < sum(pattern) * scale
    else:
        short = False
    if (
        inside.any()
        and line.get_markersize() > 0
        and line.get_marker() not in ABSENT
        and line.get_markevery() is None
    ):
        glyph = MarkerStyle(line.get_marker(), fillstyle=line.get_fillstyle())
        inks = []
        if glyph.is_filled() and line.get_fillstyle() != "none":
            inks.append(to_rgba(line.get_markerfacecolor(), alpha))
            if line.get_fillstyle() not in ("full", "none"):
                return None, None
        if line.get_markeredgewidth() > 0:
            inks.append(to_rgba(line.get_markeredgecolor(), alpha))
        if any(ink[3] > 0 for ink in inks):
            colors.extend(inks)
            marker = _path_key(glyph.get_path().transformed(glyph.get_transform()))
    cue = None if short else ("glyph", marker, dash)
    return _one_color(colors), cue


def _points(artist):
    if artist.get_array() is not None or len(artist.get_paths()) != 1:
        return None, None
    xy = artist.get_offset_transform().transform(
        np.ma.filled(artist.get_offsets(), np.nan)
    )
    sizes = artist.get_sizes()
    if (
        not len(sizes)
        or not np.all(sizes > 0)
        or not _inside(xy, artist.axes.bbox).any()
    ):
        return None, None
    path = artist.get_paths()[0]
    closed = (
        path.codes is not None and Path.CLOSEPOLY in path.codes
    ) or np.array_equal(path.vertices[0], path.vertices[-1])
    colors = list(artist.get_facecolors()) if closed else []
    if np.any(artist.get_linewidths() > 0):
        colors.extend(artist.get_edgecolors())
    return _one_color(colors), ("glyph", _path_key(path), None)


def _bars(container, bg):
    if container.errorbar is not None:
        return None, None
    fills, patterns = set(), set()
    for rect in container.patches:
        if not rect.get_visible() or not (rect.get_width() and rect.get_height()):
            continue
        box = rect.get_window_extent()
        if not np.isfinite(box.extents).all() or not rect.axes.bbox.overlaps(box):
            continue
        fill = rect.get_facecolor()
        edge = rect.get_edgecolor()
        if rect.get_path_effects() or (
            edge[3] > 0 and edge != fill and rect.get_linewidth() > 0
        ):
            return None, None
        if fill[3] == 0:
            return None, None
        fills.add(tuple(fill))
        hatch = rect.get_hatch() or ""
        if hatch:
            # get_hatchcolor() is public on recent Matplotlib. Older versions
            # store the resolved RGBA used by draw() on the patch instead.
            ink = (
                rect.get_hatchcolor()
                if hasattr(rect, "get_hatchcolor")
                else getattr(rect, "_hatch_color", None)
            )
            if ink is None:
                return None, None
            width = (
                rect.get_hatch_linewidth()
                if hasattr(rect, "get_hatch_linewidth")
                else mpl.rcParams["hatch.linewidth"]
            )
            body = composite(fill, bg)
            if width <= 0 or not ink[3] or composite(ink, body) == body:
                hatch = ""
        patterns.add(hatch)
    if len(fills) != 1:
        return None, None
    cues = {bar_cue(pattern) for pattern in patterns}
    return fills.pop(), cues.pop() if len(cues) == 1 else None


def _guide_cue(body, sample, cue):
    """Keep only cues the reader can see on both the series and its legend."""
    if sample is None or not sample.get_visible() or sample.get_alpha() == 0:
        return None
    if isinstance(body, Line2D) and isinstance(sample, Line2D):
        _, marker, dash = cue
        if marker is not None and (
            body.get_marker() != sample.get_marker() or sample.get_markersize() <= 0
        ):
            return None
        if dash is not None:
            if (
                sample.get_linewidth() <= 0
                or sample.get_linestyle() in ABSENT
                or not np.any(np.diff(sample.get_path().vertices, axis=0))
            ):
                # A zero-length key may still display a real marker, but no dash.
                return ("glyph", marker, None) if marker is not None else None
            if body.get_linestyle() != sample.get_linestyle():
                return None
        return cue
    if (
        isinstance(body, PathCollection)
        and isinstance(sample, PathCollection)
        and len(sample.get_paths()) == len(body.get_paths()) == 1
        and _path_key(body.get_paths()[0]) == _path_key(sample.get_paths()[0])
        and np.all(sample.get_sizes() > 0)
    ):
        return cue
    if (
        isinstance(body, BarContainer)
        and isinstance(sample, Patch)
        and body.patches
        and bar_cue(body.patches[0].get_hatch()) == bar_cue(sample.get_hatch())
    ):
        return cue
    return None


def rendered_marks(spec, figure, trace, slots):
    # On transparent exports an unknown substrate cannot support a contrast pass.
    face = mpl.rcParams["savefig.facecolor"]
    paper = composite(figure.get_facecolor() if face == "auto" else to_rgba(face), None)
    for pi, (panel, ax) in enumerate(zip(spec.panels, panel_axes(figure), strict=True)):
        marks = []
        background = (
            None
            if mpl.rcParams["savefig.transparent"]
            else composite(ax.get_facecolor(), paper)
        )
        complex_background = bool(ax.images) or any(
            l.type not in RAW | {"text", "annotate"} for l in panel.layers
        )
        for li, layer in enumerate(panel.layers):
            if layer.type in ("text", "annotate"):
                continue
            bodies = trace.bodies.get((pi, li)) or [(None, None)]
            for group, artist in bodies:
                mark = Mark(
                    pi,
                    li,
                    trace.sources[artist][2] if artist is not None else None,
                    trace.handle_slots.get(artist)
                    if artist is not None
                    else slots.get((pi, li, None)),
                    group_repr=repr(group),
                    background=None if complex_background else background,
                )
                marks.append(mark)
                if (
                    artist is None
                    or layer.type not in RAW
                    or layer.semantics is not None
                    or layer.path_effects
                    or layer.c is not None
                ):
                    mark.reason = f"unsupported or unmapped {layer.type} data mark"
                    continue
                if isinstance(artist, BarContainer):
                    rgba, cue = _bars(artist, mark.background)
                elif (
                    not artist.get_visible()
                    or not artist.axes.get_visible()
                    or artist.get_path_effects()
                ):
                    continue
                elif isinstance(artist, Line2D):
                    rgba, cue = _line(artist)
                elif isinstance(artist, PathCollection):
                    rgba, cue = _points(artist)
                else:
                    continue
                mark.rgb = composite(rgba, mark.background)
                if mark.rgb is not None and mark.rgb != mark.background:
                    mark.cue = cue
                if cue is None or mark.rgb is None:
                    mark.reason = "invisible, multicolour, short or unresolved mark"
                if artist in trace.replaced:
                    mark.cue = None
                    mark.reason = "adaptive guide or direct-label mapping not measured"
                elif artist in trace.samples and mark.cue is not None:
                    mark.cue = _guide_cue(artist, trace.samples[artist], mark.cue)
                    if mark.cue is None:
                        mark.reason = "displayed legend does not show the data glyph"
        yield marks
