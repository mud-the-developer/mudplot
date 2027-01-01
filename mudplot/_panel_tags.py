"""Panel tags such as ``a)`` or ``(a)``.

A tag keeps its distance to the axes in points, measured from what is drawn around
them, so it looks the same at every figure and font size.
"""

from __future__ import annotations

import re

from ._layout_render import native_axes

GAP_PT = 2.0
_STYLES = {"a)": "{})", "(a)": "({})", "a": "{}", "(A)": "({})", "A": "{}"}


def letters(index: int) -> str:
    # a, b, c, ... z, aa, ab, ... (spreadsheet-style, in case of >26 panels)
    text = ""
    n = index
    while True:
        n, r = divmod(n, 26)
        text = chr(97 + r) + text
        if n == 0:
            break
        n -= 1
    return text


def tag_text(spec, panel, index: int) -> str:
    """The tag of one panel, or ``""``; ``panel.label`` replaces the letter."""
    tags = spec.panel_tags
    label = panel.label
    if label is None and spec.auto_label_panels:
        label = letters(index)
        if tags is not None and "A" in tags.style:
            label = label.upper()
    if not label:
        return ""
    return _STYLES["a)" if tags is None else tags.style].format(label)


def _bold_part(tag: str) -> str:
    """Bold for a tag that shares one text with words in normal weight."""
    escaped = re.sub(r"([_%$#&{}])", r"\\\1", tag).replace(" ", r"\ ")
    return rf"$\mathbf{{{escaped}}}$"


def draw_tag(ax, spec, panel, index: int) -> None:
    import matplotlib.pyplot as plt

    tag = tag_text(spec, panel, index)
    if not tag:
        return
    tags = spec.panel_tags
    position = "above" if tags is None else tags.position
    bold = tags is None or tags.bold
    part = _bold_part(tag) if bold else tag
    if position == "xlabel":
        name = ax.get_xlabel()
        if name and panel.projection == "2d":
            ax.set_xlabel(f"{part} {name}")
            return
        position = "below"
    # The rc sizes include the override of a journal theme; spec.theme does not.
    size = plt.rcParams["axes.titlesize" if tags is None else "axes.labelsize"]
    add = ax.text2D if panel.projection == "3d" else ax.text
    artist = add(
        0 if position == "above" else 0.5,
        1 if position == "above" else 0,
        tag,
        transform=ax.transAxes,
        fontsize=size,
        fontweight="bold" if bold else "normal",
        ha="left" if position == "above" else "center",
        va="baseline" if position == "above" else "top",
    )
    artist._mudplot_generated = "panel-tag"
    ax._mudplot_tag_artist = artist
    ax._mudplot_tag_position = position
    ax._mudplot_tag = tag
    if position == "below":
        artist.set_in_layout(False)  # Until its lines are known, see ``place``.
        _move_title(ax, artist, part)


def _move_title(ax, artist, part: str) -> None:
    """Turn the panel title into the words of its subcaption."""
    title = getattr(ax, "_mudplot_title_artist", None)
    if (
        title is None
        or title is not getattr(ax, "_mudplot_cluster_title_axes", ax).title
    ):
        return  # No title, or one that the user placed by hand.
    artist.set_text(f"{part} {title.get_text()}")
    artist.set_fontweight("normal")
    artist.set_url(title.get_url())
    title.set_text("")
    ax._mudplot_title_artist = artist
    ax._mudplot_tag = ""


def decorated_box(ax, renderer, *without, beside=False):
    """The panel with its names, ticks, title and insets, but not ``without``.

    ``beside`` leaves out how far titles and names reach past the end of an axis:
    they are above, below or left of what is put next to the panel.
    """
    from matplotlib.transforms import Bbox

    hidden = [artist for artist in without if artist.get_in_layout()]
    for artist in hidden:
        artist.set_in_layout(False)
    try:
        boxes = [ax.bbox.frozen()]
        for axes in (ax, getattr(ax, "_mudplot_secondary_axis", None)):
            if axes is None:
                continue
            box = axes.get_tightbbox(renderer, for_layout_only=beside)
            if box is not None:
                boxes.append(box)
    finally:
        for artist in hidden:
            artist.set_in_layout(True)
    return Bbox.union(boxes)


def set_offset(artist, ax, dx: float, dy: float, apply) -> bool:
    """Hold ``artist`` at a physical offset (pixels) from its axes fraction."""
    from matplotlib.transforms import ScaledTranslation

    old = getattr(artist, "_mudplot_offset", None)
    if old is not None and max(abs(old[0] - dx), abs(old[1] - dy)) <= 0.5:
        return False
    artist._mudplot_offset = dx, dy
    fig = ax.figure
    apply(
        ax.transAxes
        + ScaledTranslation(dx / fig.dpi, dy / fig.dpi, fig.dpi_scale_trans)
    )
    return True


