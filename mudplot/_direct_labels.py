"""Names written beside their curves instead of in a legend.

A label may only use free paper. The panel is drawn once more into a private canvas
without its grid, so markers, bands, error bars and text all count as what they
are: ink. Distances between a label and the curves come from the same pictures.

Where the curves leave no room, the names stand right of the frame, each level with
the end of its curve. Otherwise the panel gets an ordinary legend.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass, replace
from typing import Any

import numpy as np

from ._ink import paper
from ._layout_render import native_axes
from ._legend_place import draw_ordinary, wants_direct

_GAP_PT = 1.5  # between a label and its own line
_INSET_PT = 3.0  # between a label and the frame
_CONTRAST = 4.5
_CURVES = {"line", "lineplot", "errorbar"}
_UNJOINED = ("None", "none", "", " ")
_PER_CURVE = 24  # candidates kept for one curve and one side
_TRIES = 4000
_MARGIN_PT = 4.0  # between the frame and the names right of it
# Names right of the frame may take this share of the panel's width, and their curves
# have to end this close to the frame.
_MARGIN_SHARE = 1 / 3
_END_SHARE = 0.12


@dataclass
class _Label:
    """A text and where it may go; boxes are ``x0, y0`` in pixels."""

    text: str
    line: Any
    size: tuple[float, float]
    handle: Any = None  # the legend entry that the name replaces
    at: tuple[float, float] = (0.0, 0.0)


def decide(fig, spec, axes) -> bool:
    """Choose a margin for names or a legend where curves leave no room for names.

    Runs on a settled layout and draws no labels inside the axes. True if the layout
    has to answer to what was added.
    """
    changed = False
    for index, ax in enumerate(axes):
        if _is_direct(ax, spec, spec.panels[index]) and _solve(fig, ax)[1] is None:
            if not _open_margin(fig, ax):
                _fall_back(fig, ax, spec.panels[index], index, move=True)
            changed = True
    return changed


def place(fig, spec, axes) -> bool:
    """Write the direct labels against the final layout; True if any was drawn."""
    changed = False
    for index, ax in enumerate(axes):
        panel = spec.panels[index]
        direct = _is_direct(ax, spec, panel)
        if not direct and not hasattr(ax, "_mudplot_line_labels"):
            continue
        beside = ax.__dict__.get("_mudplot_margin_names")
        references, names = _solve(fig, ax, curves=direct and beside is None)
        if beside is not None:
            fits = _align_margin(fig, ax, beside)
            for text, _, handle in beside:
                _register(text, handle) if fits else text.remove()
        if direct and not (names if beside is None else fits):
            _fall_back(fig, ax, panel, index)
            fig.canvas.draw()  # "best" finds its place while drawing.
            references, _ = _solve(fig, ax, curves=False)
        for label in names or ():
            _write(ax, label, "direct-label")
        for label in references:
            _write(ax, label, "line-label")
        for _, layer, _ in _missing(ax, references):
            warnings.warn(
                f"panel {index}: no free place for the label {layer.label!r} of a "
                f"{layer.type}, so it is not drawn; choose another label_at or "
                "remove label_at to list it in the legend.",
                UserWarning,
                stacklevel=4,
            )
        changed = True
    return changed


def _is_direct(ax, spec, panel) -> bool:
    return (
        wants_direct(panel.legend)
        and spec.shared_legend is None
        and bool(ax._mudplot_legend_entries.handles)
        and not ax.__dict__.get("_mudplot_direct_refused", False)
    )


def _fall_back(fig, ax, panel, index: int, *, move=False) -> None:
    """An ordinary legend; ``move`` puts it above the axes rather than over data.

    Only a layout that can still answer has room for it there.
    """
    from ._render import _LINT_TRACE

    ax._mudplot_direct_refused = True
    picture, entries = _Picture(fig, ax) if move else None, ax._mudplot_legend_entries
    legend = draw_ordinary(ax, _twin(ax), entries, panel.legend)
    if picture and picture.covers(legend.get_window_extent(picture.renderer)):
        legend.remove()
        if (trace := _LINT_TRACE.get()) is not None:
            trace.legends.pop()
        above = replace(panel.legend, location="outside top")
        draw_ordinary(ax, _twin(ax), entries, above)
    warnings.warn(
        f"panel {index}: the names do not fit beside their curves, so an "
        'ordinary legend is drawn instead of location="direct".',
        UserWarning,
        stacklevel=5,
    )


def _twin(ax) -> Any:
    return getattr(ax, "_mudplot_secondary_axis", None)


def _missing(ax, references):
    drawn = {id(label.line) for label in references}
    return [
        item
        for item in getattr(ax, "_mudplot_line_labels", ())
        if id(item[0]) not in drawn
    ]


def _open_margin(fig, ax) -> bool:
    """Write the names right of the frame, if every curve ends there."""
    from ._panel_tags import decorated_box

    handles = _curve_handles(ax)
    if (
        handles is None
        or ax.name != "rectilinear"
        or _twin(ax) is not None
        or any(ax in other.child_axes for other in native_axes(fig))
    ):
        return False
    box = decorated_box(ax, fig.canvas.get_renderer(), beside=True)
    if box.x1 - ax.bbox.x1 > _MARGIN_PT * fig.dpi / 72:  # Something stands there.
        return False
    names = []
    labels = ax._mudplot_legend_entries.labels
    for (handle, line), name in zip(handles, labels, strict=True):
        text = ax.text(
            1,
            0,
            name,
            fontsize=_font_size(),
            color=readable(line.get_color(), paper(fig)),
            ha="left",
            va="center",
        )
        text._mudplot_generated = "direct-label"
        names.append((text, line, handle))
    widest = max(text.get_window_extent().width for text, *_ in names)
    if widest <= _MARGIN_SHARE * ax.bbox.width and _align_margin(fig, ax, names):
        ax._mudplot_margin_names = names
        return True
    for text, *_ in names:
        text.remove()
    return False


def _align_margin(fig, ax, names) -> bool:
    """Put each name level with the end of its curve; False if it cannot be."""
    from ._panel_tags import set_offset

    picture, frame = _Picture(fig, ax), ax.bbox
    levels: list[Any] = []
    for _, line, _ in names:
        end = picture.trace(line)
        if not len(end.columns):
            return False
        column = end.columns[-1]
        if frame.x1 - (end.x0 + column) > _END_SHARE * frame.width:
            return False
        levels.append((end.low[column] + end.high[column]) / 2)
    # Curves that end together could not tell whose name is the upper one.
    stroke = max(line.get_linewidth() for _, line, _ in names) * picture.scale
    if np.min(np.diff(np.sort(levels)), initial=np.inf) < stroke:
        return False
    height = max(text.get_window_extent().height for text, *_ in names)
    places = _spread(levels, 1.1 * height, frame.y0 + height / 2, frame.y1 - height / 2)
    if places is None or np.abs(places - levels).max() > height:
        return False
    for (text, *_), y in zip(names, places, strict=True):
        set_offset(
            text, ax, _MARGIN_PT * picture.scale, y - frame.y0, text.set_transform
        )
    return True


def _spread(levels, pitch: float, low: float, high: float):
    """The nearest places that keep the order, ``pitch`` and the range, or ``None``."""
    count = len(levels)
    if (count - 1) * pitch > high - low:
        return None
    order = np.argsort(levels, kind="stable")
    steps = pitch * np.arange(count)
    # Least squares under a minimum distance: pool neighbours that are too close.
    pools: list[list[float]] = []
    for value in np.asarray(levels)[order] - steps:
        pools.append([value, 1])
        while len(pools) > 1 and pools[-2][0] > pools[-1][0]:
            (a, m), (b, n) = pools[-2:]
            pools[-2:] = [[(a * m + b * n) / (m + n), m + n]]
    spread = np.repeat([value for value, _ in pools], [int(n) for _, n in pools])
    places = np.empty(count)
    places[order] = np.clip(spread, low, high - steps[-1]) + steps
    return places


def _write(ax, label: _Label, kind: str) -> None:
    x, y = ax.transAxes.inverted().transform(label.at)
    text = ax.text(
        x,
        y,
        label.text,
        transform=ax.transAxes,
        fontsize=_font_size(),
        color=readable(label.line.get_color(), paper(ax)),
        ha="left",
        va="bottom",
    )
    text.set_in_layout(False)
    text._mudplot_generated = kind
    _register(text, label.line if label.handle is None else label.handle)


def _register(text, handle) -> None:
    """Link a written name like a legend entry, and tell the checks about it."""
    from ._legend_place import link_text
    from ._render import _LINT_TRACE

    link_text(text, handle)
    if (trace := _LINT_TRACE.get()) is not None:
        trace.direct.append((text, handle))


def _font_size():
    import matplotlib.pyplot as plt

    return plt.rcParams["legend.fontsize"]


def readable(color, paper) -> tuple[float, float, float]:
    """``color``, darker (or lighter on dark paper) until text in it is legible."""
    from matplotlib.colors import to_rgb

    from .color.convert import linear_to_srgb, srgb_to_linear

    weights = np.array([0.2126, 0.7152, 0.0722])
    rgb = np.asarray(to_rgb(color))
    linear = srgb_to_linear(rgb)
    ink, ground = float(linear @ weights), float(srgb_to_linear(paper) @ weights)
    light, dark = max(ink, ground), min(ink, ground)
    if (light + 0.05) / (dark + 0.05) >= _CONTRAST:
        return tuple(rgb)
    # A hair beyond the limit, so rounding to 8 bits cannot undercut it.
    limit = _CONTRAST * 1.02
    target = (ground + 0.05) / limit - 0.05
    if target >= 0:
        linear = linear * (target / ink) if ink > target else linear
    else:
        target = min(1.0, (ground + 0.05) * limit - 0.05)
        linear = linear + (1 - linear) * (target - ink) / (1 - ink)
    return tuple(np.clip(linear_to_srgb(linear), 0, 1))


class _Picture:
    """Pixels of one panel, with row 0 at the bottom of the canvas."""

    def __init__(self, fig, ax):
        from matplotlib.backends.backend_agg import RendererAgg

        self.fig, self.ax = fig, ax
        self.scale = fig.dpi / 72
        self.axes = [ax] if _twin(ax) is None else [ax, _twin(ax)]
        self.renderer = fig.canvas.get_renderer()
        self.canvas = RendererAgg(int(fig.bbox.width), int(fig.bbox.height), fig.dpi)
        self.ink = self._obstacles()
        self._count()

    def _pixels(self):
        return np.asarray(self.canvas.buffer_rgba())[::-1, :, 3] > 12

    def _obstacles(self):
        from matplotlib.axes import Axes
        from matplotlib.axis import Axis
        from matplotlib.legend import Legend
        from matplotlib.text import Text
        from matplotlib.transforms import Bbox

        texts, boxes = [], []
        for axes in self.axes:
            for artist in axes.get_children():
                if artist is axes.patch or not artist.get_visible():
                    continue
                if isinstance(artist, Axes):
                    boxes.append(artist.get_tightbbox(self.renderer))
                elif isinstance(artist, Legend):
                    boxes.append(artist.get_window_extent(self.renderer))
                elif isinstance(artist, Axis):
                    texts += [artist.label, artist.get_offset_text()]
                    self._draw_ticks(artist, texts)
                elif isinstance(artist, Text):
                    texts.append(artist)
                    if getattr(artist, "arrow_patch", None) is not None:
                        artist.draw(self.canvas)
                else:
                    artist.draw(self.canvas)
        family = set(self.axes)
        self.inset = False
        for other in native_axes(self.fig):
            if self.ax in other.child_axes:
                self.inset = True
            elif other not in family and other not in self.ax.child_axes:
                boxes.append(other.get_tightbbox(self.renderer))
        boxes += [
            legend.get_window_extent(self.renderer) for legend in self.fig.legends
        ]
        if self.inset:  # The parent surrounds an inset; its marks lie underneath.
            boxes = [
                box for box in boxes if box is not None and not _holds(box, self.ax)
            ]
        # The box of a text, not its glyphs, and a space on either side: a name next
        # to a number or between two words would read as one with them.
        for text in (*texts, *self.fig.texts):
            if text.get_visible() and text.get_text():
                box = Text.get_window_extent(text, self.renderer)
                space = text.get_fontsize() / 2 * self.scale
                boxes.append(
                    Bbox.from_extents(box.x0 - space, box.y0, box.x1 + space, box.y1)
                )
        ink = self._pixels()
        for box in boxes:
            if box is not None and np.isfinite(box.extents).all():
                x0, y0, x1, y1 = np.clip(box.extents, 0, None)
                ink[int(y0) : int(np.ceil(y1)), int(x0) : int(np.ceil(x1))] = True
        return ink

    def _draw_ticks(self, axis, texts) -> None:
        low, high = sorted(axis.get_view_interval())
        for tick in (*axis.get_major_ticks(), *axis.get_minor_ticks()):
            if low <= tick.get_loc() <= high:
                texts += [tick.label1, tick.label2]
                for mark in (tick.tick1line, tick.tick2line):
                    mark.draw(self.canvas)

    def _count(self) -> None:
        rows, columns = self.ink.shape
        self.total = np.zeros((rows + 1, columns + 1), np.int32)
        np.cumsum(self.ink, axis=0, dtype=np.int32, out=self.total[1:, 1:])
        np.cumsum(self.total[1:, 1:], axis=1, out=self.total[1:, 1:])

    def cover(self, label: _Label) -> None:
        """Count a placed label as ink, with room for the space between words."""
        x, y = label.at
        margin = 2 * self.scale
        self.ink[
            max(0, int(y)) : int(np.ceil(y + label.size[1])),
            max(0, int(x - margin)) : int(np.ceil(x + label.size[0] + margin)),
        ] = True
        self._count()

    def free(self, x, y, size) -> np.ndarray:
        """Which lower left corners keep a box of ``size`` inside and off all ink."""
        inset = _INSET_PT * self.scale
        frame, canvas = self.ax.bbox, self.fig.bbox
        x, y = np.asarray(x, float), np.asarray(y, float)
        x1, y1 = x + size[0], y + size[1]
        beyond = x1 > frame.x1 - inset
        good = (
            (x >= frame.x0 + inset)
            & (y >= frame.y0 + inset)
            & (y1 <= frame.y1 - inset)
            & (~beyond | ((x1 <= canvas.x1 - inset / 2) & (not self.inset)))
        )
        rows, columns = self.ink.shape
        left = np.clip(np.floor(x).astype(int) - 1, 0, columns)
        right = np.clip(np.ceil(x1).astype(int) + 1, 0, columns)
        low = np.clip(np.floor(y).astype(int), 0, rows)
        high = np.clip(np.ceil(y1).astype(int), 0, rows)
        t = self.total
        covered = t[high, right] - t[low, right] - t[high, left] + t[low, left]
        return good & (covered == 0)

    def covers(self, box) -> bool:
        x0, y0, x1, y1 = np.clip(box.extents, 0, None)
        ink = self.ink[int(y0) : int(np.ceil(y1)), int(x0) : int(np.ceil(x1))]
        return bool(ink.any())

    def trace(self, *lines) -> _Trace:
        """The pixels of ``lines`` alone."""
        self.canvas.clear()
        for line in lines:
            line.draw(self.canvas)
        box = self.ax.bbox
        x0, y0 = max(0, int(box.x0)), max(0, int(box.y0))
        ink = self._pixels()[y0 : int(np.ceil(box.y1)), x0 : int(np.ceil(box.x1))]
        return _Trace(ink, x0, y0, max(1, round(self.scale)))


def _holds(box, ax) -> bool:
    return (
        box.x0 <= ax.bbox.x0
        and box.y0 <= ax.bbox.y0
        and box.x1 >= ax.bbox.x1
        and box.y1 >= ax.bbox.y1
    )


class _Trace:
    """Where one curve runs: its extent per pixel column and its cells of a point."""

    def __init__(self, ink, x0: int, y0: int, cell: int):
        self.columns = np.flatnonzero(ink.any(axis=0))
        self.x0 = x0
        self.low = np.full(ink.shape[1], np.inf)
        self.high = np.full(ink.shape[1], -np.inf)
        used = ink[:, self.columns]
        self.low[self.columns] = y0 + used.argmax(axis=0)
        self.high[self.columns] = y0 + ink.shape[0] - used[::-1].argmax(axis=0)
        rows, cols = (n // cell for n in ink.shape)
        blocks = ink[: rows * cell, : cols * cell].reshape(rows, cell, cols, cell)
        y, x = np.nonzero(blocks.any(axis=(1, 3)))
        cells = np.stack([x0 + (x + 0.5) * cell, y0 + (y + 0.5) * cell])
        self.cells = cells.astype(np.float32)

    def distance(self, x, y, size) -> np.ndarray:
        """Shortest distance from each box to the curve; infinite without one."""
        if not self.cells.size:
            return np.full(len(x), np.inf)
        cx, cy = self.cells
        x = np.asarray(x, np.float32)[:, None]
        y = np.asarray(y, np.float32)[:, None]
        size = np.asarray(size, np.float32)
        dx = np.maximum(np.maximum(x - cx, cx - x - size[0]), 0)
        dy = np.maximum(np.maximum(y - cy, cy - y - size[1]), 0)
        return np.sqrt((dx * dx + dy * dy).min(axis=1))


def _solve(fig, ax, *, curves: bool = True):
    """Places for the reference-line labels and for the curve names.

    The names are ``None`` if any of them has no clear place.
    """
    lines = getattr(ax, "_mudplot_line_labels", ())
    handles = _curve_handles(ax) if curves else []
    if handles is None and not lines:
        return [], None
    if ax.name != "rectilinear":
        return [], None
    picture = _Picture(fig, ax)
    references = []
    for line, layer, name in lines:
        label = _Label(name, line, _measure(picture, name))
        if _at_line(picture, label, layer):
            picture.cover(label)
            references.append(label)
    if not curves or handles is None:
        return references, None
    labels = ax._mudplot_legend_entries.labels
    names = [
        _Label(text, line, _measure(picture, text), handle)
        for (handle, line), text in zip(handles, labels, strict=True)
    ]
    return references, names if _beside_curves(picture, names) else None


def _curve_handles(ax):
    """Each entry with its curve, or ``None`` if an entry has no joined line."""
    from matplotlib.container import ErrorbarContainer
    from matplotlib.lines import Line2D

    drawn = {*ax.lines, *(() if _twin(ax) is None else _twin(ax).lines)}
    found = []
    for handle in ax._mudplot_legend_entries.handles:
        line, joined = handle, True
        if isinstance(handle, ErrorbarContainer):
            line = handle.lines[0]
            joined = line is not None and line.get_linestyle() not in _UNJOINED
        if (
            not joined
            or not isinstance(line, Line2D)
            or line not in drawn
            or getattr(handle, "_mudplot_layer_type", None) not in _CURVES
        ):
            return None
        found.append((handle, line))
    return found


def _measure(picture: _Picture, text: str) -> tuple[float, float]:
    from matplotlib.text import Text

    artist = Text(0, 0, text, fontsize=_font_size())
    artist.set_figure(picture.fig)
    box = artist.get_window_extent(picture.renderer)
    return box.width, box.height


def _at_line(picture: _Picture, label: _Label, layer) -> bool:
    """Above or right of the line at its named place, else the nearest free place."""
    line, (width, height) = label.line, label.size
    frame = picture.ax.bbox
    start = line.get_transform().transform(line.get_xydata()[0])
    gap = (_GAP_PT + line.get_linewidth() / 2) * picture.scale
    inset = (_INSET_PT + 1) * picture.scale
    across = layer.type == "hline"
    at = start[1] if across else start[0]
    edges = (frame.y0, frame.y1) if across else (frame.x0, frame.x1)
    if not edges[0] <= at <= edges[1]:
        return False
    low, high, size = (
        (frame.x0, frame.x1, width) if across else (frame.y0, frame.y1, height)
    )
    low, high = low + inset, high - inset - size
    if high < low:
        return False
    wanted = {"left": low, "bottom": low, "center": (low + high) / 2}.get(
        layer.label_at, high
    )
    along = np.append(np.arange(low, high, 2 * picture.scale), [wanted, high])
    along = along[np.argsort(np.abs(along - wanted), kind="stable")]
    sides = (at + gap, at - gap - (height if across else width))
    along, side = (grid.T.ravel() for grid in np.meshgrid(along, sides))
    x, y = (along, side) if across else (side, along)
    free = np.flatnonzero(picture.free(x, y, label.size))
    if not len(free):
        return False
    label.at = float(x[free[0]]), float(y[free[0]])
    return True


def _beside_curves(picture: _Picture, names: list[_Label]) -> bool:
    """Put every name beside its curve, on the same side if that is possible."""
    traces = [picture.trace(name.line) for name in names]
    others = _unnamed(picture, names)
    sides: dict[str, list] = {"end": [], "start": [], "above": [], "below": []}
    for index, name in enumerate(names):
        rest = [trace for i, trace in enumerate(traces) if i != index]
        if others is not None:
            rest.append(others)
        for side, found in sides.items():
            found.append(_candidates(picture, name, traces[index], rest, side))
    mixed = [
        sorted((c for side in found for c in side), key=lambda c: -c[0])[:_PER_CURVE]
        for found in zip(*sides.values(), strict=True)
    ]
    for choices in (*sides.values(), mixed):
        places = _assign(choices, [name.size for name in names], 2 * picture.scale)
        if places is not None:
            for name, place in zip(names, places, strict=True):
                name.at = place
            return True
    return False


def _unnamed(picture: _Picture, names):
    """Other lines of the panel that a name could be taken for."""
    from matplotlib.colors import to_hex

    named = {name.line for name in names}
    colors = {to_hex(name.line.get_color()) for name in names}
    lines = [
        line
        for axes in picture.axes
        for line in axes.lines
        if line not in named
        and line.get_linestyle() not in _UNJOINED
        and to_hex(line.get_color()) not in colors
    ]
    return picture.trace(*lines) if lines else None


def _candidates(picture: _Picture, name: _Label, own: _Trace, rest, side: str):
    """Clear places on one side as ``(score, x, y)``, the best first."""
    if not len(own.columns):
        return []
    width, height = name.size
    gap = _GAP_PT * picture.scale
    first, last = own.columns[0], own.columns[-1]
    if side in ("end", "start"):
        column = last if side == "end" else first
        y = (own.low[column] + own.high[column] - height) / 2
        y = y + height * np.array([0, 1, -1, 2, -2, 3, -3]) / 4
        x = own.x0 + (
            column + 1 + 2 * gap if side == "end" else column - 2 * gap - width
        )
        x = np.full(len(y), float(x))
        slant = np.abs(y - y[0])
    else:
        span = max(1, int(np.ceil(width)))
        # Beyond its ends the curve has no height; the label may overhang by half.
        padded = np.pad(
            own.high if side == "above" else -own.low, span, constant_values=-np.inf
        )
        step = max(1, round(4 * picture.scale))
        starts = np.arange(first + span // 2, last + span // 2 + 1, step)
        windows = np.lib.stride_tricks.sliding_window_view(padded, span)[starts]
        edge = windows.max(axis=1)
        reached = np.isfinite(windows)
        count = np.maximum(reached.sum(axis=1), 1)
        slant = edge - np.where(reached, windows, 0).sum(axis=1) / count
        slant *= span / count  # As if the curve went on under the whole name.
        known = np.isfinite(edge)
        x = own.x0 + starts[known].astype(float) - span
        edge, slant = edge[known], slant[known]
        # The curve's own band or error bar can be in the way: step over it.
        lifts = gap + np.arange(0, 2 * height, picture.scale)
        open_ = np.stack(
            [
                picture.free(
                    x,
                    edge + lift if side == "above" else -edge - lift - height,
                    name.size,
                )
                for lift in lifts
            ]
        )
        lift = lifts[open_.argmax(axis=0)]
        y = edge + lift if side == "above" else -edge - lift - height
        slant = slant + lift - gap
    keep = picture.free(x, y, name.size)
    x, y, slant = x[keep], y[keep], slant[keep]
    if not len(x):
        return []
    near = own.distance(x, y, name.size)
    middle = x + width / 2, y + height / 2
    to_own = own.distance(*middle, (0, 0))
    away = np.full(len(x), np.inf)
    to_other = np.full(len(x), np.inf)
    for trace in rest:
        away = np.minimum(away, trace.distance(x, y, name.size))
        to_other = np.minimum(to_other, trace.distance(*middle, (0, 0)))
    clear = (away >= np.maximum(2 * near, 4 * picture.scale)) & (
        to_other >= 1.25 * to_own
    )
    score = np.minimum(away, 1.5 * height) - 1.5 * slant
    # Of similar places take the one further right, where names form a column.
    score += 0.75 * height * (x - picture.ax.bbox.x0) / picture.ax.bbox.width
    order = np.flatnonzero(clear)
    order = order[np.argsort(-score[order], kind="stable")][:_PER_CURVE]
    return [(float(score[i]), float(x[i]), float(y[i])) for i in order]


def _assign(choices, sizes, margin: float):
    """One place per label without overlaps, or ``None``; scarce labels go first."""
    if not all(choices):
        return None
    order = sorted(range(len(choices)), key=lambda i: len(choices[i]))
    chosen: dict[int, tuple[float, float]] = {}
    tries = 0

    def collides(index, x, y):
        width, height = sizes[index]
        return any(
            x < a + sizes[i][0] + margin
            and a < x + width + margin
            and y < b + sizes[i][1]
            and b < y + height
            for i, (a, b) in chosen.items()
        )

    def search(depth):
        nonlocal tries
        if depth == len(order):
            return True
        index = order[depth]
        for _, x, y in choices[index]:
            tries += 1
            if tries > _TRIES:
                return False
            if not collides(index, x, y):
                chosen[index] = x, y
                if search(depth + 1):
                    return True
                del chosen[index]
        return False

    return [chosen[i] for i in range(len(choices))] if search(0) else None
