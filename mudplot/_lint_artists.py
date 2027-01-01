"""Inspect raw data artists on the same final canvas as visual layout lint."""

from collections import Counter, defaultdict
from copy import copy
from dataclasses import dataclass, field
from itertools import combinations
from math import ceil, floor

import matplotlib as mpl
import numpy as np
from matplotlib.backends.backend_agg import RendererAgg
from matplotlib.collections import PathCollection
from matplotlib.colors import to_rgba
from matplotlib.container import BarContainer, ErrorbarContainer
from matplotlib.lines import Line2D
from matplotlib.markers import MarkerStyle
from matplotlib.patches import Patch
from matplotlib.path import Path
from matplotlib.transforms import Affine2D

from ._layout_render import panel_axes, panel_legend
from ._lint import LintIssue
from ._lint_marks import (
    ABSENT,
    GUIDES,
    RAW,
    Mark,
    assess_marks,
    bar_cue,
    composite,
    source_key,
)
from ._mpl_context import matplotlib_context
from ._native_bars import _bar_has_ink
from ._series_style import companions
from .theme import STROKE_PROFILES

_RENDERED = RAW | {"barh"}
# These keep the panel colour behind the curves that cross them.
_THIN = _RENDERED | {"text", "annotate", "hline", "vline", "hlines", "vlines"}


@dataclass
class RenderTrace:
    current: tuple[int, int] = (-1, -1)
    bodies: dict = field(default_factory=lambda: defaultdict(list))
    sources: dict = field(default_factory=dict)
    legends: list = field(default_factory=list)
    # (text, handle) pairs of names written beside their own marks.
    direct: list = field(default_factory=list)
    samples: dict = field(default_factory=dict)
    handle_slots: dict = field(default_factory=dict)
    replaced: set = field(default_factory=set)

    def mark(self, group, artist, grouped):
        self.bodies[self.current].append((group, artist))
        self.sources[artist] = (*self.current, str(group) if grouped else None)

    def source(self, artist):
        self.sources.setdefault(artist, (*self.current, None))

    def check_marks(self, spec, figure, issues):
        """Resolve legend slots and check only the marks on this render."""
        slots = self.displayed_slots(figure)
        assess_marks(rendered_marks(spec, figure, self, slots), issues, "Rendered")
        issues.extend(marker_overlaps(spec, figure, self))
        return slots

    def displayed_slots(self, figure):
        # A smart layout can remove or replace the original legend. Never borrow
        # a slot from a removed guide, or resolve its replacement by its text.
        live = {
            leg for ax in panel_axes(figure) if (leg := panel_legend(ax)) is not None
        } | set(figure.legends)
        counts = Counter(self.sources.values())
        reference_slots = {}
        direct = {handle for _, handle in self.direct}

        def entries(legend, handles):
            """All handles of each entry; a common legend draws one of them."""
            common = getattr(legend, "_mudplot_entry_handles", ())
            common = {id(same[0]): same for same in common}
            return [common.get(id(handle), [handle]) for handle in handles]

        kept = {
            handle
            for legend, handles in self.legends
            if legend in live and legend.get_visible()
            for same in entries(legend, handles)
            for handle in same
        }
        for legend, handles in self.legends:
            if legend not in live or not legend.get_visible():
                self.replaced.update(
                    h for h in handles if h in self.sources and h not in direct | kept
                )
                continue
            for i, (text, same) in enumerate(
                zip(legend.texts, entries(legend, handles), strict=True)
            ):
                for handle in same if text.get_visible() else ():
                    if handle not in self.sources:
                        continue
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


