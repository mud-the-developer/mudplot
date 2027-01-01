"""Keep axis names, category names and date ticks readable on a fixed canvas."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from functools import partial
from typing import Any, cast

from ._layout_render import native_axes

NAME_GAP_PT = 2.0
EDGE_PT = 1.0
DATE_GAP_PT = 4.0
ROTATIONS = (30, 45, 90)
MAX_LINES = 3
MAX_NAME_SHARE = 0.4  # of the canvas width, for category names beside the y axis

_MATH = r"(?<!\\)\$(?:\\.|[^$\\])*\$"
_GROUP = r"(?:\\.|\$[^$]*\$|[^{0}$\\])*"
_WHOLE = re.compile(
    "|".join(
        (
            _MATH,
            r"\(" + _GROUP.format("()") + r"\)",
            r"\[" + _GROUP.format(r"\[\]") + r"\]",
        )
    )
)
_MATH_ONLY = re.compile(_MATH)


def fit(fig) -> bool:
    """Repair text that leaves the canvas or overlaps; True if anything changed.

    Reads measurements of the last draw. Each repair moves one way from the text
    the author gave (more lines, more rotation, fewer date ticks), so repeated
    calls settle. Text that already fits, user ticks and explicit rotations stay.
    """
    renderer = fig.canvas.get_renderer()
    axes = [ax for ax in native_axes(fig) if ax.get_visible() and ax.name != "3d"]
    ticks = _fit_ticks(fig, axes, renderer)
    names = _fit_names(fig, axes, renderer)
    return ticks or names


# --------------------------------------------------------------------------
# Line breaks
# --------------------------------------------------------------------------
def _pieces(line, whole, marks):
    """Split ``line`` at its break points into (text, spaces before it)."""
    kept = [match.span() for match in whole.finditer(line)]
    pieces = []
    start, spaces = 0, ""

    def cut(end, resume):
        nonlocal start, spaces
        text = line[start:end]
        if pieces and not any(char.isalnum() for char in text):
            # A separator such as "|" ends a line; it never starts one.
            before, gap = pieces.pop()
            text, spaces = before + spaces + text, gap
        pieces.append((text, spaces))
        start, spaces = resume, line[end:resume]

    for index in range(1, len(line)):
        if index <= start or any(low < index < high for low, high in kept):
            continue
        before, after = line[index - 1], line[index]
        if after == " ":
            run = len(line) - index - len(line[index:].lstrip(" "))
            cut(index, index + run)
        elif (
            before in marks
            and index > start + 1
            # A hyphen between digits is a date or a range, not a compound.
            and (before != "-" or line[index - 2].isalpha() or after.isalpha())
        ) or (after == "(" and marks):
            cut(index, index)
    cut(len(line), len(line))
    return pieces


def _balance(pieces, limit, width):
    """Fewest lines within ``limit``, of lengths as even as possible."""
    best = [((0.0, 0, 0.0), 0)]
    for end in range(1, len(pieces) + 1):
        options = []
        line = ""
        for start in range(end - 1, -1, -1):
            text, _ = pieces[start]
            line = text + (pieces[start + 1][1] + line if line else "")
            size = width(line)
            excess = max(0.0, size - limit)
            if excess and start < end - 1:
                break
            before = best[start][0]
            cost = (before[0] + excess, before[1] + 1, before[2] + size**2)
            options.append((cost, start))
        best.append(min(options))
    lines = []
    end = len(pieces)
    while end:
        start = best[end][1]
        first, *rest = pieces[start:end]
        lines.append(first[0] + "".join(gap + text for text, gap in rest))
        end = start
    return lines[::-1]


def wrap(text, limit, width, marks="-/"):
    """``text`` in lines no wider than ``limit``, as far as its words allow.

    Breaks at spaces first, then also after ``marks`` and before ``(``. Math is
    never split, and brackets only where they cannot fit on one line.
    """
    lines = []
    for line in text.split("\n"):
        if width(line) <= limit:
            lines.append(line)
            continue
        for whole, at in ((_WHOLE, ""), (_WHOLE, marks), (_MATH_ONLY, marks)):
            broken = _balance(_pieces(line, whole, at), limit, width)
            if all(width(part) <= limit for part in broken):
                break
        lines.extend(broken)
    return "\n".join(lines)


class _Ruler:
    """Unrotated size of other strings in the style of one drawn text."""

    def __init__(self, sample, fig, renderer):
        from matplotlib.text import Text

        self.renderer = renderer
        self.known = {}
        self.text = Text(
            fontproperties=sample.get_fontproperties(),
            usetex=sample.get_usetex(),
            parse_math=sample.get_parse_math(),
            linespacing=sample._linespacing,
        )
        self.text.set_figure(fig)

    def size(self, string):
        if string not in self.known:
            self.text.set_text(string)
            box = self.text.get_window_extent(self.renderer)
            self.known[string] = box.width, box.height
        return self.known[string]

    def width(self, string):
        return self.size(string)[0]


# --------------------------------------------------------------------------
# Axis names and titles
# --------------------------------------------------------------------------
@dataclass
class _Wrapped:
    original: str
    shown: str


def _fit_names(fig, axes, renderer):
    names = []
    for ax in axes:
        box = ax.bbox
        for axis, low, high in (
            (ax.xaxis, box.x0, box.x1),
            (ax.yaxis, box.y0, box.y1),
        ):
            if axis.get_visible():
                names.append((axis.label, low, high))
        names.append((ax.title, box.x0, box.x1))
    if fig._suptitle is not None:
        names.append((fig._suptitle, fig.bbox.x0, fig.bbox.x1))
    texts: list | None = None
    changed = False
    for label, low, high in names:
        shown = label.get_text()
        if not label.get_visible() or not shown.strip():
            continue
        state = getattr(label, "_mudplot_wrapped", None)
        if state is not None and state.shown != shown:
            state = None  # another owner has set a new text since
        box = label.get_window_extent(renderer)
        upright = label.get_rotation() % 180 == 90
        broken = state is None and label.get_wrap() and _splits_math(label)
        limit = high - low
        if (box.height if upright else box.width) <= limit + 1 and not broken:
            continue
        original = shown if state is None else state.original
        fitted = wrap(original, limit, _Ruler(label, fig, renderer).width)
        if fitted == shown:
            continue
        # A wrapped name follows its axes as they shrink, but a few lines that
        # overhang in free space read better than a tall stack of single words.
        if not broken and (state is None or fitted.count("\n") >= MAX_LINES):
            if texts is None:
                from ._quality import drawn_texts

                texts = [
                    (text, text.get_window_extent(renderer))
                    for text in drawn_texts(fig)
                ]
            edge = EDGE_PT * fig.dpi / 72
            canvas = edge, (fig.bbox.y1 if upright else fig.bbox.x1) - edge
            if not _overhang_hits(label, box, upright, (low, high), canvas, texts):
                continue
        label._mudplot_wrapped = _Wrapped(original, fitted)
        label.set_text(fitted)
        changed = True
    return changed


def _splits_math(label):
    """Whether Matplotlib's own wrapping of a title cut through ``$math$``."""
    text = label.get_text()
    return bool(_MATH_ONLY.search(text)) and any(
        len(re.findall(r"(?<!\\)\$", line)) % 2
        for line in label._get_wrapped_text().split("\n")
    )


def _overhang_hits(label, box, upright, span, canvas, texts):
    """Whether the part beyond the axes reaches the canvas edge or other text.

    Only that part can be repaired by shorter lines.
    """
    low, high = (box.y0, box.y1) if upright else (box.x0, box.x1)
    if low < canvas[0] or high > canvas[1]:
        return True
    for other, b in texts:
        if other is label:
            continue
        if upright:
            across = min(box.x1, b.x1) - max(box.x0, b.x0)
            near, far = b.y0, b.y1
        else:
            across = min(box.y1, b.y1) - max(box.y0, b.y0)
            near, far = b.x0, b.x1
        beyond = max(
            min(span[0], far) - max(low, near), min(high, far) - max(span[1], near)
        )
        if across > 1 and beyond > 1:
            return True
    return False


# --------------------------------------------------------------------------
# Tick labels
# --------------------------------------------------------------------------
def _bare(tool):
    """The native locator or formatter inside mudplot's tick budget checks."""
    from ._axis_render import _BoundedFormatter, _BoundedLocator

    while isinstance(tool, (_BoundedFormatter, _BoundedLocator)):
        tool = tool.inner
    return tool


def _fit_ticks(fig, axes, renderer):
    from ._temporal_render import (
        AutomaticCalendarFormatter,
        AutomaticCalendarLocator,
    )

    # Linked axes share one ticker, so their labels are decided together.
    shared = {}
    for ax in axes:
        # The labels of a colour bar are values, or texts the author listed.
        if ax.name == "polar" or hasattr(ax, "_colorbar"):
            continue
        for axis in (ax.xaxis, ax.yaxis):
            if axis.get_visible() and axis.get_major_ticks(1)[0].label1.get_visible():
                shared.setdefault(id(axis.major), []).append(axis)
    changed = False
    for members in shared.values():
        locator = _bare(members[0].get_major_locator())
        formatter = _bare(members[0].get_major_formatter())
        if isinstance(locator, AutomaticCalendarLocator):
            if isinstance(formatter, AutomaticCalendarFormatter):
                changed |= _fit_dates(members, locator, formatter, fig, renderer)
        elif _is_category(locator, formatter):
            fit_names = (
                _fit_categories_below
                if members[0].axis_name == "x"
                else _fit_categories_beside
            )
            changed |= fit_names(members, formatter, fig, renderer)
    return changed


def _is_category(locator, formatter):
    """Automatic category names, not ticks or labels the author listed."""
    from matplotlib.ticker import FixedLocator, FuncFormatter

    from ._temporal_render import CategoryFormatter

    if isinstance(formatter, CategoryFormatter):
        return True
    if hasattr(locator, "_units"):  # Matplotlib's own axis of strings
        return hasattr(formatter, "_units")
    return (
        isinstance(locator, FixedLocator)
        # set_ticks(positions, labels) keeps its labels in this mapping.
        and isinstance(formatter, FuncFormatter)
        and isinstance(formatter.func, partial)
        and set(formatter.func.args[0]) == set(cast(Any, locator).locs)
    )


def _rotation_is_explicit(axis):
    return "labelrotation" in axis._major_tick_kw


def _positions(axis, locations):
    """Sorted pixel positions of the visible locations, with their order."""
    import numpy as np

    low, high = sorted(axis.get_view_interval())
    slack = 1e-10 * (high - low)
    values = np.asarray(locations, dtype=float)
    kept = np.flatnonzero((values >= low - slack) & (values <= high + slack))
    points = np.zeros((len(kept), 2))
    column = 0 if axis.axis_name == "x" else 1
    points[:, column] = values[kept]
    transform = (
        axis.axes.get_xaxis_transform()
        if column == 0
        else axis.axes.get_yaxis_transform()
    )
    pixels = transform.transform(points)[:, column]
    order = np.argsort(pixels, kind="stable")
    return pixels[order], kept[order]


def _clear(pixels, sizes, gap, angle=0.0, *, hung=False):
    """Whether neighbouring labels at ``pixels`` along the axis stay ``gap`` apart.

    ``sizes`` are the unrotated extents along and across the line of text, and
    ``angle`` is measured from the axis. ``hung`` labels end at their tick, other
    labels are centred on it.
    """
    import numpy as np

    sine = abs(math.sin(math.radians(angle)))
    cosine = abs(math.cos(math.radians(angle)))
    for step, (w0, h0), (w1, h1) in zip(
        np.diff(pixels), sizes[:-1], sizes[1:], strict=True
    ):
        length = w1 if hung else (w0 + w1) / 2
        height = max(h0, h1) if hung else (h0 + h1) / 2
        if step * cosine - length < gap and step * sine - height < gap:
            return False
    return True


def _names(axis, formatter, fig, renderer):
    """Pixel positions and original names of the drawn categories of one axis."""
    import numpy as np

    names = formatter.format_ticks(axis.get_majorticklocs())
    pixels, order = _positions(axis, axis.get_majorticklocs())
    shown = [(pixel, names[i]) for pixel, i in zip(pixels, order, strict=True)]
    shown = [(pixel, name) for pixel, name in shown if name and name.strip()]
    sample = axis.get_major_ticks(1)[0].label1
    return (
        np.array([pixel for pixel, _ in shown]),
        [name for _, name in shown],
        _Ruler(sample, fig, renderer),
    )


def _install(members, formatter):
    """Put a category formatter in place of the one that it wraps, once."""
    from ._temporal_render import CategoryFormatter

    if isinstance(formatter, CategoryFormatter):
        return formatter
    from ._axis_render import _BoundedFormatter

    fitted = CategoryFormatter(formatter)
    outer = members[0].get_major_formatter()
    if isinstance(outer, _BoundedFormatter):
        outer.inner = fitted
        fitted.set_axis(outer.axis)
    else:
        members[0].set_major_formatter(fitted)
    return fitted


def _fit_categories_below(members, formatter, fig, renderer):
    from ._temporal_render import CategoryFormatter

    fitted = formatter if isinstance(formatter, CategoryFormatter) else None
    if fitted is None and any(_rotation_is_explicit(axis) for axis in members):
        return False
    original = formatter if fitted is None else fitted.inner
    rotation = 0 if fitted is None else fitted.rotation
    lines = {} if fitted is None else fitted.lines
    gap = NAME_GAP_PT * fig.dpi / 72
    rows = [_names(axis, original, fig, renderer) for axis in members]

    def clear(angle, shown):
        return all(
            _clear(
                pixels,
                [ruler.size(shown.get(name, name)) for name in names],
                gap,
                angle,
                hung=angle > 0,
            )
            for pixels, names, ruler in rows
        )

    if clear(rotation, lines):
        return False
    if rotation == 0:
        narrower = _wrap_categories(rows, gap)
        if narrower is not None and narrower != lines and clear(0, narrower):
            _install(members, formatter).lines = narrower
            return True
    for angle in ROTATIONS:
        if angle > rotation and (angle == ROTATIONS[-1] or clear(angle, {})):
            fitted = _install(members, formatter)
            fitted.lines, fitted.rotation = {}, angle
            for axis in members:
                _rotate(axis, angle)
            return True
    return False


def _wrap_categories(rows, gap):
    """Lines for every name wider than its slot, or None if a name cannot fit."""
    import numpy as np

    slots = {}
    for pixels, names, _ in rows:
        steps = np.diff(pixels, prepend=-np.inf, append=np.inf)
        for name, room in zip(
            names, np.minimum(steps[:-1], steps[1:]) - gap, strict=True
        ):
            slots[name] = min(slots.get(name, np.inf), room)
    ruler = rows[0][2]
    result = {}
    for name, room in slots.items():
        text = wrap(name, room, ruler.width, marks="-_/")
        if text == name:
            continue
        if text.count("\n") >= MAX_LINES:
            return None
        result[name] = text
    return result


def _rotate(axis, angle):
    axis.set_tick_params(which="major", labelrotation=angle)
    for tick in axis.get_major_ticks():
        for label, side in ((tick.label1, "right"), (tick.label2, "left")):
            label.set(
                horizontalalignment=side,
                rotation_mode="anchor",
                verticalalignment="center" if angle == 90 else label.get_va(),
            )


def _fit_categories_beside(members, formatter, fig, renderer):
    from ._temporal_render import CategoryFormatter

    fitted = formatter if isinstance(formatter, CategoryFormatter) else None
    if fitted is not None or any(_rotation_is_explicit(axis) for axis in members):
        return False  # the canvas width does not change, so once is enough
    gap = NAME_GAP_PT * fig.dpi / 72
    limit = MAX_NAME_SHARE * fig.bbox.width
    rows = [_names(axis, formatter, fig, renderer) for axis in members]
    ruler = rows[0][2]
    lines = {
        name: wrap(name, limit, ruler.width, marks="-_/")
        for _, names, _ in rows
        for name in names
        if ruler.width(name) > limit
    }
    lines = {
        name: text
        for name, text in lines.items()
        if text != name and text.count("\n") < MAX_LINES
    }
    if not lines or not all(
        _clear(
            pixels,
            [ruler.size(lines.get(name, name)) for name in names],
            gap,
            90,
        )
        for pixels, names, ruler in rows
    ):
        return False
    _install(members, formatter).lines = lines
    return True


def _fit_dates(members, locator, formatter, fig, renderer):
    """Thin automatic date ticks until their labels stand clear."""
    import numpy as np

    gap = DATE_GAP_PT * fig.dpi / 72
    rulers = [
        _Ruler(axis.get_major_ticks(1)[0].label1, fig, renderer) for axis in members
    ]
    horizontal = members[0].axis_name == "x"
    first = locator.step
    view = sorted(members[0].get_view_interval())
    crowded = alone = None
    for step in range(first, locator.coarsest + 1):
        locator.thin(step)
        locations = locator.tick_values(*view)
        # Matplotlib marks the two ends of a view that holds no round date.
        if len(locations) == 2 and np.ptp(locations) >= (view[1] - view[0]) * (
            1 - 1e-9
        ):
            continue
        labels = formatter.format_ticks(locations)
        clear = True
        count = 0
        for axis, ruler in zip(members, rulers, strict=True):
            pixels, order = _positions(axis, locations)
            count = len(pixels)
            angle = axis._major_tick_kw.get("labelrotation", 0)
            sizes = [ruler.size(labels[i]) for i in order]
            clear &= _clear(pixels, sizes, gap, angle if horizontal else 90 - angle)
        if count > 1:
            if clear:
                return step != first
            crowded = step
        elif count == 1 and alone is None:
            alone = step
    # A single date shows no scale, but it can be read; overlapping ones cannot.
    chosen = crowded if alone is None else alone
    locator.thin(first if chosen is None else chosen)
    return locator.step != first
