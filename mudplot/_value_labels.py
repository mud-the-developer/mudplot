"""Numbers written at supplied marks, with the room they need.

A bar carries its label just beyond its end or error cap, a stacked segment in its
middle, a point beside its marker. Only automatic limits grow. Where the author
fixed the limits, a label without room moves inside its bar.
"""

from __future__ import annotations

import math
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
    dropped: bool = False  # a bar in view has no room for its label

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
    numbers = [_number(value) for value in values]
    return [
        None
        if value is None or value != value
        else format_value(value, layer.label_format, minus=minus)
        for value in numbers
    ]


def _number(value):
    """Numeric-looking text as the number that its mark stands for."""
    if not isinstance(value, str):
        return value
    try:
        return int(value)
    except ValueError:
        return float(value)


def _add(ax, labels: _Labels, words, rows, size) -> None:
    for word, row in zip(words, rows, strict=True):
        mark = _Mark(None, *row)
        # A missing bound leaves the value itself as the end.
        mark.low, mark.high = (
            mark.value if end != end else end for end in (mark.low, mark.high)
        )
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
        if mark.bar is not None:
            # Matplotlib gives a text whose anchor is out of view no size at all.
            text.set_annotation_clip(False)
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

    artists = [m.text for m in marks] + [m.bar for m in marks]
    boxes = np.array([a.get_window_extent(renderer).extents for a in artists])
    order = np.argsort(boxes[:, 0], kind="stable")
    x0, y0, x1, y1 = boxes[order].T
    owner, is_text = order % len(marks), order < len(marks)
    # Seen from the left, a box only reaches the next few.
    for step in range(1, len(order)):
        a, b = slice(None, -step), slice(step, None)
        near = x0[b] - x1[a] < gap
        if not near.any():
            return False
        near &= np.minimum(y1[a], y1[b]) - np.maximum(y0[a], y0[b]) > -gap
        if (near & (is_text[a] | is_text[b]) & (owner[a] != owner[b])).any():
            return True
    return False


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
    """Bar labels also clear the error bars that another layer draws on them.

    An error bar belongs to a bar that ends at its estimate.
    """
    from matplotlib.container import ErrorbarContainer

    for horizontal in (False, True):
        marks = [
            (mark.at, mark)
            for labels in groups
            if labels.place == "end" and labels.horizontal is horizontal
            for mark in labels.marks
        ]
        marks.sort(key=lambda pair: pair[0])
        for container in ax.containers if marks else ():
            if not isinstance(container, ErrorbarContainer):
                continue
            # The error bars of a bar layer itself are already part of its marks.
            estimates = getattr(container, "_mudplot_estimates", None)
            if estimates is None or not (
                container.has_xerr if horizontal else container.has_yerr
            ):
                continue
            # Ranges along x come first.
            segments = container.lines[2][0 if horizontal else -1].get_segments()
            for estimate, path in zip(estimates, segments, strict=True):
                if len(path):  # empty where the value or a bound is missing
                    across, along = (1, 0) if horizontal else (0, 1)
                    ends = float(path[0][along]), float(path[-1][along])
                    place = float(estimate[across]), float(estimate[along])
                    _widen(marks, place, ends, horizontal)


def _widen(marks, place, ends, horizontal) -> None:
    from bisect import bisect_left

    at, value = place

    def slack(mark):
        bar = mark.bar
        return 1e-6 * abs(bar.get_height() if horizontal else bar.get_width())

    first = bisect_left(marks, at, key=lambda pair: pair[0] + slack(pair[1]))
    for index in range(first, len(marks)):
        centre, mark = marks[index]
        if centre - slack(mark) > at:
            break
        if math.isclose(mark.value, value, rel_tol=1e-9):
            mark.low = min(mark.low, *ends)
            mark.high = max(mark.high, *ends)


def _continued(ax, labels: _Labels) -> list[bool]:
    """Which of these bars another bar goes on from, or leads up to."""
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
    lefts, rights, bases, ends = spans(bars)
    heights = ends - bases
    place = {id(bar): index for index, bar in enumerate(bars)}
    result = []
    for mark in labels.marks:
        own = place[id(mark.bar)]
        left, right = lefts[own], rights[own]
        shared = np.minimum(right, rights) - np.maximum(left, lefts)
        others = (2 * shared > np.minimum(right - left, rights - lefts)) & (
            heights[own] * heights > 0
        )
        others[own] = False
        # Ends that were added up miss each other by rounding, however far from zero.
        slack = np.maximum(
            1e-9 * np.minimum(abs(heights[own]), np.abs(heights)),
            4 * np.spacing(np.maximum(np.abs(bases), np.abs(ends))),
        )
        meets = (np.abs(ends[own] - bases) <= slack) | (
            np.abs(bases[own] - ends) <= slack
        )
        result.append(bool((others & meets).any()))
    return result


def _join_stacks(ax, groups) -> None:
    """Numbers of bars that layers pile up go inside, as in a stack of groups."""
    if ax.__dict__.setdefault("_mudplot_stacks_joined", False):
        return
    ax._mudplot_stacks_joined = True
    for labels in list(groups):
        joined = _continued(ax, labels) if labels.piled else ()
        if not any(joined):
            continue
        marks = list(zip(labels.marks, joined, strict=True))
        labels.marks = [mark for mark, inside in marks if not inside]
        piled = _Labels("centre", labels.horizontal, labels.gap)
        piled.marks = [mark for mark, inside in marks if inside]
        for mark in piled.marks:
            mark.text.set(anncoords="data", ha="center", va="center")
        groups.append(piled)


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
    for labels in groups:
        for mark in labels.marks:
            mark.text.set_visible(True)  # the last pass may have found no room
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