def _hollow(faces, edges, paper):
    """An open symbol: a visible edge around nothing or around the panel colour."""
    return bool(len(edges)) and all(
        face[3] == 0 or tuple(face[:3]) == tuple(paper[:3]) for face in faces
    )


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
    color = dash = marker = None
    if (
        length > 0
        and line.get_linewidth() > 0
        and line.get_linestyle() not in ABSENT
        and (ink := to_rgba(line.get_color(), alpha))[3] > 0
    ):
        color = ink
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
        faces, edges = [], []
        if glyph.is_filled() and line.get_fillstyle() != "none":
            faces.append(to_rgba(line.get_markerfacecolor(), alpha))
            if line.get_fillstyle() not in ("full", "none"):
                return None, None
        if line.get_markeredgewidth() > 0:
            edges.append(to_rgba(line.get_markeredgecolor(), alpha))
        edges = [edge for edge in edges if edge[3] > 0]
        if edges or any(face[3] > 0 for face in faces):
            hollow = glyph.is_filled() and _hollow(faces, edges, ax.get_facecolor())
            # The stroke, else the symbol's larger part, gives a series its colour.
            color = color or _one_color(edges if hollow or not faces else faces)
            marker = (
                _path_key(glyph.get_path().transformed(glyph.get_transform())),
                hollow,
            )
    cue = None if short else ("glyph", marker, dash)
    return color, cue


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
    faces = list(artist.get_facecolors()) if closed else []
    edges = [edge for edge in artist.get_edgecolors() if edge[3] > 0]
    if not np.any(artist.get_linewidths() > 0):
        edges = []
    hollow = closed and _hollow(faces, edges, artist.axes.get_facecolor())
    color = _one_color(edges if hollow or not faces else faces)
    return color, ("glyph", (_path_key(path), hollow), None)


def _outline(container, bg):
    """The frame that all bars of a series share, as drawn on the panel."""
    frames = {
        tuple(bar.get_edgecolor()) if bar.get_linewidth() >= 0.5 else None
        for bar in container.patches
    }
    return composite(frames.pop(), bg) if len(frames) == 1 else None


def _bars(container, bg, theme):
    fills, patterns = set(), set()
    for rect in container.patches:
        if not rect.get_visible() or not _bar_has_ink(rect):
            continue
        if not (rect.get_width() and rect.get_height()):
            continue
        box = rect.get_window_extent()
        if not np.isfinite(box.extents).all() or not rect.axes.bbox.overlaps(box):
            continue
        fill = rect.get_facecolor()
        edge = rect.get_edgecolor()
        if rect.get_path_effects() or fill[3] == 0:
            return None, None
        outline = edge[3] > 0 and edge != fill and rect.get_linewidth() > 0
        if (
            outline
            and min(box.width, box.height)
            <= rect.get_linewidth() * rect.figure.dpi / 72
        ):
            continue  # The frame covers the fill.
        # A fill in the panel colour leaves the frame as the ink of the series.
        open_bar = outline and composite(fill, bg) == bg
        fills.add(tuple(edge if open_bar else fill))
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
                else STROKE_PROFILES[theme.stroke].hatch
                if theme.stroke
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


@dataclass
class _LineCue:
    mark: Mark
    body: Line2D
    sample: Line2D | None
    profile: np.ndarray | None


def _probe_line(line, transform):
    probe = copy(line)
    probe.stale_callback = None
    probe.set_transform(transform)
    return probe


