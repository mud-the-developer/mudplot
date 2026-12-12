"""Foreground-only character previews of the native Matplotlib figure."""

from __future__ import annotations

import re
from collections import Counter
from functools import cache

import numpy as np
from matplotlib.backends.backend_agg import RendererAgg
from matplotlib.cbook import strip_math
from matplotlib.collections import Collection, PathCollection
from matplotlib.colors import to_hex, to_rgba
from matplotlib.lines import Line2D
from matplotlib.markers import MarkerStyle
from matplotlib.ticker import ScalarFormatter
from matplotlib.transforms import Bbox, BboxTransform, IdentityTransform
from PIL import Image

from ._axis_render import _BoundedFormatter
from ._render import _unique_legend_handles
from ._terminal_cells import cell_width, wide_terminal

# Unicode Braille numbers the left column 1,2,3,7 and the right one 4,5,6,8.
_BITS = np.array([[1, 8], [2, 16], [4, 32], [64, 128]], dtype=np.uint8)
_MARKERS = dict(zip("os^Dvd<>+x*PX", "○□△◇▽◇◁▷+x*+x", strict=True))
_KEYS = "○□△◇▽◁▷+x*123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
# Terminals using the wide CJK convention need narrow controls and marker shapes.
_NARROW = str.maketrans("○□△◇▽◁▷│┤└─┬", "◦▫▵♢▿<>|++-+")


def _fg(rgb):
    return f"\x1b[38;2;{rgb >> 16};{rgb >> 8 & 255};{rgb & 255}m"


def _paint(text, rgb):
    return text if rgb < 0 else f"{_fg(rgb)}{text}\x1b[39m"


