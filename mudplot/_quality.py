"""Opt-in, display-coordinate composition checks for the existing renderer."""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from copy import copy
from dataclasses import replace

import numpy as np
from matplotlib import font_manager
from matplotlib.axes import Axes
from matplotlib.collections import LineCollection, PathCollection, PolyCollection
from matplotlib.colors import to_hex, to_rgba
from matplotlib.container import BarContainer, ErrorbarContainer
from matplotlib.image import AxesImage
from matplotlib.legend import Legend
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.path import Path
from matplotlib.text import Text
from matplotlib.ticker import ScalarFormatter
from matplotlib.transforms import Bbox

from . import _fonts
from ._facet import panel_columns
from ._ink import contrast, paper, text_on
from ._layout import LAYOUT_POLICIES
from ._layout_render import draw_quietly, native_axes, panel_axes, panel_legend
from ._lint import LintIssue, LintReport
from ._lint_artists import bar_findings
from ._mpl_context import matplotlib_context
from ._recommend import numeric_warnings
from ._semantics import raw_key
from .color.convert import srgb_to_lab
from .color.distance import delta_e2000
from .spec import ThemeSpec
from .theme import _lightstep_cues, theme_preset


def prepare(spec, policy):
    if policy not in LAYOUT_POLICIES:
        raise ValueError(
            f"layout_policy must be one of {LAYOUT_POLICIES}, got {policy!r}"
        )
    if policy == "balanced":
        return spec
    # Only promote the untouched 0.1 theme; an explicitly stored colour cycle
    # (including the new figure default) must render the same on reopening.
    theme = theme_preset("publication") if spec.theme == ThemeSpec() else spec.theme
    return replace(spec, theme=theme)


def drawn_texts(figure):
    """Off-view ticks can be visible objects without actually being drawn."""
    excluded = set()
    for axes in native_axes(figure):
        for axis in (axes.xaxis, axes.yaxis):
            lower, upper = sorted(axis.get_view_interval())
            for tick in [*axis.get_major_ticks(), *axis.get_minor_ticks()]:
                if not lower <= tick.get_loc() <= upper:
                    excluded.update((tick.label1, tick.label2))
    return [
        text
        for text in figure.findobj(Text)
        if text not in excluded
        and (text.axes is None or text.axes.get_visible())
        and text.get_visible()
        and to_rgba(text.get_color(), text.get_alpha())[3] > 0
        and text.get_text().strip()
    ]


def _missing_glyphs(texts):
    """Check plain text against the same fallback families as the Agg renderer."""
    fonts = {}
    missing = set()
    for text in texts:
        label, math = text._preprocess_math(text.get_text())
        if math:
            continue
        props = text.get_fontproperties()
        if props not in fonts:
            paths = font_manager.fontManager._find_fonts_by_props(props)
            fonts[props] = [font_manager.get_font(path) for path in paths]
        for char in label:
            if not char.isspace() and not any(
                font.get_char_index(ord(char)) for font in fonts[props]
            ):
                missing.add(ord(char))
                if len(missing) == 6:
                    return missing
    return missing


def _text_box(text, renderer):
    """Extent of the words alone; an annotation's own box includes its arrow."""
    return Text.get_window_extent(text, renderer).frozen()