def _sample_ink(sample, dpi, canvas_size, *, stroke: Line2D | None, marker):
    """Measure a native horizontal key in a small crop at the final canvas DPI."""
    xy = sample.get_transform().transform(sample.get_path().vertices)
    if (
        not len(xy)
        or not np.isfinite(xy).all()
        or np.any(xy[:, 1] != xy[0, 1])
        or np.any(np.diff(xy[:, 0]) < 0)
    ):
        return None, False
    x0, y = xy[0]
    x1 = xy[-1, 0]
    left, right, row = floor(x0), floor(x1), floor(y)
    stroke_width = stroke.get_linewidth() if stroke is not None and x1 > x0 else 0
    draw_stroke = stroke_width > 0 and right > ceil(x0)
    if not draw_stroke and not marker:
        return None, False
    marker_width = (
        sample.get_markersize() + sample.get_markeredgewidth() if marker else 0
    )
    pad = ceil(max(stroke_width, marker_width) * dpi / 144) + 2
    width, height = canvas_size
    if left < pad or right + pad > width or row < pad or row + pad >= height:
        return None, False
    renderer = RendererAgg(right - left + 2 * pad, 2 * pad + 1, dpi)
    # Integer translation keeps the final canvas's subpixel position and snapping.
    transform = sample.get_transform() + Affine2D().translate(pad - left, pad - row)
    interior = slice(pad + ceil(x0) - left, pad + right - left)
    probe = profile = coverage = None
    if draw_stroke and stroke is not None:
        probe = _probe_line(stroke, transform)
        if stroke is not sample:
            # Give the unguided stroke the actual key's geometry, not its style.
            probe.set_data(sample.get_xdata(orig=False), sample.get_ydata(orig=False))
            probe.set_drawstyle(sample.get_drawstyle())
            probe.set_clip_on(False)
        probe.set_marker("none")
        probe.draw(renderer)
        alpha = np.asarray(renderer.buffer_rgba())[..., 3]
        if marker and stroke is sample:
            coverage = alpha.copy()
        columns = alpha[:, interior].max(axis=0)
        peak = int(columns.max())
        if peak >= 32:
            profile = np.zeros(len(columns), dtype=np.int8)
            profile[columns <= peak // 8] = -1
            profile[columns >= 3 * peak / 4] = 1
        if marker:
            renderer.clear()
    if marker:
        if probe is None or stroke is not sample:
            probe = _probe_line(sample, transform)
        else:
            probe.set_marker(sample._marker)
        probe.set_linestyle("none")
        probe.draw(renderer)
        alpha = np.asarray(renderer.buffer_rgba())[..., 3]
        if profile is not None:
            # Do not use positions at which a marker could hide the stroke.
            profile[alpha[:, interior].max(axis=0) >= 16] = 0
        if coverage is not None:
            # A same-ink marker entirely on top of an opaque stroke adds no ink.
            marker = np.any(alpha * (255 - coverage.astype(np.uint16)) >= 32 * 255)
        else:
            marker = np.any(alpha >= 32)
    if profile is not None:
        ink = np.flatnonzero(profile == 1)
        if not len(ink):
            profile = None
        else:
            # Blank space outside the exposed stroke is not an internal gap.
            profile[: ink[0]] = 0
            profile[ink[-1] + 1 :] = 0
    return profile, marker


def _has_gap(mask, width):
    edges = np.flatnonzero(np.diff(mask, prepend=False, append=False))
    return np.any(edges[1::2] - edges[::2] >= width)


def _check_guide_strokes(lines, dpi, canvas_size):
    # A distinction needs a resolvable run of ink against a real gap, not a
    # different end point or a one-pixel antialiasing/snap difference.
    width = max(2, ceil(dpi / 96))
    for marker, peers in lines.items():
        if not any(line.sample is not None for line in peers):
            continue
        for shown, peer in combinations(peers, 2):
            if shown.mark.cue == peer.mark.cue:
                continue  # The ordinary duplicate diagnostic will name the peer.
            if shown.sample is None:
                shown, peer = peer, shown
                if shown.sample is None:
                    continue
            if shown.profile is not None:
                other_profile = peer.profile
                if peer.sample is None:
                    other_profile, _ = _sample_ink(
                        shown.sample,
                        dpi,
                        canvas_size,
                        stroke=peer.body,
                        marker=marker is not None,
                    )
                if other_profile is not None:
                    size = min(len(shown.profile), len(other_profile))
                    delta = shown.profile[:size] - other_profile[:size]
                    if _has_gap(delta == 2, width) or _has_gap(delta == -2, width):
                        continue
            shown.mark.cue = None
            shown.mark.key_fault = (
                f"displayed legend stroke not distinguished from {peer.mark.where()}"
            )
            return


def _guide_cue(body, sample, cue, dpi, canvas_size):
    """Keep only cues the reader can see on both the series and its legend."""
    if sample is None or not sample.get_visible() or sample.get_alpha() == 0:
        return None, None
    if isinstance(body, Line2D) and isinstance(sample, Line2D):
        _, marker, dash = cue
        if marker is not None and (
            body.get_marker() != sample.get_marker() or sample.get_markersize() <= 0
        ):
            return None, None
        profile, visible_marker = _sample_ink(
            sample,
            dpi,
            canvas_size,
            stroke=sample if dash is not None else None,
            marker=marker is not None,
        )
        if marker is not None and not visible_marker:
            return None, None
        # A zero-length or fully covered key may still display a visible marker.
        if profile is None:
            cue = ("glyph", marker, None) if marker is not None else None
        elif body.get_linestyle() != sample.get_linestyle():
            return None, None
        return cue, profile
    if (
        isinstance(body, PathCollection)
        and isinstance(sample, PathCollection)
        and len(sample.get_paths()) == len(body.get_paths()) == 1
        and _path_key(body.get_paths()[0]) == _path_key(sample.get_paths()[0])
        and np.all(sample.get_sizes() > 0)
    ):
        return cue, None
    if (
        isinstance(body, BarContainer)
        and isinstance(sample, Patch)
        and bar_cue(sample.get_hatch()) == cue
    ):
        return cue, None
    # Matplotlib's interval key repeats the marker itself, but exposes only a stem.
    if isinstance(body, ErrorbarContainer):
        return cue, None
    return None, None


def rendered_marks(spec, figure, trace, slots):
    # On transparent exports an unknown substrate cannot support a contrast pass.
    face = mpl.rcParams["savefig.facecolor"]
    paper = composite(figure.get_facecolor() if face == "auto" else to_rgba(face), None)
    canvas_size = figure.canvas.get_width_height(physical=True)
    for pi, (panel, ax) in enumerate(zip(spec.panels, panel_axes(figure), strict=True)):
        marks = []
        lines = defaultdict(list)
        background = (
            None
            if mpl.rcParams["savefig.transparent"]
            else composite(ax.get_facecolor(), paper)
        )
        complex_background = bool(ax.images) or any(
            l.type not in _THIN for l in panel.layers
        )
        pairs = companions(panel, spec.data.columns)
        direct = {handle for _, handle in trace.direct}
        for li, layer in enumerate(panel.layers):
            # A range shares the look of its curve, so it is not a second series.
            if layer.type in GUIDES or li in pairs:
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
                    named=layer.group is not None or bool(layer.label),
                    beside=artist in direct,
                    source=source_key(layer, group),
                    kind=layer.type,
                    checkable=layer.type in _RENDERED
                    and layer.semantics is None
                    and layer.c is None,
                )
                marks.append(mark)
                if (
                    artist is None
                    or layer.type not in _RENDERED
                    or layer.semantics is not None
                    or layer.path_effects
                    or layer.c is not None
                ):
                    mark.reason = f"unsupported or unmapped {layer.type} data mark"
                    continue
                if isinstance(artist, ErrorbarContainer):
                    line = artist.lines[0]
                    if line is None or not line.get_visible():
                        mark.reason = "intervals without a marker"
                        continue
                    rgba, cue = _line(line)
                elif isinstance(artist, BarContainer):
                    rgba, cue = _bars(artist, mark.background, spec.theme)
                    mark.outline = _outline(artist, mark.background)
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
                    mark.reason = "its legend was replaced"
                elif mark.cue is not None:
                    data_cue = mark.cue
                    shown = artist in trace.samples
                    sample = trace.samples.get(artist)
                    profile = None
                    if shown:
                        mark.cue, profile = _guide_cue(
                            artist,
                            sample,
                            data_cue,
                            figure.dpi,
                            canvas_size,
                        )
                        if mark.cue is None:
                            mark.key_fault = (
                                "displayed legend does not show the data glyph"
                            )
                    if (
                        mark.cue is not None
                        and isinstance(artist, Line2D)
                        and data_cue[2] is not None
                    ):
                        key = sample if isinstance(sample, Line2D) else None
                        lines[data_cue[1]].append(_LineCue(mark, artist, key, profile))
        _check_guide_strokes(lines, figure.dpi, canvas_size)
        yield marks