def _in_view(ax, bar, renderer=None):
    """The part of a bar inside the axes; ``None`` if nothing of it is."""
    from matplotlib.transforms import Bbox

    # A bar of height zero may miss the edge it stands on by rounding.
    return Bbox.intersection(bar.get_window_extent(renderer), ax.bbox.padded(0.01))


def _put_bar_label(ax, name, labels, mark, value, side, pixels) -> None:
    """Beyond the bar if the axes still have room there, else inside it."""
    along = 0 if name == "x" else 1
    view = _in_view(ax, mark.bar)
    mark.dropped = False
    if view is None:
        mark.text.set_visible(False)
        return
    at = mark.at

    def point(v):
        return (v, at) if along == 0 else (at, v)

    def pixel(v):
        return ax.transData.transform(point(v))[along]

    middle = ax.transData.transform(point(value))
    near, far = view.intervaly if along == 0 else view.intervalx
    if not near <= middle[1 - along] <= far:
        # The middle of the bar is cut off: use the middle of what is left of it.
        if _extent(mark, None, along == 1) > far - near:
            mark.text.set_visible(False)
            mark.dropped = True
            return
        middle[1 - along] = (near + far) / 2
        at = ax.transData.inverted().transform(middle)[1 - along]
    low, high = ax.bbox.intervalx if along == 0 else ax.bbox.intervaly
    end = pixel(value)
    if (high - end if side > 0 else end - low) >= pixels - 1:
        mark.text.xy = point(value)
        _put(mark, labels, side)
        return
    start, stop = view.intervalx if along == 0 else view.intervaly
    if mark.low != mark.high:
        # An error bar crosses the far half of the bar: stay below its near end.
        near = pixel(mark.low if mark.up else mark.high)
        start, stop = (start, min(stop, near)) if side > 0 else (max(start, near), stop)
    if stop - start < pixels:
        mark.text.set_visible(False)
        mark.dropped = True
        return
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


def _centre(ax, groups, renderer) -> None:
    """Centre labels in the visible part of their segments."""
    marks, views, sizes = [], [], []
    for mark in (mark for labels in groups for mark in labels.marks):
        view = _in_view(ax, mark.bar, renderer)
        mark.text.set(rotation=0, visible=view is not None)
        mark.dropped = False
        if view is not None:
            marks.append(mark)
            views.append(view)
            sizes.append(mark.text.get_window_extent(renderer))

    def fits(rotated):
        return [
            view.width >= (text.height if rotated else text.width) + 1
            and view.height >= (text.width if rotated else text.height)
            for view, text in zip(views, sizes, strict=True)
        ]

    level, turned = fits(False), fits(True)
    rotated = sum(turned) > sum(level)
    for mark, view, fit in zip(marks, views, turned if rotated else level, strict=True):
        middle = (view.x0 + view.x1) / 2, (view.y0 + view.y1) / 2
        middle = tuple(ax.transData.inverted().transform(middle))
        mark.text.xy = middle
        mark.text.set(
            visible=fit,
            position=middle,
            rotation=90 if rotated else 0,
            color=text_on(mark.bar.get_facecolor(), paper(ax)),
        )
        mark.dropped = not fit
        _clear_hatch(mark)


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
                    if len(path):  # empty where a range was not given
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


def _numbers_at(axes, renderer):
    """Boxes of the numbers that bars of these axes already carry."""
    import numpy as np

    boxes = [
        mark.text.get_window_extent(renderer).extents
        for ax in axes
        for labels in ax.__dict__.get("_mudplot_value_labels", ())
        for mark in labels.marks
        if labels.place != "point" and mark.text.get_visible()
    ]
    return np.array(boxes).reshape(-1, 4)


def _beside_points(ax, groups, renderer, peers, taken):
    """Give each point the first side that is free, its far end first.

    ``taken`` holds the numbers that stand on the same spot of the page; the result
    adds the new ones.
    """
    import numpy as np

    lines, dots = _obstacles(peers)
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
    return taken


def _same_place(a, b) -> bool:
    return all(
        abs(p - q) < 1 for p, q in zip(a.bbox.extents, b.bbox.extents, strict=True)
    )


def place(fig) -> bool:
    """Settle labels that cannot change the layout; True if there are any."""
    axes = list(native_axes(fig))
    labelled = [
        (ax, groups)
        for ax in axes
        if (groups := ax.__dict__.get("_mudplot_value_labels"))
    ]
    if not labelled:
        return False
    renderer = fig.canvas.get_renderer()
    placed, dropped = False, 0
    for ax, groups in labelled:
        centred = [labels for labels in groups if labels.place == "centre"]
        if centred:
            _centre(ax, centred, renderer)
            placed = True
        dropped += sum(mark.dropped for labels in groups for mark in labels.marks)
    # A secondary axis writes its numbers over the same panel.
    taken: list[tuple[Any, Any]] = []
    for ax, groups in labelled:
        points = [labels for labels in groups if labels.place == "point"]
        if not points:
            continue
        peers = [other for other in axes if _same_place(ax, other)]
        spot = next((i for i, (a, _) in enumerate(taken) if a in peers), None)
        if spot is None:
            spot = len(taken)
            taken.append((ax, _numbers_at(peers, renderer)))
        boxes = _beside_points(ax, points, renderer, peers, taken[spot][1])
        taken[spot] = ax, boxes
        placed = True
    if dropped:
        warnings.warn(
            f"{dropped} value label(s) do not fit at their bars and are left out; "
            "enlarge the figure, shorten label_format or label fewer series",
            UserWarning,
            stacklevel=4,
        )
    return placed