def _text_corners(text, box, renderer):
    """Corners of the words; a tilted label fills little of its upright box."""
    if text.get_rotation() % 90 == 0:
        return np.array(
            [(box.x0, box.y0), (box.x1, box.y0), (box.x1, box.y1), (box.x0, box.y1)]
        )
    flat = copy(text)
    flat.stale_callback = None
    flat.set_rotation(0)
    size = _text_box(flat, renderer)
    angle = np.deg2rad(text.get_rotation())
    along = np.array([np.cos(angle), np.sin(angle)]) * size.width / 2
    across = np.array([-np.sin(angle), np.cos(angle)]) * size.height / 2
    center = np.array([(box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2])
    return center + np.array(
        [-along - across, along - across, along + across, across - along]
    )


def _corners_overlap(one, many):
    """Separating-axis test of one box against many, each given by four corners.

    Touching by up to one pixel is not an overlap.
    """
    apart = np.zeros(len(many), dtype=bool)
    for boxes in (np.broadcast_to(one, many.shape), many):
        for first, second in ((0, 1), (1, 2)):
            edge = boxes[:, second] - boxes[:, first]
            length = np.hypot(*edge.T)
            axis = edge / np.where(length > 0, length, np.nan)[:, None]
            own = np.einsum("ij,kj->ki", one, axis)
            other = np.einsum("kij,kj->ki", many, axis)
            shared = np.minimum(own.max(1), other.max(1)) - np.maximum(
                own.min(1), other.min(1)
            )
            apart |= ~(shared > 1)  # also where a box has no extent
    return ~apart


def _overlapping_texts(texts, boxes, renderer):
    """How many pairs of texts print over each other, and the first one drawn."""
    if len(texts) < 2:
        return 0, None
    bounds = np.array([box.extents for box in boxes])
    order = np.argsort(bounds[:, 0], kind="stable")
    bounds = bounds[order]
    upright = np.array([texts[i].get_rotation() % 90 == 0 for i in order])
    corners = None
    if not upright.all():
        corners = np.array([_text_corners(texts[i], boxes[i], renderer) for i in order])
    count, first = 0, (len(texts), 0)
    ends = np.searchsorted(bounds[:, 0], bounds[:, 2] - 1)
    for i, end in enumerate(ends):
        near = slice(i + 1, end)
        shared = np.minimum(bounds[near, 3], bounds[i, 3]) - np.maximum(
            bounds[near, 1], bounds[i, 1]
        )
        widths = np.minimum(bounds[near, 2], bounds[i, 2]) - bounds[near, 0]
        hits = np.flatnonzero((shared > 1) & (widths > 1)) + i + 1
        # The boxes of upright texts are exact, only tilted ones need a closer look.
        close = ~(upright[i] & upright[hits])
        if corners is not None and close.any():
            close[close] = ~_corners_overlap(corners[i], corners[hits[close]])
            hits = hits[~close]
        if len(hits):
            count += len(hits)
            one, other = sorted((int(order[i]), int(order[hits].min())))
            first = min(first, (one, other))
    return count, first if count else None


def _overlaps(a, b):
    return (
        min(a.x1, b.x1) - max(a.x0, b.x0) > 1 and min(a.y1, b.y1) - max(a.y0, b.y0) > 1
    )


def _inside(inner, outer, tolerance=1):
    return (
        inner.x0 >= outer.x0 - tolerance
        and inner.y0 >= outer.y0 - tolerance
        and inner.x1 <= outer.x1 + tolerance
        and inner.y1 <= outer.y1 + tolerance
    )


def _marker_hits(offsets, radii, box):
    return np.any(
        (offsets[:, 0] + radii > box.x0)
        & (offsets[:, 0] - radii < box.x1)
        & (offsets[:, 1] + radii > box.y0)
        & (offsets[:, 1] - radii < box.y1)
    )


def _visible_members(artist, count):
    if artist.get_hatch():
        return np.ones(count, dtype=bool)
    visible = np.zeros(count, dtype=bool)
    for colors in (artist.get_facecolor(), artist.get_edgecolor()):
        if len(colors):
            visible |= np.resize(colors[:, 3] > 0, count)
    return visible


def _strokes(line):
    """Unbroken runs of a line in pixels; native hit tests draw through the gaps."""
    path = line.get_transform().transform_path(line.get_path())
    drawn = np.isfinite(path.vertices).all(axis=1)
    if drawn.all():
        return [path]
    edges = np.flatnonzero(np.diff(drawn, prepend=False, append=False))
    return [Path(path.vertices[a:b]) for a, b in edges.reshape(-1, 2)]


def _artist_hit(artist, box, renderer):
    alpha = artist.get_alpha()
    if not artist.get_visible() or (
        alpha is not None and np.all(np.asarray(alpha) == 0)
    ):
        return False
    if artist.get_clip_on():
        box = Bbox.intersection(box, artist.axes.bbox)
        if box is None or box.width <= 0 or box.height <= 0:
            return False
    if isinstance(artist, Patch):
        filled = to_rgba(artist.get_facecolor())[3] > 0 or bool(artist.get_hatch())
        if not filled and (
            to_rgba(artist.get_edgecolor())[3] == 0 or artist.get_linewidth() == 0
        ):
            return False
        path = artist.get_transform().transform_path(artist.get_path())
        return path.intersects_bbox(box, filled=filled)
    if isinstance(artist, PathCollection):
        offsets = artist.get_offset_transform().transform(
            np.ma.filled(artist.get_offsets(), np.nan)
        )
        sizes = np.resize(artist.get_sizes(), len(offsets))
        radii = np.sqrt(np.maximum(sizes, 0)) * artist.figure.dpi / 144
        visible = _visible_members(artist, len(offsets))
        return bool(_marker_hits(offsets[visible], radii[visible], box))
    if isinstance(artist, (LineCollection, PolyCollection)):
        paths = artist.get_paths()
        return any(
            artist.get_transform()
            .transform_path(path)
            .intersects_bbox(box, filled=isinstance(artist, PolyCollection))
            for path, visible in zip(
                paths, _visible_members(artist, len(paths)), strict=True
            )
            if visible
        )
    if isinstance(artist, AxesImage):
        pixels = artist.get_array()
        if pixels is None or not np.ma.count(pixels):
            return False
        if pixels.ndim == 3 and pixels.shape[-1] == 4:
            opacity = pixels[..., 3]
            if alpha is not None:
                opacity = opacity * alpha
            if not np.any(opacity > 0):
                return False
    if isinstance(artist, Line2D):
        strokes = _strokes(artist)
        if (
            artist.get_linestyle() not in ("None", "none", "", " ")
            and to_rgba(artist.get_color(), alpha)[3] > 0
            and any(path.intersects_bbox(box, filled=False) for path in strokes)
        ):
            return True
        if artist.get_marker() not in ("None", "none", "", " ") and any(
            to_rgba(color, alpha)[3] > 0
            for color in (
                artist.get_markerfacecolor(),
                artist.get_markeredgecolor(),
                artist.get_markerfacecoloralt()
                if artist.get_fillstyle() not in ("full", "none")
                else "none",
            )
        ):
            radius = artist.get_markersize() * artist.figure.dpi / 144
            return any(_marker_hits(path.vertices, radius, box) for path in strokes)
        return False
    return _overlaps(artist.get_window_extent(renderer), box)


def _axes(figure):
    return [ax for ax in figure.findobj(Axes) if ax.get_visible()]


def _legends(figure):
    return [
        legend
        for legend in [*(ax.get_legend() for ax in _axes(figure)), *figure.legends]
        if legend is not None and legend.get_visible()
    ]


def legend_sizes(figure) -> list[int]:
    """Entries of every legend that is drawn, guides beside a matrix included."""
    return [
        len(legend.get_texts())
        for legend in figure.findobj(Legend)
        if legend.get_visible() and (legend.axes is None or legend.axes.get_visible())
    ]


def _collisions(figure, renderer):
    collisions = []
    for legend in _legends(figure):
        box = legend.get_window_extent(renderer)
        count = sum(
            _artist_hit(artist, box, renderer)
            for ax in _axes(figure)
            for artist in [*ax.patches, *ax.lines, *ax.collections, *ax.images]
        )
        if count:
            collisions.append((legend, count))
    return collisions


def _panel_index(axes):
    """Panel that owns a main, secondary or guide axes; ``None`` for the figure."""
    owner = getattr(axes, "_mudplot_semantic_guide_axis", axes)
    return getattr(owner, "_mudplot_panel", None)


# Below this contrast a word disappears in print (WCAG floor for large text).
_TEXT_CONTRAST = 3.0


def _behind(pixels, box, ink):
    """Most common colour around the strokes of a text, and not the text's own."""
    height, width = pixels.shape[:2]
    x0, x1 = max(0, math.floor(box.x0)), min(width, math.ceil(box.x1))
    y0, y1 = (
        max(0, math.floor(height - box.y1)),
        min(height, math.ceil(height - box.y0)),
    )
    if x1 <= x0 or y1 <= y0:
        return None
    step = max(1, int(math.sqrt((x1 - x0) * (y1 - y0) / 4000)))
    crop = pixels[y0:y1:step, x0:x1:step, :3].reshape(-1, 3).astype(np.uint32)
    codes, counts = np.unique(
        crop[:, 0] << 16 | crop[:, 1] << 8 | crop[:, 2], return_counts=True
    )
    for index in np.argsort(-counts, kind="stable")[:2]:
        code = int(codes[index])
        color = np.array([code >> 16, code >> 8 & 255, code & 255]) / 255
        # Heavy type can cover more of its box than the paper between the strokes.
        if np.abs(color - ink).max() > 0.02 and counts[index] >= 0.1 * len(crop):
            return color
    return np.asarray(ink)


def _faint_texts(figure, texts, boxes):
    """Texts that hardly differ from what is printed behind them."""
    pixels = np.asarray(figure.canvas.buffer_rgba())
    found = defaultdict(list)
    for text, box in zip(texts, boxes, strict=True):
        if text.get_path_effects():
            continue
        rgba = np.asarray(to_rgba(text.get_color(), text.get_alpha()))
        behind = _behind(pixels, box, rgba[:3])
        if behind is None:
            continue
        ratio = contrast(rgba, behind)
        if ratio < _TEXT_CONTRAST:
            found[_panel_index(text.axes)].append((ratio, text))
    return found


class _Ink:
    """Drawn data of one axes in pixels, kept because many texts ask for it."""

    def __init__(self, axes):
        self.strokes, self.points, self.faces = [], [], []
        for artist in (*axes.lines, *axes.collections):
            if not artist.get_visible() or artist.get_alpha() == 0:
                continue
            if isinstance(artist, Line2D):
                strokes = _strokes(artist)
                if artist.get_linestyle() not in _ABSENT and artist.get_linewidth() > 0:
                    self.strokes += strokes
                if artist.get_marker() not in _ABSENT and artist.get_markersize() > 0:
                    radius = artist.get_markersize() * axes.figure.dpi / 144
                    self.points += [
                        (run.vertices, np.float64(radius)) for run in strokes
                    ]
            elif isinstance(artist, LineCollection):
                visible = _visible_members(artist, len(artist.get_paths()))
                self.strokes += [
                    artist.get_transform().transform_path(path)
                    for path, seen in zip(artist.get_paths(), visible, strict=True)
                    if seen
                ]
            elif isinstance(artist, PathCollection):
                offsets = artist.get_offset_transform().transform(
                    np.ma.filled(artist.get_offsets(), np.nan)
                )
                seen = _visible_members(artist, len(offsets))
                sizes = np.resize(artist.get_sizes(), len(offsets))
                radii = np.sqrt(np.maximum(sizes, 0)) * axes.figure.dpi / 144
                self.points.append((offsets[seen], radii[seen]))
        for container in axes.containers:
            if isinstance(container, BarContainer):
                self.faces += [
                    patch.get_window_extent()
                    for patch in container.patches
                    if patch.get_visible() and to_rgba(patch.get_facecolor())[3] > 0
                ]

    def covered_by(self, box):
        """Whether the words in ``box`` print over a mark's edge, stroke or marker."""
        for path in self.strokes:
            if path.intersects_bbox(box, filled=False):
                return True
        for centers, radii in self.points:
            # A marker that holds the whole text is its background, not a collision.
            reach = np.hypot(box.width, box.height) / 2
            small = radii < reach
            if np.ndim(radii) == 0:
                if small and _marker_hits(centers, radii, box):
                    return True
            elif _marker_hits(centers[small], radii[small], box):
                return True
        for face in self.faces:
            shared = Bbox.intersection(face, box)
            if (
                shared is not None
                and not _inside(box, face, tolerance=0)
                and shared.width > 0.1 * box.width
                and shared.height > 0.25 * box.height
            ):
                return True
        return False


def _texts_on_data(texts, boxes):
    """Words inside the axes that print over strokes, markers or bar edges."""
    found, ink = defaultdict(list), {}
    for text, box in zip(texts, boxes, strict=True):
        ax = text.axes
        index = _panel_index(ax)
        # Halos and boxes behind words are the author's answer to this problem;
        # a tilted label's upright box says too little about its strokes.
        if (
            index is None
            or text not in ax.texts
            or text.get_path_effects()
            or text.get_bbox_patch() is not None
            or text.get_rotation() % 90
        ):
            continue
        # Font boxes include room for accents and descenders.
        upright = text.get_rotation() % 180 == 0
        margins = (0.04, 0.2) if upright else (0.2, 0.04)
        words = Bbox.from_extents(
            box.x0 + margins[0] * box.width,
            box.y0 + margins[1] * box.height,
            box.x1 - margins[0] * box.width,
            box.y1 - margins[1] * box.height,
        )
        main = getattr(ax, "_mudplot_semantic_guide_axis", ax)
        for data in (main, getattr(main, "_mudplot_secondary_axis", None)):
            if data is None or not data.bbox.overlaps(words):
                continue
            if data not in ink:
                ink[data] = _Ink(data)
            if ink[data].covered_by(words):
                found[index].append(text)
                break
    return found


def _look(handle):
    """Kind, colour and cue of a legend handle, as far as they can be compared."""
    if isinstance(handle, ErrorbarContainer):
        handle = handle.lines[0]
    if isinstance(handle, BarContainer):
        handle = handle.patches[0] if handle.patches else None
    if isinstance(handle, Line2D):
        cue = handle.get_marker(), handle.get_linestyle()
        return "line", to_hex(handle.get_color()), cue
    if isinstance(handle, Patch):
        return "area", to_hex(handle.get_facecolor()), handle.get_hatch() or ""
    if isinstance(handle, (PathCollection, PolyCollection)):
        faces = np.asarray(handle.get_facecolor())
        faces = faces if len(faces) else np.asarray(handle.get_edgecolor())
        if handle.get_array() is not None or not len(faces):
            return None
        if isinstance(handle, PolyCollection):
            return "area", to_hex(tuple(faces[0])), handle.get_hatch() or ""
        shape = np.asarray(handle.get_paths()[0].vertices).tobytes()
        return "points", to_hex(tuple(faces[0])), shape
    return None


def _conflict(one, other):
    """Whether a reader would take two looks for two different series."""
    if one[1] != other[1]:
        # A fill is often a lighter tint of its line, so a small step is no conflict.
        first, second = srgb_to_lab(
            np.array([to_rgba(look[1])[:3] for look in (one, other)])
        )
        if delta_e2000(first, second) > 20:
            return True
    if one[0] != other[0]:
        return False
    if one[0] != "line":
        return one[2] != other[2]
    markers = one[2][0], other[2][0]
    if any(marker in _ABSENT for marker in markers):
        return False
    return markers[0] != markers[1]


def _changing_series(axes):
    """Names whose colour or cue differs between two panels: (name, a, b)."""
    first, changed = {}, {}
    for ax in axes:
        entries = ax._mudplot_legend_entries
        for handle, name in zip(entries.handles, entries.labels, strict=True):
            look = _look(handle)
            if look is None:
                continue
            index, known = first.setdefault(name, (_panel_index(ax), look))
            if index == _panel_index(ax) or name in changed:
                continue
            if _conflict(known, look):
                changed[name] = index, _panel_index(ax)
    return [(name, *panels) for name, panels in changed.items()]


# The ``x`` and ``y`` fields of these layers are not two positions on two axes.
_NOT_POSITIONS = {"pie", "spectrum", "table", "patch"}
_ONE_SIDED = {"box", "violin", "boxenplot", "stripplot", "swarmplot"}
# Native points and hexagons ignore ``orient``.
_UNTURNED = {"scatter", "hexbin"}


def _axis_fields(layer):
    """Columns shown along the horizontal and along the vertical axis."""
    across, up = layer.x or None, layer.y or None
    if layer.type in _NOT_POSITIONS:
        return None, None
    if layer.type == "broken_barh":
        up = None  # Durations run along the same axis as the starts.
    elif layer.type == "stairs" or (layer.type in _ONE_SIDED and up is None):
        across, up = None, across
    elif layer.type == "band":
        up = None  # A bound does not name the quantity.
    elif layer.regression is not None and layer.regression.residual:
        up = None
    interval = getattr(layer, "interval", None)
    turned = (
        layer.type == "barh"
        or (layer.orient == "h" and layer.type not in _UNTURNED)
        or (interval is not None and interval.orient == "h")
    )
    return (up, across) if turned else (across, up)


def _value_field(layer):
    """The measured column of a layer and whether its axis is the horizontal one."""
    column = layer.y or layer.x or None
    return column, column is not None and _axis_fields(layer)[0] == column


def _numbers(values):
    return [
        float(v)
        if isinstance(v, (int, float)) and not isinstance(v, bool)
        else math.nan
        for v in values
    ]


def _drawn_rows(layer, panel, columns):
    """Mask of the rows a layer draws; ``None`` where only its statistics tell."""
    from ._semantics import semantic_rows
    from ._temporal_data import select_line_rows

    count = len(next(iter(columns.values()), ()))
    if layer.type in {"line", "lineplot"}:
        rows = select_line_rows(columns, layer, panel, barriers=layer.type == "line")
    elif layer.semantics is not None:
        rows = semantic_rows(columns, layer)
    elif layer.order is not None:
        return None
    else:
        rows = range(count)
    interval = None if layer.interval is None else layer.interval.order
    for name, order in ((layer.group, layer.hue_order), (layer.x, interval)):
        if name in columns and order is not None:
            values, listed = columns[name], set(map(raw_key, order))
            rows = [row for row in rows if raw_key(values[row]) in listed]
    drawn = np.zeros(count, dtype=bool)
    drawn[list(rows)] = True
    return drawn


def _lost_on_log(panel, columns, axes):
    """Values a log axis cannot show: (layer index, column, how many, total)."""
    for li, layer in enumerate(panel.layers):
        target = axes[1] if layer.axis == "y2" and len(axes) > 1 else axes[0]
        scales = target.get_xscale(), target.get_yscale()
        if "log" not in scales:
            continue
        fields = _axis_fields(layer)
        rows = _drawn_rows(layer, panel, columns)
        if rows is None:
            continue
        missing = [
            [
                v is None or (isinstance(v, float) and math.isnan(v))
                for v in columns[name]
            ]
            for name in fields
            if name in columns
        ]
        for name, scale in zip(fields, scales, strict=True):
            if scale != "log" or name not in columns:
                continue
            values = np.array(_numbers(columns[name]))
            drawn = np.isfinite(values) & ~np.any(missing, axis=0) & rows
            lost = int(np.count_nonzero(drawn & (values <= 0)))
            if lost:
                yield li, name, lost, int(drawn.sum())


def _unreadable_series(panel, columns, axes):
    """Series that lie flat on zero beside much larger ones on a linear axis."""
    tops = defaultdict(list)
    for li, layer in enumerate(panel.layers):
        if layer.type not in _MEASURED or layer.semantics is not None:
            continue
        name, horizontal = _value_field(layer)
        target = axes[1] if layer.axis == "y2" and len(axes) > 1 else axes[0]
        axis = target.xaxis if horizontal else target.yaxis
        low, high = sorted(axis.get_view_interval())
        if name not in columns or axis.get_scale() != "linear" or not low <= 0 <= high:
            continue
        values = np.abs(_numbers(columns[name]))
        groups = columns[layer.group] if layer.group else [layer.label] * len(values)
        size = target.bbox.width if horizontal else target.bbox.height
        unit = size * 72 / target.figure.dpi / (high - low)
        for group in dict.fromkeys(groups):
            mine = values[[g == group for g in groups]]
            mine = mine[np.isfinite(mine)]
            # A lone marker is a remark rather than a series.
            if len(mine) > (layer.type in ("line", "scatter")):
                top = float(mine.max())
                tops[axis].append(
                    (li, name if group is None else group, top, top * unit)
                )
    for series in tops.values():
        largest = max(top for *_, top, _ in series)
        for li, name, top, points in series:
            # Anything below is rounding noise of a true zero, not a small series.
            if 1e-9 * largest < top and points < 1.5 and largest * points > 20 * top:
                yield li, name, top, points


_ABSENT = (None, "none", "None", "", " ")
_MEASURED = {"line", "scatter", "bar", "barh", "errorbar", "lineplot", "barplot"}


def _split_bins(panel, columns):
    """Bin widths of supplied histograms that count on different grids."""
    widths = []
    for li, layer in enumerate(panel.layers):
        if layer.type != "hist" or layer.histogram is not None or layer.density:
            continue
        if layer.x not in columns:
            continue
        values = np.array(_numbers(columns[layer.x]))
        groups = columns[layer.group] if layer.group else [layer.label] * len(values)
        for group in dict.fromkeys(groups):
            mine = values[[g == group for g in groups]]
            mine = mine[np.isfinite(mine)]
            if len(mine):
                edges = np.histogram_bin_edges(mine, layer.bins)
                widths.append((li, group, edges))
    if len(widths) > 1 and any(
        len(edges) != len(widths[0][2]) or not np.allclose(edges, widths[0][2])
        for *_, edges in widths[1:]
    ):
        return [(li, group, float(np.diff(e).mean())) for li, group, e in widths]
    return []


def _hatch_problem(patch, horizontal):
    """Why a hatch turns into noise at print size, or an empty string.

    ``horizontal`` is the direction of a bar and ``None`` for any other area.
    """
    marks = Counter(patch.get_hatch())
    crossed = marks["x"] + marks["X"]
    # Matplotlib repeats each symbol six times per inch along both axes, every 12 pt.
    pitches = [
        12 * spread / count
        for count, spread in (
            (marks["/"] + crossed, math.sqrt(2)),
            (marks["\\"] + crossed, math.sqrt(2)),
            (marks["-"] + marks["+"], 1),
            (marks["|"] + marks["+"], 1),
            (max(marks[c] for c in "oO.*"), 1),
        )
        if count
    ]
    if pitches and min(pitches) < 3:
        return f"hatch strokes are {min(pitches):.1f} pt apart"
    if horizontal is not None:
        box = patch.get_window_extent()
        width = (box.height if horizontal else box.width) * 72 / patch.figure.dpi
        if 1 <= width < 3:  # Below that, no stroke of a hatch shows at all.
            return f"hatched bars are {width:.1f} pt wide"
    return ""


def _needs_description(axis, axes, name):
    """An axis without a label is fine if its ticks are names or a neighbour's."""
    texts = [
        label.get_text().strip()
        for label in axis.get_ticklabels()
        if label.get_visible() and label.get_text().strip()
    ]
    if not axis.get_visible() or not axis.axes.axison or not texts:
        return False
    if not any(re.fullmatch(_NUMBER, text.replace("$", "")) for text in texts):
        return False
    frame, view = axis.axes.bbox, axis.get_view_interval()
    for other in axes:
        peer = other.xaxis if name == "x" else other.yaxis
        if peer is axis or not peer.label.get_text().strip():
            continue
        place = other.bbox
        aligned = (
            (place.x0, place.x1, frame.x0, frame.x1)
            if name == "x"
            else (place.y0, place.y1, frame.y0, frame.y1)
        )
        level = (
            (place.y0, place.y1, frame.y0, frame.y1)
            if name == "x"
            else (place.x0, place.x1, frame.x0, frame.x1)
        )
        # One label often serves a whole row or column of equal axes.
        if np.allclose(peer.get_view_interval(), view) and any(
            abs(ends[0] - ends[2]) < 2 and abs(ends[1] - ends[3]) < 2
            for ends in (aligned, level)
        ):
            return False
    return True


_NUMBER = (
    r"[-+\u2212]?[\d.,]+\s*([kKMGBT%]|[x\u00d7e].*)?"
    r"|.*\\mathdefault.*|.*\\times.*|.*10\^.*"
)


def _legend_key(legend):
    from ._legend_place import entry_name

    entries = []
    for text, handle in zip(legend.get_texts(), legend.legend_handles, strict=True):
        style = tuple(
            repr(getattr(handle, getter)())
            for getter in (
                "get_facecolor",
                "get_edgecolor",
                "get_color",
                "get_marker",
                "get_linestyle",
                "get_hatch",
            )
            if hasattr(handle, getter)
        )
        written = (*entry_name(None, text.get_text()), text.get_url())
        entries.append((written, type(handle).__name__, style))
    return legend.get_title().get_text(), tuple(entries)


@matplotlib_context()
def assess(figure, spec, *, min_font_pt=8.0, trace=None):
    """Measure the configured physical canvas, not a resized preview or tight crop.

    ``trace`` is the ``RenderTrace`` of this figure; it tells which layer drew a mark.
    """
    figure.canvas.draw()
    renderer = figure.canvas.get_renderer()
    issues = []

    def add(code, message, suggestion, *, panel=None, layer=None, level="warning"):
        issues.append(LintIssue(level, message, code, suggestion, panel, layer))

    collisions = _collisions(figure, renderer)
    for legend, count in collisions:
        add(
            "legend-data",
            f"The legend covers {count} drawn data artist(s).",
            'Render with layout_policy="smart" or place the legend outside.',
            panel=_panel_index(legend.axes),
            level="error",
        )
    texts = drawn_texts(figure)
    if missing := _missing_glyphs(texts):
        codes = ", ".join(f"U+{code:04X}" for code in sorted(missing))
        add(
            "missing-glyph",
            f"The rendered fonts lack characters in visible text: {codes}.",
            "Choose an installed font covering these characters after setting style.",
        )
    boxes = [_text_box(text, renderer) for text in texts]
    overlaps, first = _overlapping_texts(texts, boxes, renderer)
    if first is not None:
        left, right = (texts[index] for index in first)
        add(
            "text-overlap",
            f"{overlaps} text overlaps; first: "
            f"{(left.get_text(), right.get_text())!r}.",
            "Shorten explicit labels, reduce ticks or increase the publication size.",
            panel=_panel_index(left.axes),
            level="error",
        )
    for index, found in _texts_on_data(texts, boxes).items():
        add(
            "text-on-data",
            f"{len(found)} text(s) print over data; first: {found[0].get_text()!r}.",
            "Move the text to an empty part of the panel, or name curves with "
            '.legend(location="direct").',
            panel=index,
            layer=getattr(found[0], "_mudplot_layer_index", None),
        )
    for index, found in _faint_texts(figure, texts, boxes).items():
        ratio, text = min(found, key=lambda item: item[0])
        add(
            "faint-text",
            f"{len(found)} text(s) have a contrast below {_TEXT_CONTRAST:g}:1; "
            f"{text.get_text()!r} has {ratio:.1f}:1.",
            "Use a darker text colour, or white text on a dark fill.",
            panel=index,
            layer=getattr(text, "_mudplot_layer_index", None),
        )
    if faces := _fonts.type3_faces(figure):
        add(
            "type3-font",
            f"A PDF would embed {len(faces)} font(s) as Type 3: {', '.join(faces)}.",
            "Choose a font family with TrueType outlines, such as DejaVu Sans.",
        )
    clipped = [
        text.get_text()
        for text, box in zip(texts, boxes, strict=True)
        if not _inside(box, figure.bbox)
    ]
    clipped += [
        "legend"
        for legend in _legends(figure)
        if not _inside(legend.get_window_extent(renderer), figure.bbox)
    ]
    if clipped:
        add(
            "clipped",
            f"Elements extend beyond the intended canvas: {clipped[:4]!r}.",
            "Shorten labels or increase size; tight crops change export size.",
            level="error",
        )
    smallest = min((text.get_fontsize() for text in texts), default=0)
    if texts and smallest < min_font_pt:
        add(
            "small-text",
            f"Smallest rendered text is {smallest:g} pt.",
            f"Use at least {min_font_pt:g} pt at the intended publication size.",
        )
    keys = [_legend_key(legend) for legend in _legends(figure)]
    duplicates = sum(count - 1 for count in Counter(keys).values())
    if duplicates:
        repeated = next(
            legend
            for i, legend in enumerate(_legends(figure))
            if keys.index(keys[i]) < i
        )
        add(
            "duplicate-legend",
            f"{duplicates} legend(s) repeat identical encodings.",
            'Use .shared_legend() or layout_policy="smart" for one legend.',
            panel=_panel_index(repeated.axes),
        )
    axes = panel_axes(figure)
    if not axes:
        axes = figure.axes[: len(spec.panels)]
    for name, one, other in _changing_series(axes)[:6]:
        add(
            "changing-series",
            f"{name!r} looks different in panel {one} and panel {other}.",
            "Give it one look with .series_styles({name: {...}}) or one hue_order.",
            panel=other,
        )
    for index, (ax, panel) in enumerate(zip(axes, spec.panels, strict=True)):
        if ax.bbox.width / figure.dpi < 0.9 or ax.bbox.height / figure.dpi < 0.7:
            add(
                "crowded-panel",
                "Panel is too small for ordinary scientific labels.",
                "Use fewer panels per figure or increase the intended export size.",
                panel=index,
            )
        secondary = getattr(ax, "_mudplot_secondary_axis", None)
        data_axes = [ax] if secondary is None else [ax, secondary]
        descriptions = [(panel.x, "x", ax.xaxis), (panel.y, "y", ax.yaxis)]
        if panel.y2 is not None and secondary is not None:
            descriptions.append((panel.y2, "y2", secondary.yaxis))
        for axis, name, drawn in descriptions:
            label = (axis.label or "").strip()
            raw_label = "_" in label and label in _axis_columns(panel, name)
            if (
                raw_label
                or re.fullmatch(r"(x|y2?|value|metric|column[_ ]?\d*)", label, re.I)
                or (
                    not label
                    and (name == "y2" or not drawn.label.get_text().strip())
                    and (name == "y2" or _needs_description(drawn, axes, name))
                )
            ):
                add(
                    "axis-description",
                    f"{name}-axis lacks a scientific description.",
                    "Supply a meaningful description and known units using "
                    + (
                        ".secondary_yaxis(label=...)." if name == "y2" else ".labels()."
                    ),
                    panel=index,
                )
        if re.fullmatch(
            r"(plot|figure|panel|untitled)([ _-]*\d*)", panel.title or "", re.I
        ):
            add(
                "generic-title",
                "Panel title is a generic placeholder.",
                "Name the scientific comparison or remove the redundant title.",
                panel=index,
            )
        directions: dict[object, bool] = {
            patch: container.orientation == "horizontal"
            for data_ax in data_axes
            for container in data_ax.containers
            if isinstance(container, BarContainer)
            for patch in container.patches
        }
        hatched = [
            problem
            for data_ax in data_axes
            for patch in (*data_ax.patches, *data_ax.collections)
            if patch.get_visible() and patch.get_hatch()
            if (problem := _hatch_problem(patch, directions.get(patch)))
        ]
        if hatched:
            add(
                "hatch-noise",
                f"{len(hatched)} filled area(s) have a hatch too dense for print: "
                f"{hatched[0]}.",
                "Repeat each hatch symbol at most twice, or drop hatches with "
                ".encoding(hatches=[]) and name the bars directly.",
                panel=index,
            )
        columns = panel_columns(spec.data.columns, panel)
        issues.extend(_value_findings(panel, columns, index, data_axes))
        issues.extend(bar_findings(data_axes, panel, index, trace))
        collections = (
            (data_ax, collection)
            for data_ax in data_axes
            for collection in data_ax.collections
        )
        for data_ax, collection in collections:
            if not isinstance(collection, PathCollection):
                continue
            points = collection.get_offset_transform().transform(
                np.ma.filled(collection.get_offsets(), np.nan)
            )
            bounds = data_ax.bbox
            visible = (
                np.isfinite(points).all(axis=1)
                & (points[:, 0] >= bounds.x0)
                & (points[:, 0] <= bounds.x1)
                & (points[:, 1] >= bounds.y0)
                & (points[:, 1] <= bounds.y1)
            )
            points = points[visible]
            if len(points) > 50:
                diameter = max(2, np.sqrt(np.max(collection.get_sizes(), initial=0)))
                cells = np.floor(points / (diameter * figure.dpi / 72))
                fraction = 1 - len(np.unique(cells, axis=0)) / len(points)
                if fraction > 0.25:
                    add(
                        "overcrowded-data",
                        f"{fraction:.0%} of markers share display cells.",
                        "Use mp.recommend(): inspect trends, distributions or events; "
                        "do not silently aggregate or remove observations.",
                        panel=index,
                    )
    return LintReport(
        tuple(issues),
        {
            "size_inches": list(figure.get_size_inches()),
            "dpi": figure.dpi,
            "pixels": list(figure.canvas.get_width_height()),
            "min_font_pt": smallest,
            "legend_data_collisions": len(collisions),
            "text_overlaps": overlaps,
            "clipped_elements": len(clipped),
            "duplicate_legends": duplicates,
        },
    )


def _axis_columns(panel, name):
    """Columns drawn along the ``x``, ``y`` or ``y2`` axis of a panel."""
    return {
        column
        for layer in panel.layers
        if name == "x" or layer.axis == name
        if (column := _axis_fields(layer)[0 if name == "x" else 1])
    }


def _value_findings(panel, columns, index, data_axes):
    """Findings about the supplied numbers and the axes that should show them."""

    def issue(code, message, suggestion, layer=None, level="warning"):
        return LintIssue(level, message, code, suggestion, index, layer)

    measured = dict.fromkeys(
        name
        for layer in panel.layers
        if (name := _value_field(layer)[0]) in columns
        and layer.type not in _NOT_POSITIONS
    )
    numbers = np.array([v for name in measured for v in _numbers(columns[name])])
    numbers = numbers[np.isfinite(numbers)]
    if len(numbers) and not numbers.any():
        yield issue(
            "all-zero",
            f"All {len(numbers)} plotted values are zero.",
            "Check the precision and the meaning of the measured columns.",
        )
    fields = dict.fromkeys(
        name for layer in panel.layers for name in (layer.x, layer.y) if name in columns
    )
    for name in fields:
        for code, message, suggestion in numeric_warnings(columns[name]):
            # Zeros and range depend on the axis, which is measured here instead.
            if code == "coordinate-precision" or (
                code == "small-scale" and name in measured
            ):
                yield issue(code, f"{name}: {message}", suggestion)
    for li, name, lost, total in _lost_on_log(panel, columns, data_axes):
        yield issue(
            "log-loss",
            f"{lost} of {total} values in {name!r} are zero or negative and vanish on "
            "the log axis.",
            'Use a linear axis or scale="symlog" to show them, or say in the caption '
            "that they are left out.",
            li,
        )
    small = list(_unreadable_series(panel, columns, data_axes))
    if small and not any(
        re.fullmatch(_NUMBER, text.get_text().strip())
        for ax in data_axes
        for text in ax.texts
    ):
        li, name, top, points = small[0]
        yield issue(
            "wide-scale",
            f"{len(small)} series cannot be told from zero; {name!r} peaks at "
            f"{top:.3g}, {points:.1f} pt above zero.",
            "Use a log axis for positive values, or a panel of its own for the small "
            "series.",
            li,
        )
    if split := _split_bins(panel, columns):
        listed = ", ".join(
            f"{width:.3g}" + (f" for {str(group)!r}" if group is not None else "")
            for _, group, width in split[:4]
        )
        yield issue(
            "separate-bins",
            f"The histograms use different bins (widths {listed}), so their counts "
            "cannot be compared.",
            'Draw one layer: .hist(x, group=..., multiple="layer") shares the bins.',
            split[1][0],
        )


def _direct_labels(ax, legend, *, print_safe):
    containers = [c for c in ax.containers if isinstance(c, BarContainer)]
    if (
        len(containers) != 2
        or len(legend.get_texts()) != 2
        or any(
            len(c.patches) != 1 or c.orientation != "vertical" or c.errorbar is not None
            for c in containers
        )
        or legend.get_title().get_text()
        or any(text.get_url() for text in legend.get_texts())
    ):
        return False
    if any(
        container.get_label() != text.get_text()
        for container, text in zip(containers, legend.get_texts(), strict=True)
    ):
        return False
    figure = ax.figure
    renderer = figure.canvas.get_renderer()
    if _overlaps(*(c.patches[0].get_window_extent(renderer) for c in containers)):
        return False
    legend.set_visible(False)
    original_texts = drawn_texts(figure)
    labels = []
    fits = True
    for container, text in zip(containers, legend.get_texts(), strict=True):
        bar = container.patches[0]
        if bar.get_height() == 0:
            fits = False
            break
        positive = bar.get_height() > 0
        top = bar.get_y() + bar.get_height()
        annotation = ax.annotate(
            text.get_text(),
            (bar.get_x() + bar.get_width() / 2, top),
            xytext=(0, 4 if positive else -4),
            textcoords="offset points",
            ha="center",
            va="bottom" if positive else "top",
            fontsize=text.get_fontsize(),
            clip_on=False,
        )
        labels.append(annotation)
        figure.canvas.draw()
        renderer = figure.canvas.get_renderer()
        box = annotation.get_window_extent(renderer)
        if not _inside(box, ax.bbox, tolerance=-1):
            annotation.set_position((0, -5 if positive else 5))
            annotation.set_verticalalignment("top" if positive else "bottom")
            annotation.set_color(text_on(bar.get_facecolor(), paper(ax)))
            figure.canvas.draw()
            box = annotation.get_window_extent(renderer)
            if not _inside(box, bar.get_window_extent(renderer), tolerance=-1):
                fits = False
                break
    figure.canvas.draw()
    renderer = figure.canvas.get_renderer()
    valid = (
        fits
        and len(labels) == 2
        and all(_inside(label.get_window_extent(renderer), ax.bbox) for label in labels)
        and not any(
            _overlaps(
                label.get_window_extent(renderer), other.get_window_extent(renderer)
            )
            for label in labels
            for other in [*original_texts, *labels]
            if label is not other
        )
    )
    if valid:
        legend.remove()
        if not print_safe:
            for container in containers:
                container.patches[0].set_hatch("")
        return True
    for label in labels:
        label.remove()
    legend.set_visible(True)
    return False


def _shows_ticks(axis):
    """Whether readers see any value or name along this axis."""
    places = axis.get_majorticklocs()
    if not len(places) or not axis.get_visible():
        return False
    first = axis.get_major_ticks(1)[0]
    return (first.label1.get_visible() or first.label2.get_visible()) and any(
        text.strip() for text in axis.get_major_formatter().format_ticks(places)
    )


def name_axes(figure, spec, axes):
    """Readable axis names and plain number ticks, before anything is measured."""
    repairs = []
    # An author who names a quantity in one panel left it out of the others.
    named = {
        (name, column)
        for panel in spec.panels
        for axis, name in ((panel.x, "x"), (panel.y, "y"))
        if axis.label
        for column in _axis_columns(panel, name)
    }
    for ax, panel in zip(axes, spec.panels, strict=True):
        for axis, name, drawn in ((panel.x, "x", ax.xaxis), (panel.y, "y", ax.yaxis)):
            names = _axis_columns(panel, name)
            if (
                not axis.label
                and not drawn.label.get_text()
                and len(names) == 1
                and not named & {(name, column) for column in names}
                and _shows_ticks(drawn)
            ):
                label = re.sub(r"[_-]+", " ", names.pop())
                drawn.set_label_text(label[:1].upper() + label[1:])
                repairs.append("Used a human-readable column name; units not inferred.")
        formatter = ax.yaxis.get_major_formatter()
        if isinstance(formatter, ScalarFormatter):
            formatter.set_powerlimits((-3, 4))
            formatter.set_useOffset(False)
    return repairs


def _ordinary_legends(spec, axes):
    """Panels whose legend the layout may replace: (index, axes, legend, config).

    Shared guides, one shared legend, direct labels, and hidden or dragged legends
    have another owner.
    """
    if spec.shared_legend is not None:
        return []
    found = []
    for index, (ax, panel) in enumerate(zip(axes, spec.panels, strict=True)):
        legend, config = panel_legend(ax), panel.legend
        if (
            legend is not None
            and legend.get_visible()
            and config.show
            and config.location != "direct"
            and config.bbox_to_anchor is None
        ):
            found.append((index, ax, legend, config))
    return found


def _common_entries(legends):
    """Every entry with all of its handles, or the sentence that says why not."""
    from ._legend_place import entry_name

    titles = {legend.get_title().get_text() for _, _, legend, _ in legends}
    if len(titles) > 1:
        return None, "their titles differ"
    looks, names, sources = {}, {}, {}
    entries, by_name = [], {}
    for index, ax, legend, _ in legends:
        offered = ax._mudplot_legend_entries
        styles = dict(
            zip(
                (text.get_text() for text in legend.get_texts()),
                _legend_key(legend)[1],
                strict=True,
            )
        )
        for handle, label in zip(offered.handles, offered.labels, strict=True):
            look = _look(handle) or (styles.get(label) or (None,))[-1]
            name, source = entry_name(handle, label)
            owner, known = looks.setdefault(name, (index, look))
            if owner != index and known != look:
                return None, f"{name!r} looks different in panels {owner} and {index}"
            owner, other = names.setdefault(look, (index, name))
            if owner != index and other != name:
                return None, (
                    f"{other!r} in panel {owner} and {name!r} in panel {index} "
                    "look the same"
                )
            if looks[name][0] == index:
                entries.append([(handle, label)])
                by_name.setdefault(name, entries[-1])
                sources.setdefault(name, source)
                continue
            known = sources[name]
            if source and known and source != known:
                return None, f"{name!r} has another source in panel {index}"
            # The handle that carries the source speaks for the entry.
            sources[name] = known or source
            by_name[name].insert(
                len(by_name[name]) if known or not source else 0, (handle, label)
            )
    return entries, ""


def _place_common(figure, entries, legends, size):
    """One outside legend for ``entries``, or ``None`` where no place is free."""
    from ._legend_style import legend_handlers

    handles, labels = map(list, zip(*(same[0] for same in entries), strict=True))
    handlers = {}
    for _, ax, _, config in legends:
        offered = ax._mudplot_legend_entries
        handlers |= legend_handlers(offered.handles, config, offered.handlers)
    first = legends[0]
    replaced = [text for _, _, old, _ in legends for text in _legend_texts(old)]
    for location in ("outside upper center", "outside lower center"):
        for columns in range(min(4, len(handles)), 0, -1):
            shared = figure.legend(
                handles,
                labels,
                loc=location,
                ncols=columns,
                fontsize=size,
                title=first[3].title,
                frameon=first[3].frame,
                handler_map=handlers,
            )
            draw_quietly(figure)  # the layout that is kept speaks for itself
            renderer = figure.canvas.get_renderer()
            box = shared.get_window_extent(renderer)
            own = [*replaced, *_legend_texts(shared)]
            if (
                _inside(box, figure.bbox)
                and not any(_overlaps(box, ax.bbox) for ax in native_axes(figure))
                and not any(
                    _overlaps(box, text.get_window_extent(renderer))
                    for text in drawn_texts(figure)
                    if text not in own
                )
            ):
                return shared
            shared.remove()
    return None


def _legend_texts(legend):
    return [*legend.get_texts(), legend.get_title()]


def merge_legends(figure, spec, axes, policy):
    """Replace colliding or repeated panel legends on a settled, drawn layout."""
    from ._legend_place import link_texts
    from ._render import _LINT_TRACE

    repairs = []
    trace = _LINT_TRACE.get()
    for index, ax, legend, _ in _ordinary_legends(spec, axes):
        references = any(
            layer.citation or layer.href or layer.references
            for layer in spec.panels[index].layers
        )
        if not references and _direct_labels(
            ax,
            legend,
            print_safe=policy == "smart-print" or _lightstep_cues(spec.theme),
        ):
            repairs.append("Replaced a two-method bar legend with direct labels.")
            if trace is not None:
                bars = [c for c in ax.containers if isinstance(c, BarContainer)]
                trace.direct.extend(zip(ax.texts[-len(bars) :], bars, strict=True))
    figure.canvas.draw()
    legends = _ordinary_legends(spec, axes)
    keys = [_legend_key(legend) for _, _, legend, _ in legends]
    own = {legend for _, _, legend, _ in legends}
    if len(set(keys)) == len(keys) and not any(
        legend in own for legend, _ in _collisions(figure, figure.canvas.get_renderer())
    ):
        return repairs
    entries, reason = _common_entries(legends)
    if entries is None:
        return [*repairs, f"Kept the panel legends: {reason}."]
    for legend in own:
        legend.set_visible(False)
    shared = _place_common(figure, entries, legends, spec.theme.font.tick_size)
    if shared is None:
        for legend in own:
            legend.set_visible(True)
        return [*repairs, "Kept the panel legends: one for all has no free place."]
    for legend in own:
        legend.remove()
    shared._mudplot_entry_handles = [[h for h, _ in same] for same in entries]
    link_texts(shared, [same[0][0] for same in entries])
    return [*repairs, "Moved colliding/repeated legends to one outside legend."]


def record(figure, spec, policy, repairs):
    """Attach the measured result of a sizing policy to its finished figure."""
    report = assess(figure, spec)
    figure.mudplot_quality = {**report.to_dict(), "policy": policy, "repairs": repairs}