def _marker_series(panel, pi, trace):
    """Group overlays of the same source, including unlabelled lines + points."""
    series = defaultdict(list)
    for li, layer in enumerate(panel.layers):
        if layer.type not in ("line", "scatter") or layer.semantics is not None:
            continue
        if layer.path_effects or layer.c is not None:
            continue
        for group, artist in trace.bodies.get((pi, li), ()):
            if isinstance(artist, Line2D):
                if artist.get_marker() in ABSENT or artist.get_markersize() <= 0:
                    continue
            elif not isinstance(artist, PathCollection):
                continue
            assert artist.axes is not None
            if not artist.get_visible() or not artist.axes.get_visible():
                continue
            key = (
                layer.axis,
                layer.x,
                layer.y,
                layer.label,
                layer.citation,
                layer.href,
                layer.group,
                type(group),
                group,
            )
            series[key].append(artist)
    return series.values()


def _marker_count(artist):
    points = artist.get_xydata() if isinstance(artist, Line2D) else artist.get_offsets()
    return len(np.asarray(points))


def _covered_markers(artists, ink, hit):
    """Markers that share at least half their ink with other series.

    Returns how many, out of how many, and one shared pixel; ``None`` if they are
    few enough to be the normal contact of two clouds.
    """
    height, width = ink.shape
    # Summed-area tables count the ink around any number of markers at once.
    sums = [
        np.pad(
            np.cumsum(np.cumsum(mask, axis=0, dtype=np.int64), axis=1), ((1, 0), (1, 0))
        )
        for mask in (ink, hit)
    ]
    covered = total = 0
    witness = None
    for artist in artists:
        ax = artist.axes
        scale = ax.figure.dpi / 144
        if isinstance(artist, Line2D):
            centers = artist.get_transform().transform(np.asarray(artist.get_xydata()))
            radii = np.float64(artist.get_markersize() * scale)
        else:
            centers = artist.get_offset_transform().transform(
                np.ma.filled(artist.get_offsets(), np.nan)
            )
            radii = np.sqrt(np.resize(artist.get_sizes(), len(centers))) * scale
        inside = _inside(centers, ax.bbox)
        centers = centers[inside]
        radii = np.broadcast_to(radii, inside.shape)[inside]
        columns = [
            np.clip(np.rint(centers[:, 0] + side * radii).astype(int), 0, width)
            for side in (-1, 1)
        ]
        rows = [
            np.clip(
                np.rint(height - centers[:, 1] + side * radii).astype(int), 0, height
            )
            for side in (-1, 1)
        ]
        own, shared = (
            table[rows[1], columns[1]]
            - table[rows[0], columns[1]]
            - table[rows[1], columns[0]]
            + table[rows[0], columns[0]]
            for table in sums
        )
        # A neighbour of the same series does not make a marker larger.
        own = np.minimum(own, np.maximum(4 * radii**2, 1))
        mostly = shared >= 0.5 * np.maximum(own, 1)
        total += len(centers)
        covered += int(mostly.sum())
        if witness is None and mostly.any():
            i = int(mostly.argmax())
            window = hit[rows[0][i] : rows[1][i], columns[0][i] : columns[1][i]]
            row, column = np.unravel_index(int(window.argmax()), window.shape)
            witness = rows[0][i] + row, columns[0][i] + column
    if witness is None or covered < 0.25 * total:
        return None
    return covered, total, witness