def _pack(dots):
    rows, cols = dots.shape
    return (dots.reshape(rows // 4, 4, cols // 2, 2) * _BITS[None, :, None, :]).sum(
        axis=(1, 3), dtype=np.uint8
    )


def _rows(bits, inks, marks=None, styles=()):
    for y, row in enumerate(bits):
        parts = []
        previous = -1
        spaces = 0
        for x, byte in enumerate(row):
            mark = -1 if marks is None else marks[y, x]
            if mark >= 0:
                char, ink = styles[mark]
            elif byte:
                char = chr(0x2800 + int(byte))
                ink = -1 if inks is None else int(inks[y, x])
            else:
                spaces += 1
                continue
            if spaces:
                parts.append(" " * spaces)
                spaces = 0
            if ink != previous:
                parts.append("\x1b[39m" if ink < 0 else _fg(ink))
                previous = ink
            parts.append(char)
        if previous >= 0:
            parts.append("\x1b[39m")
        if spaces:
            parts.append(" " * spaces)
        yield "".join(parts)


def _raster(fig, cols, rows, colour):
    """Keep the entire native scene, including bands, fields and extra axes."""
    image = Image.fromarray(np.asarray(fig.canvas.buffer_rgba()))
    rgba = np.asarray(image.resize((2 * cols, 4 * rows), Image.Resampling.BOX))
    rgb = rgba[:, :, :3].astype(np.int16)
    paper = np.rint(np.asarray(fig.get_facecolor()[:3]) * 255).astype(np.int16)
    strength = np.abs(rgb - paper).max(axis=2) * (rgba[:, :, 3] / np.float32(255))
    # Ordered shading distinguishes filled regions even without terminal colour.
    threshold = np.array([[2, 65], [145, 17], [6, 99], [204, 36]])
    dots = strength.reshape(rows, 4, cols, 2) > threshold[None, :, None, :]
    bits = _pack(dots.reshape(4 * rows, 2 * cols))
    inks = None
    if colour:
        strongest = strength.reshape(rows, 4, cols, 2).transpose(0, 2, 1, 3)
        index = strongest.reshape(rows, cols, 8).argmax(axis=2)
        y, x = np.ogrid[:rows, :cols]
        pixels = rgb[y * 4 + index // 2, x * 2 + index % 2].astype(np.int32)
        r, g, b = np.moveaxis(pixels, -1, 0)
        # Neutral decoration uses the terminal's own foreground on its own paper.
        inks = np.where((r == g) & (g == b), -1, (r << 16) | (g << 8) | b)
    return "\n".join(row.rstrip() for row in _rows(bits, inks)), {}


def _axis_note(axis, name, clean):
    offset_text = axis.get_offset_text()
    if not offset_text.get_visible():
        return ""
    text = offset_text.get_text()
    if not text:
        return ""
    formatter = axis.get_major_formatter()
    while type(formatter) is _BoundedFormatter:
        formatter = formatter.inner

    # Only ScalarFormatter uses these forms. EngFormatter subclasses it on
    # newer Matplotlib, but its prefixes may already be part of each label.
    if type(formatter) is ScalarFormatter:
        prefix = r"$\times\mathdefault{"
        if text.startswith(prefix):
            factor, _, offset = text[len(prefix) : -2].partition(r"}\mathdefault{")
            factor = strip_math(f"${factor}$")
            offset = strip_math(f"${offset}$")
        else:
            match = re.match(r"1e[+\u2212-]?[0-9]+(?=[+\u2212-]|$)", text)
            factor, offset = (match[0], text[match.end() :]) if match else ("", "")
        if factor:
            shift = f" {offset[0]} {offset[1:]}" if offset else ""
            return clean(f"{name} ticks: label * {factor}{shift}")
    return clean(f"{name} offset: {strip_math(text)}")


def _ticks(ax, dim, clean):
    axis = (ax.xaxis, ax.yaxis)[dim]
    to_fraction = (ax.get_xaxis_transform(), ax.get_yaxis_transform())[
        dim
    ] - ax.transAxes
    ticks = []
    for tick in axis.get_major_ticks():
        text = next(
            (t.get_text() for t in (tick.label1, tick.label2) if t.get_visible()), ""
        )
        if not text:
            continue
        v = tick.get_loc()
        f = to_fraction.transform((0, v) if dim else (v, 0))[dim]
        if -1e-10 <= f <= 1 + 1e-10:
            ticks.append((min(1.0, max(0.0, f)), clean(strip_math(text))))
    return sorted(ticks), _axis_note(axis, "xy"[dim], clean)


def _cell(dot, stride):
    # Ticks and observations share a cell at floating-point boundaries (sin(2*pi), 0).
    return int(dot + 1e-9) // stride


def _x_axis(ticks, cols, width):
    ruler = ["─"] * cols
    labels = []
    end = 0
    for fraction, text in ticks:
        col = _cell(0.5 + fraction * (2 * cols - 1), 2)
        size = width(text)
        start = max(0, min(cols - size, col - size // 2))
        if size > cols or (labels and start <= end):
            continue
        ruler[col] = "┬"
        labels.append(" " * (start - end) + text)
        end = start + size
    return "".join(ruler), "".join(labels)


def _line_style(ax, line):
    rgba = to_rgba(line.get_color(), line.get_alpha())
    if (
        not line.get_visible()
        or rgba[3] != 1
        or line.get_linewidth() <= 0
        or line.get_linestyle() in ("None", "none", "", " ")
        or line.get_markevery() is not None
        or line.get_path_effects()
        or line.get_transform() != ax.transData
        or line.get_gapcolor() is not None
    ):
        return None
    marker = line.get_marker() or ""
    if marker not in ("None", "none", "", " ") and (
        marker not in _MARKERS
        or line.get_markersize() <= 0
        or line.get_fillstyle() != "full"
        or to_rgba(line.get_markerfacecolor(), line.get_alpha()) != rgba
        or (
            line.get_markeredgewidth() > 0
            and to_rgba(line.get_markeredgecolor(), line.get_alpha()) != rgba
        )
    ):
        return None
    return _MARKERS.get(marker, ""), rgba


@cache
def _scatter_markers():
    result = []
    for marker, glyph in _MARKERS.items():
        style = MarkerStyle(marker)
        path = style.get_path().transformed(style.get_transform())
        result.append((path, glyph, style.is_filled()))
    return result


def _scatter_style(ax, artist):
    paths = artist.get_paths()
    sizes = artist.get_sizes()
    widths = artist.get_linewidths()
    clip = artist.get_clip_box()
    if (
        not artist.get_visible()
        or not artist.get_clip_on()
        or artist.get_clip_path() is not None
        or clip is None
        or not np.array_equal(clip.extents, ax.bbox.extents)
        or artist.get_offset_transform() != ax.transData
        or not isinstance(artist.get_transform(), IdentityTransform)
        or artist.get_array() is not None
        or artist.get_path_effects()
        or artist.get_hatch()
        or artist.get_agg_filter() is not None
        or artist.get_sketch_params() is not None
        or len(paths) != 1
        or not len(sizes)
        or not np.isfinite(sizes[0])
        or sizes[0] <= 0
        or (len(sizes) > 1 and not np.all(sizes == sizes[0]))
        or not len(widths)
        or not np.isfinite(widths[0])
        or widths[0] < 0
        or any(w != widths[0] for w in widths)
    ):
        return None
    faces = artist.get_facecolors()
    edges = artist.get_edgecolors()
    outlined = len(edges) > 0 and widths[0] > 0
    if outlined and any(dashes is not None for _, dashes in artist.get_linestyles()):
        return None
    path = paths[0]
    for standard, glyph, filled in _scatter_markers():
        if np.array_equal(path.vertices, standard.vertices) and np.array_equal(
            path.codes, standard.codes
        ):
            paints = faces if filled else edges
            if (
                not len(paints)
                or paints[0, 3] != 1
                or (len(paints) > 1 and not np.all(paints == paints[0]))
                or (filled and outlined and not np.all(edges == paints[0]))
                or (not filled and not outlined)
            ):
                return None
            return glyph, paints[0]
    return None


def _series(ax, kinds):
    """Retain source handles, not a mapping keyed by possibly duplicate text."""
    artists = sorted(
        (a for a in ax.get_children() if isinstance(a, (Line2D, Collection))),
        key=lambda a: a.get_zorder(),
    )
    if not artists or len(artists) > len(_KEYS):
        return None
    legend = ax.get_legend()
    labels = {}
    if legend is not None and legend.get_visible():
        raw, names = ax.get_legend_handles_labels()
        handles, names = _unique_legend_handles(raw, names)
        texts = legend.get_texts()
        if (
            len(handles) != len(raw)
            or names != [t.get_text() for t in texts]
            or any(h not in artists for h in handles)
        ):
            return None
        labels = {h: t for h, t in zip(handles, texts, strict=True) if t.get_visible()}
    result = []
    scatter_size = None
    for artist in artists:
        if isinstance(artist, Line2D) and "line" in kinds:
            style = _line_style(ax, artist)
        elif type(artist) is PathCollection and "scatter" in kinds:
            style = _scatter_style(ax, artist)
            if style is not None:
                size = artist.get_sizes()[0]
                if scatter_size is not None and size != scatter_size:
                    return None
                scatter_size = size
        else:
            return None
        if style is None:
            return None
        marker, rgba = style
        result.append((artist, labels.get(artist), marker, int(to_hex(rgba)[1:], 16)))
    return result


def _line_brush(line, canvas, target, shrink):
    canvas.clear()
    gc = canvas.new_gc()
    gc.set_clip_rectangle(target)
    gc.set_foreground(to_rgba(line.get_color()), isRGBA=True)
    gc.set_linewidth(line.get_linewidth())
    gc.set_capstyle(
        line.get_dash_capstyle() if line.is_dashed() else line.get_solid_capstyle()
    )
    gc.set_joinstyle(
        line.get_dash_joinstyle() if line.is_dashed() else line.get_solid_joinstyle()
    )
    # Matplotlib exposes only a style name publicly; use its resolved dash lengths.
    gc.set_dashes(*line._dash_pattern)
    trans = line.get_transform()
    path = trans.transform_path_non_affine(line.get_path())
    canvas.draw_path(gc, path, trans.get_affine() + shrink)
    gc.restore()
    return _pack(np.asarray(canvas.buffer_rgba())[:, :, 3] >= 24)


def _point_brush(offsets, transform, pw, ph):
    points = np.ma.getdata(offsets)
    valid = np.isfinite(points).all(axis=1)
    mask = np.ma.getmask(offsets)
    if mask is not np.ma.nomask:
        valid &= ~mask.any(axis=1)
    points = transform.transform(points if valid.all() else points[valid])
    eps = 1e-9
    x, y = points.T
    within = (x >= 0.5 - eps) & (x <= pw - 0.5 + eps)
    within &= (y >= 0.5 - eps) & (y <= ph - 0.5 + eps)
    # Same cell boundaries as the ticks; start dot rows at the top of the plot.
    x, y = ((points if within.all() else points[within]) + eps).astype(np.intp).T
    dots = np.zeros((ph, pw), dtype=bool)
    dots[ph - 1 - y, x] = True
    return _pack(dots)


def _mark_view(fig, spec, cols, rows, colour, clean):
    if len(spec.panels) != 1 or len(fig.axes) != 1 or fig.legends:
        return None
    ax = fig.axes[0]
    panel = spec.panels[0]
    kinds = {layer.type for layer in panel.layers}
    if (
        ax.name != "rectilinear"
        or ax.child_axes
        or ax.texts
        or ax.patches
        or ax.images
        or ax.containers
        or ax.artists
        or not ax.get_visible()
        or not ax.axison
        or ax.bbox.width <= 0
        or ax.bbox.height <= 0
        or not kinds <= {"line", "scatter"}
        or any(
            layer.semantics is not None
            or layer.raw_guide_id is not None
            or (
                layer.type == "scatter"
                and (
                    layer.c is not None or layer.transforms or layer.jitter is not None
                )
            )
            for layer in panel.layers
        )
        or any(g.get_visible() for g in (*ax.get_xgridlines(), *ax.get_ygridlines()))
        or any(
            t.gridline.get_visible() or (t.label1.get_visible() and t.label1.get_text())
            for axis in (ax.xaxis, ax.yaxis)
            for t in axis.get_minor_ticks()
        )
    ):
        return None
    series = _series(ax, kinds)
    if not series:
        return None
    wide = wide_terminal()

    def width(text):
        return cell_width(text, wide=wide)

    def frame(text):
        return text.translate(_NARROW) if wide else text

    xticks, xnote = _ticks(ax, 0, clean)
    yticks, ynote = _ticks(ax, 1, clean)
    left = max((width(text) for _, text in yticks), default=0)
    names = {t: clean(t.get_text()) for _, t, _, _ in series if t is not None}
    labels = Counter(names.values())
    direct = {
        names[t]
        for artist, t, _, _ in series
        if isinstance(artist, Line2D)
        and t is not None
        and labels[names[t]] == 1
        and 0 < width(names[t]) < cols // 4
    }
    right = max((width(s) + 1 for s in direct), default=0)
    cols -= left + 2 + right
    rows -= 2 + bool(xnote or ynote)
    if cols < 8 or rows < 4:
        return None
    pw, ph = 2 * cols, 4 * rows
    target = Bbox.from_extents(0, 0, pw, ph)
    shrink = BboxTransform(ax.bbox, Bbox.from_extents(0.5, 0.5, pw - 0.5, ph - 0.5))
    canvas = None
    if "line" in kinds:
        dpi = max(48, fig.dpi * min(pw / ax.bbox.width, ph / ax.bbox.height))
        canvas = RendererAgg(pw, ph, dpi)
    scatter = np.array(
        [isinstance(artist, PathCollection) for artist, _, _, _ in series]
        + [False, False]
    )
    has_scatter = scatter.any()
    visible_scatter = np.zeros(len(series), dtype=bool)
    points_transform = ax.transData + shrink
    bits = np.zeros((rows, cols), np.uint8)
    owner = np.full(bits.shape, -1, dtype=np.int16)
    reserved = {g for _, _, g, _ in series if g}
    spare = (g for g in _KEYS if g not in reserved)
    used = set()
    markers = np.full_like(owner, -1)
    tails = {}
    keys = {}
    styles = []
    for i, (artist, text, native, ink) in enumerate(series):
        ink = ink if colour else -1
        # Use unused source shapes first; duplicates get separate viewer-only keys.
        glyph = native
        if len(series) > 1 and (not glyph or glyph in used):
            glyph = next(spare)
        used.add(glyph)
        glyph = frame(glyph)
        styles.append((glyph, ink))
        if text is not None:
            keys[text] = _paint((glyph + " " if glyph else "") + names[text], ink)
        if isinstance(artist, PathCollection):
            brush = _point_brush(artist.get_offsets(), points_transform, pw, ph)
        else:
            assert canvas is not None
            brush = _line_brush(artist, canvas, target, shrink)
            if has_scatter and native:
                # A real line marker can occupy a gap in its dashed/clipped stroke.
                brush |= _point_brush(artist.get_xydata(), points_transform, pw, ph)
        hit = brush != 0
        owner[hit] = np.where(owner[hit] == -1, i, -2)
        bits |= brush
        if isinstance(artist, PathCollection):
            visible_scatter[i] = hit.any()
            continue
        points = artist.get_xydata()  # observations, not interpolated step vertices
        indices = np.linspace(0, len(points) - 1, min(5, len(points)), dtype=int)
        for j, (x, y) in zip(
            indices, points_transform.transform(points[indices]), strict=True
        ):
            if not (
                0.5 - 1e-9 <= x <= pw - 0.5 + 1e-9
                and 0.5 - 1e-9 <= y <= ph - 0.5 + 1e-9
            ):
                continue
            pos = rows - 1 - _cell(y, 4), _cell(x, 2)
            if not native and not hit[pos]:
                continue  # never invent an isolated observation on an unmarked path
            if glyph:
                markers[pos] = i if markers[pos] in (-1, i) else -2
            if (
                j == len(points) - 1
                and text is not None
                and names[text] in direct
                and pos[1] >= 0.8 * (cols - 1)
            ):
                tails.setdefault(pos[0], []).append((i, pos, text, ink))
    fancy = np.where((owner == -1) | (owner == markers), markers, -1)
    if has_scatter:
        solo = scatter[owner]
        ids = owner[solo]
        if np.any(visible_scatter & (np.bincount(ids, minlength=len(series)) == 0)):
            return None  # A neutral collision must not erase an entire scatter series.
        fancy[solo] = ids
    palette = np.array([ink for _, ink in styles] + [-1, -1]) if colour else None
    inks = None if palette is None else palette[owner]
    ticks = {rows - 1 - _cell(0.5 + f * (ph - 1), 4): text for f, text in yticks}
    output = []
    for y, run in enumerate(_rows(bits, inks, fancy, styles)):
        tick = ticks.get(y, "")
        prefix = " " * (left - width(tick)) + tick + " " + frame("┤" if tick else "│")
        end = ""
        if len(tails.get(y, ())) == 1:
            i, pos, text, ink = tails[y][0]
            beyond = owner[y, pos[1] + 1 :]
            if (
                owner[pos] in (-1, i)
                and markers[pos] in (-1, i)
                and not np.any((beyond != -1) & (beyond != i))
            ):
                end = " " + _paint(names[text], ink)
        output.append((prefix + run + end).rstrip())
    ruler, tick_labels = _x_axis(xticks, cols, width)
    output.append(" " * (left + 1) + frame("└" + ruler))
    if tick_labels:
        output.append(" " * (left + 2) + tick_labels)
    if xnote or ynote:
        output.append(" | ".join(note for note in (xnote, ynote) if note))
    return "\n".join(output), keys


def figure_ink(fig, spec, columns, rows, *, colour, clean):
    """Return terminal art and keyed legend texts without changing any source artist."""
    structured = _mark_view(fig, spec, columns, rows, colour, clean)
    return structured if structured is not None else _raster(fig, columns, rows, colour)
