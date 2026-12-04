"""Foreground-only character previews of the native Matplotlib figure."""

from __future__ import annotations

import os
import unicodedata
from collections import Counter

import numpy as np
from matplotlib.backends.backend_agg import RendererAgg
from matplotlib.cbook import strip_math
from matplotlib.colors import to_hex, to_rgba
from matplotlib.transforms import Bbox, BboxTransform
from PIL import Image

from ._render import _unique_legend_handles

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


def _rows(bits, inks, marks):
    for y, row in enumerate(bits):
        parts = []
        previous = -1
        spaces = 0
        for x, byte in enumerate(row):
            mark = marks.get((y, x))
            if mark is not None:
                char, ink = mark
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
    return "\n".join(row.rstrip() for row in _rows(bits, inks, {})), {}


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
    offset = axis.get_offset_text()
    return sorted(ticks), clean(
        strip_math(offset.get_text())
    ) if offset.get_visible() else ""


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


def _series(ax):
    """Retain source handles, not a mapping keyed by possibly duplicate text."""
    lines = sorted(ax.lines, key=lambda line: line.get_zorder())
    if not lines or len(lines) > len(_KEYS):
        return None
    legend = ax.get_legend()
    labels = {}
    if legend is not None and legend.get_visible():
        raw, names = ax.get_legend_handles_labels()
        handles, _ = _unique_legend_handles(raw, names)
        texts = legend.get_texts()
        if (
            len(handles) != len(raw)
            or len(handles) != len(texts)
            or any(h not in lines for h in handles)
        ):
            return None
        labels = {h: t for h, t in zip(handles, texts, strict=True) if t.get_visible()}
    result = []
    for line in lines:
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
            # Marker-only, transparent or specially styled: keep the native raster.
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
        result.append(
            (
                line,
                labels.get(line),
                _MARKERS.get(marker, ""),
                int(to_hex(rgba)[1:], 16),
            )
        )
    return result


def _line_view(fig, spec, cols, rows, colour, clean):
    if len(spec.panels) != 1 or len(fig.axes) != 1 or fig.legends:
        return None
    ax = fig.axes[0]
    panel = spec.panels[0]
    if (
        ax.name != "rectilinear"
        or ax.child_axes
        or ax.texts
        or ax.collections
        or ax.patches
        or ax.images
        or ax.containers
        or ax.artists
        or not ax.get_visible()
        or not ax.axison
        or ax.bbox.width <= 0
        or ax.bbox.height <= 0
        or any(
            layer.type != "line" or layer.semantics is not None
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
    series = _series(ax)
    if not series:
        return None
    wide = os.environ.get("VTE_CJK_WIDTH") == "2"

    def width(text):
        return sum(
            0
            if unicodedata.combining(c)
            else 1 + (unicodedata.east_asian_width(c) in ("WFA" if wide else "WF"))
            for c in text
        )

    def frame(text):
        return text.translate(_NARROW) if wide else text

    xticks, xoffset = _ticks(ax, 0, clean)
    yticks, yoffset = _ticks(ax, 1, clean)
    left = max((width(text) for _, text in yticks), default=0)
    names = {t: clean(t.get_text()) for _, t, _, _ in series if t is not None}
    labels = Counter(names.values())
    direct = {
        s for s, count in labels.items() if count == 1 and 0 < width(s) < cols // 4
    }
    right = max((width(s) + 1 for s in direct), default=0)
    cols -= left + 2 + right
    rows -= 2 + bool(xoffset or yoffset)
    if cols < 8 or rows < 4:
        return None
    pw, ph = 2 * cols, 4 * rows
    target = Bbox.from_extents(0, 0, pw, ph)
    shrink = BboxTransform(ax.bbox, Bbox.from_extents(0.5, 0.5, pw - 0.5, ph - 0.5))
    dpi = max(48, fig.dpi * min(pw / ax.bbox.width, ph / ax.bbox.height))
    canvas = RendererAgg(pw, ph, dpi)
    bits = np.zeros((rows, cols), np.uint8)
    owner = np.full(bits.shape, -1, dtype=np.int16)
    reserved = {g for _, _, g, _ in series if g}
    spare = (g for g in _KEYS if g not in reserved)
    used = set()
    markers = {}
    tails = {}
    keys = {}
    styles = []
    for i, (line, text, native, ink) in enumerate(series):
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
        canvas.clear()
        gc = canvas.new_gc()
        gc.set_clip_rectangle(target)
        gc.set_foreground(to_rgba(line.get_color()), isRGBA=True)
        gc.set_linewidth(line.get_linewidth())
        gc.set_capstyle(
            line.get_dash_capstyle() if line.is_dashed() else line.get_solid_capstyle()
        )
        gc.set_joinstyle(
            line.get_dash_joinstyle()
            if line.is_dashed()
            else line.get_solid_joinstyle()
        )
        # Matplotlib exposes only a style name publicly; use its resolved dash lengths.
        gc.set_dashes(*line._dash_pattern)
        trans = line.get_transform()
        path = trans.transform_path_non_affine(line.get_path())
        canvas.draw_path(gc, path, trans.get_affine() + shrink)
        gc.restore()
        brush = _pack(np.asarray(canvas.buffer_rgba())[:, :, 3] >= 24)
        hit = brush != 0
        owner[hit] = np.where(owner[hit] == -1, i, -2)
        bits |= brush
        points = line.get_xydata()  # observations, not interpolated step vertices
        indices = np.linspace(0, len(points) - 1, min(5, len(points)), dtype=int)
        for j, (x, y) in zip(
            indices, (trans + shrink).transform(points[indices]), strict=True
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
                old = markers.setdefault(pos, i)
                if old != i:
                    markers[pos] = -2
            if (
                j == len(points) - 1
                and text is not None
                and names[text] in direct
                and pos[1] >= 0.8 * (cols - 1)
            ):
                tails.setdefault(pos[0], []).append((i, pos, text, ink))
    fancy = {
        pos: styles[i] for pos, i in markers.items() if i >= 0 and owner[pos] in (-1, i)
    }
    palette = np.array([ink for _, ink in styles] + [-1, -1]) if colour else None
    inks = None if palette is None else palette[owner]
    ticks = {rows - 1 - _cell(0.5 + f * (ph - 1), 4): text for f, text in yticks}
    output = []
    for y, run in enumerate(_rows(bits, inks, fancy)):
        tick = ticks.get(y, "")
        prefix = " " * (left - width(tick)) + tick + " " + frame("┤" if tick else "│")
        end = ""
        if len(tails.get(y, ())) == 1:
            i, pos, text, ink = tails[y][0]
            beyond = owner[y, pos[1] + 1 :]
            if (
                owner[pos] in (-1, i)
                and markers.get(pos, i) == i
                and not np.any((beyond != -1) & (beyond != i))
            ):
                end = " " + _paint(names[text], ink)
        output.append((prefix + run + end).rstrip())
    ruler, tick_labels = _x_axis(xticks, cols, width)
    output.append(" " * (left + 1) + frame("└" + ruler))
    if tick_labels:
        output.append(" " * (left + 2) + tick_labels)
    if xoffset or yoffset:
        output.append(
            " | ".join(
                f"{axis} offset: {s}"
                for axis, s in (("x", xoffset), ("y", yoffset))
                if s
            )
        )
    return "\n".join(output), keys


def figure_ink(fig, spec, columns, rows, *, colour, clean):
    """Return terminal art and keyed legend texts without changing any source artist."""
    structured = _line_view(fig, spec, columns, rows, colour, clean)
    return structured if structured is not None else _raster(fig, columns, rows, colour)