def _source_mark(trace, artist):
    return Mark(*trace.sources[artist], slot=trace.handle_slots.get(artist))


def _bar_boxes(container):
    """Drawn rectangles in pixels as (position, length) spans, and their state.

    Returns ``spans[n, 2, 2]``: axis 1 is position then length, axis 2 low then high.
    """
    patches = container.patches
    ax = patches[0].axes
    horizontal = container.orientation == "horizontal"
    data = np.array(
        [(p.get_x(), p.get_y(), p.get_width(), p.get_height()) for p in patches]
    )
    with np.errstate(all="ignore"):
        ends = [
            ax.transData.transform(points)
            for points in (data[:, :2], data[:, :2] + data[:, 2:])
        ]
    spans = np.sort(np.stack(ends, axis=2), axis=2)
    lows, highs = ax.bbox.p0[:, None], ax.bbox.p1[:, None]
    # A log axis has no pixel for a base at zero; the bar starts at the frame.
    spans = np.clip(np.nan_to_num(spans, nan=-1e9, neginf=-1e9), lows, highs)
    if horizontal:
        spans = spans[:, ::-1]
    seen = np.array([p.get_visible() and _bar_has_ink(p) for p in patches])
    seen &= (spans[:, :, 1] - spans[:, :, 0] > ax.figure.dpi / 72).all(axis=1)
    solid = np.array([p.get_facecolor()[3] == 1 for p in patches])
    return spans, seen, seen & solid