def place(fig) -> bool:
    """Put every tag at its place for the last drawn layout; True if any moved."""
    rows: dict = {}
    for ax in native_axes(fig):
        position = getattr(ax, "_mudplot_tag_position", None)
        if position is not None:
            above = position == "above"
            edge = ax.bbox.y1 if above else ax.bbox.y0
            rows.setdefault((above, round(edge)), []).append(ax)
    if not rows:
        return False
    renderer = fig.canvas.get_renderer()
    gap = GAP_PT * fig.dpi / 72
    moved = False
    for (above, _), axes in rows.items():
        arrange = _arrange_above if above else _arrange_below
        for ax, dx, dy, changed in arrange(axes, renderer, gap):
            artist = ax._mudplot_tag_artist
            moved |= set_offset(artist, ax, dx, dy, artist.set_transform) or changed
    return moved


def _arrange_above(axes, renderer, gap):
    """One baseline per row: that of the titles, or higher where a tag hits text."""
    members = []
    baseline = 0.0
    for ax in axes:
        artist = ax._mudplot_tag_artist
        box = artist.get_window_extent(renderer)
        descent = artist.get_transform().transform(artist.get_position())[1] - box.y0
        left = ax.bbox.x0
        title_axes = getattr(ax, "_mudplot_cluster_title_axes", ax)
        title = title_axes.title
        line = title.get_transform().transform(title.get_position())[1]
        if ax.name == "rectilinear":
            names = ax.yaxis.get_tightbbox(renderer)
            left = left if names is None else min(left, names.x0)
            name = ax.yaxis.label
            if name.get_text() and name.get_visible():
                # A name longer than its axis reaches up here; sit beside it.
                name = name.get_window_extent(renderer)
                if name.y1 > line - descent - gap and name.x0 <= left + 1:
                    left = name.x1 + gap
        canvas = ax.figure.bbox
        left = max(canvas.x0 + gap, min(left, canvas.x1 - gap - box.width))
        baseline = max(baseline, line)
        texts = {
            title,
            title_axes._left_title,
            title_axes._right_title,
            getattr(ax, "_mudplot_title_artist", None),
            ax.yaxis.get_offset_text(),
        }
        obstacles = [
            text.get_window_extent(renderer)
            for text in texts
            if text is not None and text.get_visible() and text.get_text()
        ]
        obstacles = [
            other
            for other in obstacles
            if other.x0 < left + box.width + 2 * gap and other.x1 > left - 2 * gap
        ]
        members.append((ax, left, box.height, descent, obstacles))
    # A tag that steps over one text can meet the next one, in any panel of the row.
    for other in sorted(
        (other for member in members for other in member[4]), key=lambda box: box.y0
    ):
        for _, _, height, descent, obstacles in members:
            low = baseline - descent
            if other in obstacles and low < other.y1 and low + height > other.y0:
                baseline = other.y1 + gap + descent
    for ax, left, *_ in members:
        yield ax, left - ax.bbox.x0, baseline - ax.bbox.y1, False


def _arrange_below(axes, renderer, gap):
    """One top edge per row, under the lowest x name of the row."""
    bottoms = []
    rewrapped = set()
    for ax in axes:
        artist = ax._mudplot_tag_artist
        before = artist.get_text()
        _wrap(artist, ax.bbox.width, renderer)
        if artist.get_text() != before:
            rewrapped.add(ax)
        artist.set_in_layout(True)
        skip = [artist]
        for owner in (ax, getattr(ax, "_mudplot_secondary_axis", None)):
            if owner is not None and (legend := owner.get_legend()) is not None:
                skip.append(legend)
        bottoms.append(decorated_box(ax, renderer, *skip).y0)
    top = min(bottoms) - gap
    for ax in axes:
        label = ax.xaxis.label
        centre = (ax.bbox.x0 + ax.bbox.x1) / 2
        offset = 0.0
        if ax.name == "rectilinear" and label.get_text() and label.get_visible():
            box = label.get_window_extent(renderer)
            offset = (box.x0 + box.x1) / 2 - centre
        yield ax, offset, top - ax.bbox.y0, ax in rewrapped


def _wrap(artist, width: float, renderer) -> None:
    """Break a subcaption at spaces into the fewest, even lines within ``width``."""
    text = artist.__dict__.setdefault("_mudplot_full_text", artist.get_text())
    # Math stays whole: a break inside ``$...$`` would not parse.
    words = re.findall(r"(?:\$[^$]*\$|[^\s$]|\$)+", text)

    def fill(limit):
        lines = words[:1]
        for word in words[1:]:
            artist.set_text(f"{lines[-1]} {word}")
            if artist.get_window_extent(renderer).width <= limit:
                lines[-1] = artist.get_text()
            else:
                lines.append(word)
        return lines

    best = fill(width)
    narrow = width / 2 if len(best) > 1 else width
    while width - narrow > 1:
        middle = (narrow + width) / 2
        lines = fill(middle)
        if len(lines) > len(best):
            narrow = middle
        else:
            best, width = lines, middle
    artist.set_text("\n".join(best))
