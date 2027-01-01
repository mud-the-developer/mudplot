"""Numbers written at supplied marks, with the room they need.

A bar carries its label just beyond its end or error cap, a stacked segment in its
middle, a point beside its marker. Only automatic limits grow. Where the author
fixed the limits, a label without room moves inside its bar.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass, field
from typing import Any

from ._ink import paper, text_on
from ._layout_render import native_axes
from ._value_format import MINUS, format_value

GAP = 3.0  # points between a mark and its label


@dataclass
class _Mark:
    text: Any
    at: float  # coordinate on the position axis
    value: float  # the written number's own coordinate
    low: float  # its error range, equal to ``value`` without one
    high: float
    up: bool  # the label lies on the increasing side
    bar: Any = None  # the patch a label may move into

    @property
    def end(self) -> float:
        return self.high if self.up else self.low


@dataclass
class _Labels:
    """Labels of one layer. ``place`` is ``end``, ``centre`` or ``point``."""

    place: str
    horizontal: bool
    gap: float
    piled: bool = False  # other layers may continue these bars
    marks: list[_Mark] = field(default_factory=list)


def label_size():
    """Supplied numbers are written like the axis numbers."""
    import matplotlib.pyplot as plt

    return plt.rcParams["xtick.labelsize"]


def texts(layer, values) -> list[str | None]:
    """Written numbers of one layer; missing values stay without a label."""
    import matplotlib.pyplot as plt

    unicode_minus = (
        plt.rcParams["axes.unicode_minus"] and not plt.rcParams["text.usetex"]
    )
    minus = MINUS if unicode_minus else "-"
    return [
        None
        if value is None or value != value
        else format_value(value, layer.label_format, minus=minus)
        for value in values
    ]


def _add(ax, labels: _Labels, words, rows, size) -> None:
    for word, row in zip(words, rows, strict=True):
        mark = _Mark(None, *row)
        if word is None or mark.at != mark.at or mark.end != mark.end:
            continue
        point = (mark.end, mark.at) if labels.horizontal else (mark.at, mark.end)
        style = {"ha": "center", "va": "center", "fontsize": size}
        if labels.place == "centre":
            text = ax.annotate(word, point, **style)
        else:
            text = ax.annotate(
                word, point, xytext=(0, 0), textcoords="offset points", **style
            )
        mark.text = text
        # It lies inside the axes; the limits make the room, not the layout.
        text.set_in_layout(False)
        text._mudplot_generated = "value-label"
        if labels.place != "centre":
            _put(mark, labels, 1 if mark.up else -1)
        labels.marks.append(mark)
    if labels.marks:
        ax.__dict__.setdefault("_mudplot_value_labels", []).append(labels)


def label_bars(
    ax,
    bars,
    words,
    centers,
    values,
    ups,
    *,
    lows=None,
    highs=None,
    horizontal=False,
    stacked=False,
    piled=False,
    gap=GAP,
    size=None,
) -> None:
    """Write one text per bar; ``None`` leaves a bar without one.

    ``lows``/``highs`` are the ends of its error bar. ``stacked`` centres the text
    in the segment, ``piled`` does so if another layer's bar goes on from this one.
    """
    lows = values if lows is None else lows
    highs = values if highs is None else highs
    labels = _Labels("centre" if stacked else "end", horizontal, gap, piled)
    _add(
        ax,
        labels,
        words,
        zip(centers, values, lows, highs, ups, bars, strict=True),
        size,
    )


def label_points(
    ax, words, at, values, lows, highs, *, radius, horizontal=False, size=None
) -> None:
    """Write one text per point, beyond its error range."""
    rows = zip(at, values, lows, highs, [True] * len(at), strict=True)
    _add(ax, _Labels("point", horizontal, GAP + radius), words, rows, size)


def _put(mark: _Mark, labels: _Labels, side: int, *, inside=False) -> None:
    """Hang the text on its anchor: ``side`` is +1 up/right, -1 down/left."""
    direction = -side if inside else side
    offset = direction * labels.gap
    if labels.horizontal:
        mark.text.set_position((offset, 0))
        mark.text.set_ha("left" if direction > 0 else "right")
        mark.text.set_va("center")
    else:
        mark.text.set_position((0, offset))
        mark.text.set_ha("center")
        mark.text.set_va("bottom" if direction > 0 else "top")


def _extent(mark: _Mark, renderer, horizontal: bool) -> float:
    box = mark.text.get_window_extent(renderer)
    return box.width if horizontal else box.height


def _crowded(marks, renderer, gap: float) -> bool:
    """Whether upright labels touch each other or a neighbouring bar."""
    import numpy as np

    texts = np.array([m.text.get_window_extent(renderer).extents for m in marks])
    bars = np.array([m.bar.get_window_extent(renderer).extents for m in marks])

    def near(a, b):
        return (
            np.minimum.outer(a[:, 2], b[:, 2]) - np.maximum.outer(a[:, 0], b[:, 0])
            > -gap
        ) & (
            np.minimum.outer(a[:, 3], b[:, 3]) - np.maximum.outer(a[:, 1], b[:, 1])
            > -gap
        )

    others = ~np.eye(len(marks), dtype=bool)
    return bool(((near(texts, texts) | near(texts, bars)) & others).any())


def _grow(ax, name: str, needs) -> bool:
    """Widen one automatic axis so that each ``(value, side, pixels)`` has room."""
    import numpy as np

    axis = getattr(ax, name + "axis")
    size = ax.bbox.height if name == "y" else ax.bbox.width
    limits = getattr(ax, f"get_{name}lim")()
    scale = axis.get_transform()
    first, last = old = scale.transform(np.asarray(limits, dtype=float))
    values = scale.transform(np.array([value for value, _, _ in needs], dtype=float))
    # Each side moves the other's scale, so two rounds settle both.
    for _ in range(2):
        for side in (1, -1):
            fixed, free = (first, last) if side > 0 else (last, first)
            for value, (_, own, pixels) in zip(values, needs, strict=True):
                # Beyond half the axis the label is the problem, not the limit.
                if own != side or not np.isfinite(value) or pixels > size / 2:
                    continue
                reach = fixed + (value - fixed) * size / (size - pixels)
                if (reach - free) * (last - first) * side > 0:
                    free = reach
            first, last = (fixed, free) if side > 0 else (free, fixed)
    new = np.array([first, last])
    if np.abs(new - old).max() * size <= 0.5 * abs(old[1] - old[0]):
        return False
    # auto=None keeps the axis automatic, so shared panels can still grow it.
    getattr(ax, f"set_{name}lim")(*scale.inverted().transform(new), auto=None)
    return True


def _clear_ranges(ax, groups) -> None:
    """Bar labels also clear the error bars that another layer draws on them."""
    from matplotlib.container import ErrorbarContainer

    ranges = [c for c in ax.containers if isinstance(c, ErrorbarContainer)]
    if not ranges:
        return
    marks: dict[tuple[bool, float], list[_Mark]] = {}
    for labels in groups:
        for mark in labels.marks if labels.place == "end" else ():
            marks.setdefault((labels.horizontal, round(mark.at, 9)), []).append(mark)
    for container in ranges:
        for lines in container.lines[2]:
            for path in lines.get_segments() if marks else ():
                (x0, y0), (x1, y1) = path[0], path[-1]
                horizontal = bool(y0 == y1)
                at, *ends = (y0, x0, x1) if horizontal else (x0, y0, y1)
                for mark in marks.get((horizontal, round(float(at), 9)), ()):
                    mark.low = min(mark.low, *ends)
                    mark.high = max(mark.high, *ends)


def _stacked(ax, labels: _Labels) -> bool:
    """Whether another bar goes on where one of these bars starts or ends."""
    import numpy as np
    from matplotlib.container import BarContainer

    def spans(bars):
        rows = [(b.get_x(), b.get_width(), b.get_y(), b.get_height()) for b in bars]
        x, width, y, height = np.array(rows).T
        across, along = (x, x + width), (y, y + height)
        return (*along, *across) if labels.horizontal else (*across, *along)

    bars = [
        bar
        for container in ax.containers
        if isinstance(container, BarContainer)
        and (container.orientation == "horizontal") is labels.horizontal
        for bar in container.patches
    ]
    left, right, base, end = spans([mark.bar for mark in labels.marks])
    lefts, rights, bases, ends = spans(bars)
    shared = np.minimum.outer(right, rights) - np.maximum.outer(left, lefts)
    way = np.sign(end - base)

    def meet(a, b):
        gap = np.abs(np.subtract.outer(a, b))
        return gap <= 1e-9 * np.maximum.outer(np.abs(a), np.abs(b))

    return bool(
        (
            (2 * shared > np.minimum.outer(right - left, rights - lefts))
            & (np.multiply.outer(way, np.sign(ends - bases)) > 0)
            & (meet(end, bases) | meet(base, ends))
        ).any()
    )


def _join_stacks(ax, groups) -> None:
    """Numbers of bars that layers pile up go inside, as in a stack of groups."""
    if ax.__dict__.setdefault("_mudplot_stacks_joined", False):
        return
    ax._mudplot_stacks_joined = True
    for labels in groups:
        if labels.piled and _stacked(ax, labels):
            labels.place = "centre"
            for mark in labels.marks:
                mark.text.set(anncoords="data", ha="center", va="center")


def _frame_room(ax, name: str, high: bool) -> float:
    """Points between a number and the edge, more where a frame has inward ticks."""
    import matplotlib.pyplot as plt

    side = (("left", "right") if name == "x" else ("bottom", "top"))[high]
    spine = ax.spines.get(side)
    if spine is None or not spine.get_visible():
        return 1.0
    rc: Any = plt.rcParams
    ticks = "ytick" if name == "x" else "xtick"
    inward = rc[f"{ticks}.{side}"] and rc[f"{ticks}.direction"] != "out"
    size = rc[f"{ticks}.major.size"] if inward else 0
    return 2.0 + spine.get_linewidth() / 2 + size


def _fit_axes(ax, groups, renderer) -> bool:
    changed = False
    _join_stacks(ax, groups)
    _clear_ranges(ax, groups)
    pixel = ax.figure.dpi / 72
    upright = [
        mark
        for labels in groups
        if labels.place == "end" and not labels.horizontal
        for mark in labels.marks
    ]
    if (
        len(upright) > 1
        and not upright[0].text.get_rotation()
        and _crowded(upright, renderer, pixel)
    ):
        for mark in upright:
            mark.text.set_rotation(90)
        changed = True
    for name in ("x", "y"):
        ends = [
            (labels, mark)
            for labels in groups
            if labels.place != "centre" and labels.horizontal == (name == "x")
            for mark in labels.marks
        ]
        if not ends:
            continue
        flip = -1 if getattr(ax, name + "axis").get_inverted() else 1
        room = [_frame_room(ax, name, high) for high in (False, True)]
        needs = [
            (
                mark.end,
                side := flip if mark.up else -flip,
                _extent(mark, renderer, name == "x")
                + (labels.gap + room[side > 0]) * pixel,
            )
            for labels, mark in ends
        ]
        automatic = getattr(ax, f"get_autoscale{name}_on")()
        if automatic and _grow(ax, name, needs):
            changed = True
        for (labels, mark), (value, side, pixels) in zip(ends, needs, strict=True):
            if labels.place == "end":
                _put_bar_label(ax, name, labels, mark, value, side, pixels)
    return changed


def _put_bar_label(ax, name, labels, mark, value, side, pixels) -> None:
    """Beyond the bar if the axes still have room there, else inside it."""
    along = 0 if name == "x" else 1

    def point(v):
        return (v, mark.at) if along == 0 else (mark.at, v)

    def pixel(v):
        return ax.transData.transform(point(v))[along]

    low, high = ax.bbox.intervalx if along == 0 else ax.bbox.intervaly
    end = pixel(value)
    if (high - end if side > 0 else end - low) >= pixels - 1:
        mark.text.xy = point(value)
        _put(mark, labels, side)
        return
    box = mark.bar.get_window_extent()
    start, stop = box.intervalx if along == 0 else box.intervaly
    start, stop = max(start, low), min(stop, high)
    if mark.low != mark.high:
        # An error bar crosses the far half of the bar: stay below its near end.
        near = pixel(mark.low if mark.up else mark.high)
        start, stop = (start, min(stop, near)) if side > 0 else (max(start, near), stop)
    if stop - start < pixels:
        return  # Neither place has room; checks report the clipped label.
    anchor = ax.transData.transform(point(value))
    anchor[along] = stop if side > 0 else start
    mark.text.xy = tuple(ax.transData.inverted().transform(anchor))
    _put(mark, labels, side, inside=True)
    mark.text.set_color(text_on(mark.bar.get_facecolor(), paper(ax)))
    _clear_hatch(mark)


def _clear_hatch(mark: _Mark) -> None:
    """A patch of plain fill keeps the digits off the hatch lines."""
    if mark.bar.get_hatch():
        mark.text.set_bbox(
            {"facecolor": mark.bar.get_facecolor(), "edgecolor": "none", "pad": 0.8}
        )


def fit(fig) -> bool:
    """Grow automatic value axes until every label fits; True if anything changed."""
    renderer = None
    changed = False
    for ax in native_axes(fig):
        groups = ax.__dict__.get("_mudplot_value_labels")
        if groups:
            renderer = renderer or fig.canvas.get_renderer()
            changed = _fit_axes(ax, groups, renderer) or changed
    return changed


def _centre(ax, groups, renderer) -> int:
    """Centre labels in their visible segments; return how many had no room."""
    marks = [mark for labels in groups for mark in labels.marks]
    segments, sizes = [], []
    for mark in marks:
        box = mark.bar.get_window_extent(renderer)
        x = max(box.x0, ax.bbox.x0), min(box.x1, ax.bbox.x1)
        y = max(box.y0, ax.bbox.y0), min(box.y1, ax.bbox.y1)
        segments.append((x, y))
        mark.text.set_rotation(0)
        text = mark.text.get_window_extent(renderer)
        sizes.append((text.width, text.height))

    def fits(rotated):
        return [
            x[1] - x[0] >= (h if rotated else w) + 1
            and y[1] - y[0] >= (w if rotated else h)
            for (x, y), (w, h) in zip(segments, sizes, strict=True)
        ]

    level, turned = fits(False), fits(True)
    rotated = sum(turned) > sum(level)
    shown = turned if rotated else level
    for mark, (x, y), visible in zip(marks, segments, shown, strict=True):
        middle = ax.transData.inverted().transform((sum(x) / 2, sum(y) / 2))
        mark.text.xy = tuple(middle)
        mark.text.set(
            visible=visible,
            position=tuple(middle),
            rotation=90 if rotated else 0,
            color=text_on(mark.bar.get_facecolor(), paper(ax)),
        )
        _clear_hatch(mark)
    return len(marks) - sum(shown)


def _obstacles(axes):
    """Curves and error bars as pixel segments, markers as centres with radii."""
    import numpy as np
    from matplotlib.collections import LineCollection, PathCollection

    segments, dots = [np.empty((0, 4))], [np.empty((0, 3))]
    for ax in axes:
        pixel = ax.figure.dpi / 72
        for line in ax.lines:
            points = line.get_transform().transform(line.get_xydata())
            if line.get_linestyle() not in ("None", "none", "", " "):
                segments.append(np.hstack([points[:-1], points[1:]]))
            marker, radius = line.get_marker(), line.get_markersize() * pixel / 2
            if marker in ("_", "|"):  # error caps, flat across their bar
                reach = (radius, 0) if marker == "_" else (0, radius)
                segments.append(np.hstack([points - reach, points + reach]))
            elif marker not in ("None", "none", "", " ", None):
                dots.append(np.column_stack([points, np.full(len(points), radius)]))
        for artist in ax.collections:
            if isinstance(artist, LineCollection):
                change = artist.get_transform()
                for path in artist.get_segments():
                    points = change.transform(path)
                    segments.append(np.hstack([points[:-1], points[1:]]))
            elif isinstance(artist, PathCollection):
                points = artist.get_offset_transform().transform(artist.get_offsets())
                sizes = np.resize(artist.get_sizes(), len(points))
                dots.append(np.column_stack([points, np.sqrt(sizes) * pixel / 2]))
    lines, marks = np.vstack(segments), np.vstack(dots)
    return lines[np.isfinite(lines).all(axis=1)], marks[np.isfinite(marks).all(axis=1)]


def _hits(box, lines, dots, boxes) -> int:
    """How much existing ink one candidate box would cover."""
    import numpy as np

    x0, y0, x1, y1 = box
    a, b, c, d = lines.T
    near = (
        (np.maximum(a, c) > x0)
        & (np.minimum(a, c) < x1)
        & (np.maximum(b, d) > y0)
        & (np.minimum(b, d) < y1)
    )
    a, b, c, d = lines[near].T
    # A segment crosses the box if the corners lie on both sides of its line.
    sides = np.array(
        [(c - a) * (y - b) - (d - b) * (x - a) for x in (x0, x1) for y in (y0, y1)]
    )
    crossing = (sides.min(axis=0) < 0) & (sides.max(axis=0) > 0)
    x, y, radius = dots.T
    inside = (
        (x + radius > x0) & (x - radius < x1) & (y + radius > y0) & (y - radius < y1)
    )
    u0, v0, u1, v1 = boxes.T
    under = (u1 > x0) & (u0 < x1) & (v1 > y0) & (v0 < y1)
    return int(crossing.sum() + inside.sum() + 3 * under.sum())


_SIDES = {"top": (0, 1), "bottom": (0, -1), "right": (1, 0), "left": (-1, 0)}


def _beside_points(ax, groups, renderer) -> None:
    """Give each point the first side that is free, its far end first."""
    import numpy as np

    peers = [other for other in native_axes(ax.figure) if _same_place(ax, other)]
    lines, dots = _obstacles(peers)
    taken = np.empty((0, 4))
    frame = ax.bbox
    for labels in groups:
        reach = labels.gap * ax.figure.dpi / 72
        along = 0 if labels.horizontal else 1
        order = ("top", "bottom", "right", "left")
        if labels.horizontal:
            order = ("right", "left", "top", "bottom")
        for mark in labels.marks:
            size = mark.text.get_window_extent(renderer)

            def point(value, mark=mark, along=along):
                return (value, mark.at) if along == 0 else (mark.at, value)

            def pixels(value, point=point):
                return ax.transData.transform(point(value))

            near, far = sorted(
                (mark.low, mark.high), key=lambda v, f=pixels, k=along: f(v)[k]
            )
            ends = {order[0]: far, order[1]: near}
            best = None
            for name in order:
                dx, dy = _SIDES[name]
                value = ends.get(name, mark.value)
                x, y = pixels(value)
                x += dx * (reach + size.width / 2)
                y += dy * (reach + size.height / 2)
                box = (
                    x - size.width / 2,
                    y - size.height / 2,
                    x + size.width / 2,
                    y + size.height / 2,
                )
                cost = _hits(box, lines, dots, taken)
                if (
                    box[0] < frame.x0
                    or box[1] < frame.y0
                    or box[2] > frame.x1
                    or box[3] > frame.y1
                ):
                    cost += 1000
                if best is None or cost < best[0]:
                    best = cost, name, value, box
                if not cost:
                    break
            assert best is not None
            _, name, value, box = best
            taken = np.vstack([taken, box])
            dx, dy = _SIDES[name]
            mark.text.xy = point(value)
            mark.text.set(
                position=(dx * labels.gap, dy * labels.gap),
                ha={1: "left", 0: "center", -1: "right"}[dx],
                va={1: "bottom", 0: "center", -1: "top"}[dy],
            )


def _same_place(a, b) -> bool:
    return all(
        abs(p - q) < 1 for p, q in zip(a.bbox.extents, b.bbox.extents, strict=True)
    )


def place(fig) -> bool:
    """Settle labels that cannot change the layout; True if there are any."""
    placed, dropped = False, 0
    renderer = None
    for ax in native_axes(fig):
        groups = ax.__dict__.get("_mudplot_value_labels")
        if not groups:
            continue
        renderer = renderer or fig.canvas.get_renderer()
        centred = [labels for labels in groups if labels.place == "centre"]
        if centred:
            dropped += _centre(ax, centred, renderer)
            placed = True
        points = [labels for labels in groups if labels.place == "point"]
        if points:
            _beside_points(ax, points, renderer)
            placed = True
    if dropped:
        warnings.warn(
            f"{dropped} value label(s) do not fit inside their stacked segments and "
            "are left out; enlarge the figure, shorten label_format or label fewer "
            "series",
            UserWarning,
            stacklevel=4,
        )
    return placed