def _bar_name(container, trace):
    name = str(container.get_label())
    if name and not name.startswith("_"):
        return repr(name)
    source = None if trace is None else trace.sources.get(container)
    return "the earlier layer" if source is None else f"layer {source[1]}"


def _covered(front, back, slack):
    """Which back bars lie completely behind the nearest front bar, and by how much."""
    spans, _, solid = front
    spans = spans[solid]
    order = np.argsort(spans[:, 0].sum(axis=1), kind="stable")
    spans = spans[order]
    centers = spans[:, 0].sum(axis=1)
    wanted = back[0][:, 0].sum(axis=1)
    right = np.clip(np.searchsorted(centers, wanted), 0, len(centers) - 1)
    left = np.maximum(right - 1, 0)
    nearer = np.abs(centers[left] - wanted) < np.abs(centers[right] - wanted)
    match = spans[np.where(nearer, left, right)]
    inside = (match[:, :, 0] <= back[0][:, :, 0] + slack) & (
        match[:, :, 1] >= back[0][:, :, 1] - slack
    )
    covered = back[1] & inside.all(axis=1)
    longer = np.ptp(match[:, 1], axis=1) > np.ptp(back[0][:, 1], axis=1) + slack
    return covered, covered & longer


def _joined(spans, slack):
    """The same spans, one for each run without a gap."""
    runs = []
    for low, high in sorted(spans):
        if runs and low <= runs[-1][1] + slack:
            runs[-1] = runs[-1][0], max(runs[-1][1], high)
        else:
            runs.append((low, high))
    return runs


def _repeated(boxes, slack):
    """Bars of one series that a later bar of the same series hides."""
    spans, seen, solid = boxes
    slots = {}
    for i in np.flatnonzero(seen):
        slots.setdefault(round(spans[i, 0].sum() / (2 * max(slack, 1))), []).append(i)
    hidden = 0
    for members in slots.values():
        taken = []  # separate spans that later bars cover
        for i in reversed(members):
            low, high = spans[i, 1]
            hidden += any(a <= low + slack and b >= high - slack for a, b in taken)
            if solid[i]:
                taken = _joined([*taken, (low, high)], slack)
    return hidden


def bar_findings(axes, panel, index, trace=None):
    """Bars that other bars hide, and value axes that cut off the base of bars."""
    drawn = []
    for order, ax in enumerate(axes):
        for container in ax.containers:
            # Filled histogram outlines own a legend container with no real bar.
            if (
                isinstance(container, BarContainer)
                and container.orientation
                and container.patches
                and container.patches[0].axes is ax
            ):
                zorder = container.patches[0].get_zorder()
                drawn.append((order, zorder, container, _bar_boxes(container)))
    drawn.sort(key=lambda item: item[:2])
    counted = any(layer.type == "hist" for layer in panel.layers)

    def issue(code, message, suggestion, container, level):
        source = None if trace is None else trace.sources.get(container)
        layer, group = (None, None) if source is None else source[1:]
        return LintIssue(level, message, code, suggestion, index, layer, group)

    for i, (_, _, back, boxes) in enumerate(drawn):
        slack = back.patches[0].figure.dpi / 288
        total = int(boxes[1].sum())
        if not total:
            continue
        hidden = np.zeros(len(boxes[1]), dtype=bool)
        beaten, front = False, None
        for _, _, other, others in drawn[i + 1 :]:
            if other.orientation != back.orientation or not others[2].any():
                continue
            covered, exceeded = _covered(others, boxes, slack)
            if covered.any():
                front = front or other
            hidden |= covered
            beaten |= bool(exceeded.any())
        # Equal ends also occur where the upper part of a hand-made stack is zero.
        if front is not None and (beaten or hidden.sum() == total):
            remedy = (
                'Use one .hist(..., group=..., multiple="dodge") or element="step".'
                if counted
                else 'Draw one layer with group="..." for bars side by side, or add '
                'geometry={"multiple": "stack"} if the values add up.'
            )
            yield issue(
                "hidden-bars",
                f"{int(hidden.sum())} of {total} bars of {_bar_name(back, trace)} are "
                f"hidden behind {_bar_name(front, trace)}.",
                remedy,
                back,
                "error",
            )
        elif repeated := _repeated(boxes, slack):
            yield issue(
                "hidden-bars",
                f"{repeated} of {total} bars of {_bar_name(back, trace)} are hidden by "
                "later rows at the same position.",
                "Summarise repeated rows with .barplot(), or tell them apart with "
                'group="...".',
                back,
                "error",
            )
    yield from _cut_baselines(drawn, issue)


def _cut_baselines(drawn, issue):
    """Bars whose length on a linear axis is not proportional to their value."""
    reported = set()
    for _, _, container, (_, seen, _) in drawn:
        ax = container.patches[0].axes
        horizontal = container.orientation == "horizontal"
        axis = ax.xaxis if horizontal else ax.yaxis
        low, high = sorted(axis.get_view_interval())
        if axis in reported or axis.get_scale() != "linear" or low <= 0 <= high:
            continue
        ends = np.array(
            [
                p.get_x() + p.get_width() if horizontal else p.get_y() + p.get_height()
                for p, visible in zip(container.patches, seen, strict=True)
                if visible and (p.get_x() if horizontal else p.get_y()) == 0
            ]
        )
        if not len(ends):
            continue
        reported.add(axis)
        edge = low if low > 0 else high
        lengths = np.abs(np.clip(ends, low, high) - edge)
        message = f"The value axis starts at {edge:g}, but bar lengths count from 0"
        if len(ends) > 1 and lengths.min() > 0:
            message += (
                f": the bars differ {lengths.max() / lengths.min():.3g}-fold in length "
                f"and {np.abs(ends).max() / np.abs(ends).min():.3g}-fold in value"
            )
        yield issue(
            "bar-baseline",
            message + ".",
            "Include 0 in the value axis, or show the values as points with .scatter() "
            "or .interval().",
            container,
            "warning",
        )


def _hidden_endpoint(container, dpi):
    """Axis and number of intervals whose tip and cap vanish behind the marker."""
    line, caps, stems = container.lines
    if (
        line is None
        or not line.get_visible()
        or not line.axes.get_visible()
        or line.get_marker() not in ("o", "s", "D")
        or line.get_fillstyle() != "full"
        or to_rgba(line.get_markerfacecolor(), line.get_alpha())[3] < 1
        or any(cap.get_zorder() >= line.get_zorder() for cap in caps)
    ):
        return None
    # The edge has the colour of the face unless the author chose another one.
    edge = line.get_markeredgewidth()
    solid = line.get_markeredgecolor() == line.get_markerfacecolor()
    radius = (line.get_markersize() + (edge if solid else -edge)) * dpi / 144
    cap_radius = max((cap.get_markersize() for cap in caps), default=0) * dpi / 144
    # A cap needs about one point on either side of the marker to be seen.
    spare = dpi / 72
    centers = line.get_transform().transform(line.get_xydata())
    visible = _inside(centers, line.axes.bbox)
    selected = line.get_markevery()
    if selected is not None:
        # Intervals over bars keep only the markers without a visible bar end.
        if not isinstance(selected, list):
            return None
        marked = np.zeros(len(centers), dtype=bool)
        marked[selected] = True
        visible &= marked
    for index, stem in enumerate(stems):
        paths = stem.get_paths()
        if (
            not paths
            or len(paths) != len(centers)
            or not stem.get_visible()
            or stem.get_zorder() >= line.get_zorder()
        ):
            continue
        # Each raw x/y interval owns one two-vertex path per input row.
        # Missing endpoints stay missing, never substitute an interval of zero.
        segments = np.asarray([p.vertices for p in paths]).reshape(-1, 2)
        xy = stem.get_transform().transform(segments)
        inside = _inside(xy, line.axes.bbox).reshape(-1, 2).all(axis=1)
        ends = xy.reshape(-1, 2, 2)
        nonzero = (ends[:, 0] != ends[:, 1]).any(axis=1)
        distances = np.linalg.norm(ends - centers[:, None], axis=2)
        # Half width of the marker at the height of each tip.
        chords = np.sqrt(np.maximum(radius**2 - distances**2, 0))
        covered = (
            (distances > 0) & (distances < radius) & (cap_radius < chords + spare)
        ).any(axis=1)
        hidden = visible & inside & nonzero & covered
        if hidden.any():
            direction = "x" if index == 0 and container.has_xerr else "y"
            return direction, int(hidden.sum()), int((visible & nonzero).sum())
    return None


@matplotlib_context()
def marker_overlaps(spec, figure, trace):
    """Report covered interval tips and cross-series ink, not curve crossings."""
    width, height = figure.canvas.get_width_height(physical=True)
    pixels = width * height
    # One reusable raster and owner map. Bound memory and total raster work
    # independently; a large multi-panel print must not exhaust the machine.
    remaining = 64_000_000
    renderer = owners = None
    issues = []
    for pi, panel in enumerate(spec.panels):
        for li, layer in enumerate(panel.layers):
            if layer.type != "errorbar" or panel.projection != "2d":
                continue
            for _, artist in trace.bodies.get((pi, li), ()):
                if not isinstance(artist, ErrorbarContainer):
                    continue
                found = _hidden_endpoint(artist, figure.dpi)
                if found is not None:
                    direction, hidden, total = found
                    mark = _source_mark(trace, artist)
                    issues.append(
                        LintIssue(
                            "warning",
                            f"Rendered {mark.where()}: {hidden} of {total} {direction} "
                            "interval(s) end behind their own marker.",
                            "interval-marker",
                            "Reduce the marker, widen the cap or show a detail view.",
                            mark.panel,
                            mark.layer,
                            mark.group,
                            mark.slot,
                            True,
                        )
                    )
        series = _marker_series(panel, pi, trace)
        if len(series) < 2:
            continue
        count = sum(map(len, series))
        if pixels > 8_000_000 or pixels * count > remaining:
            issues.append(
                LintIssue(
                    "warning",
                    f"Panel {pi}: marker overlap unmeasured at this canvas size.",
                    "marker-overlap",
                    "Inspect the markers at publication size.",
                    panel=pi,
                    measured=False,
                )
            )
            continue
        remaining -= pixels * count
        if renderer is None:
            renderer = RendererAgg(width, height, figure.dpi)
            owners = np.zeros((height, width), dtype=np.int32)
        else:
            assert owners is not None
            owners.fill(0)
        # Draw each source's overlays together. A crossing stroke, a masked
        # point or an off-axis marker contributes no ink to this comparison.
        sources = []
        for artists in series:
            renderer.clear()
            for artist in artists:
                probe = copy(artist)
                probe.stale_callback = None
                if isinstance(probe, Line2D):
                    probe.set_linestyle("none")
                probe.draw(renderer)
            # A trend drawn over its cloud of observations hides nothing by mistake.
            markers = sum(map(_marker_count, artists))
            # Ignore faint antialiased fringes on otherwise separate markers.
            ink = np.asarray(renderer.buffer_rgba())[..., 3] >= 128
            if (
                sources
                and np.any(hit := ink & (owners != 0))
                and (found := _covered_markers(artists, ink, hit)) is not None
            ):
                covered, total, (row, column) = found
                peer, others = sources[int(owners[row, column]) - 1]
                if max(markers, others) > 5 * min(markers, others):
                    continue
                mark = _source_mark(trace, artists[0])
                issues.append(
                    LintIssue(
                        "warning",
                        f"Rendered {mark.where()}: {covered} of {total} markers "
                        f"overlap {peer.where()} by half their area or more.",
                        "marker-overlap",
                        "Reduce marker size or enlarge the plot; keep data positions.",
                        mark.panel,
                        mark.layer,
                        mark.group,
                        mark.slot,
                        True,
                    )
                )
                break
            sources.append((_source_mark(trace, artists[0]), markers))
            owners[ink] = len(sources)
    return issues
