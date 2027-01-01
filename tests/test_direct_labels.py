"""Curve names beside their curves: clear, next to the right curve, or not at all."""

from __future__ import annotations

import itertools
import math
import warnings

import mudplot as mp
import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("matplotlib")
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import to_rgb
from mudplot._direct_labels import readable
from mudplot._layout_render import panel_axes, panel_legend

from _extents import drawn, problems

NAMES = ["Proposed", "Baseline", "Greedy", "Round robin", "Oracle", "Random access"]
X = [i / 2 for i in range(21)]


def _curves(count):
    return {
        name: [(10 - 1.5 * i) * (1 - math.exp(-x / (2 + 0.4 * i))) for x in X]
        for i, name in enumerate(NAMES[:count])
    }


def _plot(curves, size=(3.5, 2.6), *, panels=1, **line):
    plot = mp.plot({"x": X, **curves}).size(*size).layout(1, panels)
    for panel in range(panels):
        for name in curves:
            plot.line("x", name, label=name, panel=panel, **line)
        plot.labels(x="SNR (dB)", y="Rate (Mbit/s)", panel=panel)
        plot.legend(location="direct", panel=panel)
    return plot


@pytest.fixture
def render():
    figures = []

    def draw(plot, *, quiet=True):
        with warnings.catch_warnings():
            warnings.simplefilter("error" if quiet else "always")
            # Older Matplotlib calls deprecated names of its parser library.
            warnings.simplefilter("ignore", DeprecationWarning)
            figure = plot.render()
        figures.append(figure)
        return figure

    yield draw
    for figure in figures:
        plt.close(figure)


def _labels(ax, kind="direct-label"):
    return {
        text.get_text(): text
        for text in ax.texts
        if getattr(text, "_mudplot_generated", None) == kind
    }


def _ink_under(figure, texts):
    """Pixels that change inside the boxes of ``texts`` besides the texts themselves."""
    for text in texts:
        text.set_visible(False)
    figure.canvas.draw()
    image = np.asarray(figure.canvas.buffer_rgba())[::-1, :, :3].astype(int)
    for text in texts:
        text.set_visible(True)
    figure.canvas.draw()
    result = {}
    for text in texts:
        box = text.get_window_extent()
        patch = image[int(box.y0) : math.ceil(box.y1), int(box.x0) : math.ceil(box.x1)]
        result[text.get_text()] = int((patch.min(axis=2) < 250).sum())
    return result


def _distance(text, line):
    """Pixels from the label's box to the nearest point of the curve."""
    points = line.get_transform().transform(line.get_xydata())
    dense = np.concatenate(
        [np.linspace(a, b, 40) for a, b in itertools.pairwise(points)]
    )
    box = text.get_window_extent()
    dx = np.maximum(np.maximum(box.x0 - dense[:, 0], dense[:, 0] - box.x1), 0)
    dy = np.maximum(np.maximum(box.y0 - dense[:, 1], dense[:, 1] - box.y1), 0)
    return float(np.hypot(dx, dy).min())


@pytest.mark.parametrize("count", range(1, 7))
@pytest.mark.parametrize(
    "size,panels", [((3.5, 2.6), 1), ((7.16, 3), 1), ((7.16, 2.8), 2)]
)
def test_every_name_is_clear_and_nearest_to_its_own_curve(render, count, size, panels):
    plot = _plot(_curves(count), size, panels=panels)
    figure = render(plot)
    drawn(figure)
    assert problems(figure) == []
    for ax in panel_axes(figure):
        assert panel_legend(ax) is None
        labels = _labels(ax)
        assert list(labels) == NAMES[:count]
        assert _ink_under(figure, labels.values()) == dict.fromkeys(NAMES[:count], 0)
        lines = {line.get_label(): line for line in ax.lines}
        for name, text in labels.items():
            distances = {key: _distance(text, line) for key, line in lines.items()}
            assert min(distances, key=distances.__getitem__) == name
            assert distances[name] / figure.dpi * 72 < 6
            box = text.get_window_extent()
            assert ax.bbox.x0 <= box.x0 and box.y0 >= ax.bbox.y0
            assert box.y1 <= ax.bbox.y1


def test_labels_do_not_move_axes_or_limits(render):
    plain = render(_plot(_curves(3)).legend(False))
    named = render(_plot(_curves(3)))
    drawn(plain), drawn(named)
    a, b = plain.axes[0], named.axes[0]
    assert a.bbox.extents == pytest.approx(b.bbox.extents, abs=0.1)
    assert (a.get_xlim(), a.get_ylim()) == (b.get_xlim(), b.get_ylim())


def test_labels_keep_off_bands_error_bars_and_markers(render):
    data = {"x": X, "a": X, "b": [14 - x for x in X]}
    for key in ("a", "b"):
        data |= {
            f"{key}lo": [v - 1 for v in data[key]],
            f"{key}hi": [v + 1 for v in data[key]],
        }
    plot = mp.plot(data).size(3.5, 2.6)
    for key, name in (("a", "Up"), ("b", "Down")):
        plot.band("x", f"{key}lo", f"{key}hi", color="#bbbbbb")
        plot.line("x", key, label=name, marker="o")
    figure = render(plot.legend(location="direct"))
    labels = _labels(figure.axes[0])
    assert set(labels) == {"Up", "Down"}
    assert _ink_under(figure, labels.values()) == {"Up": 0, "Down": 0}


def test_names_use_the_space_right_of_a_curve_that_ends_early(render):
    curves = {
        "Full": X,
        "Short": [8 + 0.3 * x if x < 5 else float("nan") for x in X],
    }
    plot = mp.plot({"x": X, **curves}).size(3.5, 2.6).ylim(0, 12).xlim(0, 13)
    for name in curves:
        plot.line("x", name, label=name)
    figure = render(plot.legend(location="direct"))
    ax = figure.axes[0]
    drawn(figure)
    for name, text in _labels(ax).items():
        line = next(line for line in ax.lines if line.get_label() == name)
        points = line.get_xydata()
        end = ax.transData.transform(points[np.isfinite(points[:, 1])][-1])
        box = text.get_window_extent()
        assert 0 < (box.x0 - end[0]) / figure.dpi * 72 < 8
        assert box.y0 - 1 <= end[1] <= box.y1 + 1


def test_second_axis_curve_gets_its_own_label(render):
    plot = mp.plot({"x": X, "a": X, "p": [50 - 2 * x for x in X]}).size(3.5, 2.6)
    plot.secondary_yaxis("Power (W)").line("x", "a", label="Rate")
    plot.line("x", "p", label="Power", axis="y2").legend(location="direct")
    figure = render(plot)
    labels = _labels(figure.axes[0])
    assert set(labels) == {"Rate", "Power"}
    assert _ink_under(figure, labels.values()) == {"Rate": 0, "Power": 0}
    assert problems(figure) == []


def test_lineplot_names_its_groups(render):
    data = {
        "x": [0, 1, 2, 3] * 2,
        "y": [0, 1, 2, 3, 9, 8, 7, 6],
        "g": ["Up"] * 4 + ["Down"] * 4,
    }
    plot = mp.plot(data).size(3.5, 2.6).lineplot("x", "y", group="g")
    # One value per point: the plot says that it draws no interval.
    figure = render(plot.legend(location="direct"), quiet=False)
    assert set(_labels(figure.axes[0])) == {"Up", "Down"}


@pytest.mark.parametrize(
    "color", ["#ffe119", "#56b4e9", "#999999", "#000000", "#0072b2"]
)
def test_label_colour_keeps_the_hue_and_reads_on_paper(color):
    import colorsys

    def luminance(rgb):
        linear = [
            c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb
        ]
        return sum(w * c for w, c in zip((0.2126, 0.7152, 0.0722), linear, strict=True))

    text = readable(color, np.ones(3))
    assert 1.05 / (luminance(text) + 0.05) >= 4.5
    before, after = colorsys.rgb_to_hsv(*to_rgb(color)), colorsys.rgb_to_hsv(*text)
    if before[1] > 0:
        assert after[0] == pytest.approx(before[0], abs=0.04)
    light = readable(color, np.zeros(3))
    assert (luminance(light) + 0.05) / 0.05 >= 4.5


def _errors(count, *, meet=False):
    """Steep parallel curves with markers: no room for a name between them."""
    snr = list(range(0, 17, 2))
    data = {"x": snr} | {
        name: [1 / (1 + math.exp(0.75 * (x - 5 - 2 * i))) for x in snr]
        for i, name in enumerate(NAMES[:count])
    }
    if meet:
        data[NAMES[1]][-1] = data[NAMES[0]][-1]
    plot = mp.plot(data).size(3.5, 2.4).yscale("log")
    for name in NAMES[:count]:
        plot.line("x", name, label=name, marker="o")
    return plot.labels(x="SNR (dB)", y="Block error rate").legend(location="direct")


@pytest.mark.parametrize("count", [3, 4, 5])
def test_names_stand_right_of_the_frame_when_curves_leave_no_room(render, count):
    plot = _errors(count)
    figure = render(plot)
    assert problems(figure) == []
    ax = figure.axes[0]
    labels = _labels(ax)
    assert panel_legend(ax) is None and list(labels) == NAMES[:count]
    boxes = {name: text.get_window_extent() for name, text in labels.items()}
    for line in ax.lines:
        box = boxes[line.get_label()]
        end = ax.transData.transform(line.get_xydata()[-1])
        assert 0 < (box.x0 - ax.bbox.x1) / figure.dpi * 72 < 6
        assert abs((box.y0 + box.y1) / 2 - end[1]) <= box.height
    # A later draw at another resolution keeps every name level with its curve.
    figure.set_dpi(100)
    figure.canvas.draw()
    for line in ax.lines:
        box = labels[line.get_label()].get_window_extent()
        end = ax.transData.transform(line.get_xydata()[-1])
        assert abs((box.y0 + box.y1) / 2 - end[1]) <= 1.1 * box.height


def test_names_of_close_ends_are_spread_in_order(render):
    curves = {name: [60 + 3 * i + 3 * x for x in X] for i, name in enumerate(NAMES[:4])}
    figure = render(_plot(curves, marker="o").ylim(50, 110))
    assert problems(figure) == []
    ax = figure.axes[0]
    boxes = [text.get_window_extent() for text in _labels(ax).values()]
    assert len(boxes) == 4 and all(box.x0 > ax.bbox.x1 for box in boxes)
    for lower, upper in itertools.pairwise(boxes):
        assert lower.y1 <= upper.y0 + 1


@pytest.mark.parametrize("case", ["converge", "cut off", "meet", "second axis"])
def test_no_margin_for_names_that_would_not_be_level_with_their_curve(render, case):
    plot = _errors(3, meet=case == "meet")
    if case == "converge":
        plot.yscale("linear")
    elif case == "cut off":
        plot.ylim(1e-2, 1.5)
    elif case == "second axis":
        plot.secondary_yaxis("Copy").line("x", NAMES[0], label="Other", axis="y2")
    with pytest.warns(UserWarning, match="ordinary legend"):
        figure = render(plot, quiet=False)
    ax = figure.axes[0]
    assert not _labels(ax) and panel_legend(ax) is not None


def test_crowded_panel_falls_back_alone_and_says_which(render):
    crowd = {f"Method {i}": [x + 0.05 * i for x in X] for i in range(5)}
    plot = mp.plot({"x": X, "one": X, **crowd}).size(7.16, 2.6).layout(1, 2)
    plot.line("x", "one", label="One").legend(location="direct")
    for name in crowd:
        plot.line("x", name, label=name, panel=1)
    plot.legend(location="direct", panel=1)
    with pytest.warns(UserWarning, match=r"panel 1: the names do not fit") as caught:
        figure = render(plot, quiet=False)
    assert len([w for w in caught if "beside their curves" in str(w.message)]) == 1
    first, second = panel_axes(figure)
    assert set(_labels(first)) == {"One"} and panel_legend(first) is None
    assert not _labels(second)
    texts = [text.get_text() for text in panel_legend(second).get_texts()]
    assert texts == list(crowd)


def test_the_legend_that_replaces_the_names_keeps_off_the_curves(render):
    noise = np.random.default_rng(1).uniform(0, 10, (5, len(X)))
    noise[:, -1] = 5  # so the names have no order right of the frame either
    curves = {f"Method {i}": row.tolist() for i, row in enumerate(noise)}
    with pytest.warns(UserWarning, match="panel 0: the names do not fit"):
        figure = render(_plot(curves), quiet=False)
    ax = figure.axes[0]
    assert panel_legend(ax).get_window_extent().y0 >= ax.get_window_extent().y1


@pytest.mark.parametrize("kind", ["errorbar", "interval"])
def test_joined_error_bars_are_named_like_curves(render, kind):
    data = {"x": [1, 2, 3, 4], "p": [1, 3, 5, 8], "q": [8, 6, 5.5, 5], "e": [0.5] * 4}
    plot = mp.plot(data)
    for name in "pq":
        joined = {"line_style": "-"} if kind == "errorbar" else {"connect": True}
        getattr(plot, kind)("x", name, yerr="e", label=f"Case {name}", **joined)
    ax = render(plot.legend(location="direct")).axes[0]
    labels = _labels(ax)
    assert set(labels) == {"Case p", "Case q"} and panel_legend(ax) is None
    lines = [container.lines[0] for container in ax.containers]
    for (name, text), line in zip(labels.items(), lines, strict=True):
        other = next(item for item in lines if item is not line)
        assert _distance(text, line) < _distance(text, other), name
    assert not any(_ink_under(ax.figure, list(labels.values())).values())


def test_separate_points_with_error_bars_keep_their_legend(render):
    data = {"x": [1, 2, 3], "y": [1, 3, 5], "e": [0.5] * 3}
    plot = mp.plot(data).errorbar("x", "y", yerr="e", label="Case")
    with pytest.warns(UserWarning, match="panel 0"):
        ax = render(plot.legend(location="direct"), quiet=False).axes[0]
    assert panel_legend(ax) is not None and not _labels(ax)


def test_names_do_not_run_into_numbers(render):
    data = {"x": [0, 1, 2, 3, 4, 5], "a": [1, 2, 3, 5, 8, 12], "b": [9, 8, 7, 7, 6, 6]}
    plot = mp.plot(data).size(3.5, 2.5).legend(location="direct")
    for name in "ab":
        plot.line("x", name, label=f"Case {name}", marker="o", value_labels=".0f")
    ax = render(plot).axes[0]
    names = _labels(ax)
    numbers = [text for text in ax.texts if text.get_text() not in names]
    for name in names.values():
        box = name.get_window_extent()
        for number in numbers:
            other = number.get_window_extent()
            level = min(box.y1, other.y1) > max(box.y0, other.y0)
            gap = max(other.x0 - box.x1, box.x0 - other.x1)
            assert not level or gap > 0.3 * box.height


def test_other_marks_in_the_legend_bring_back_the_whole_legend(render):
    plot = mp.plot({"x": X, "a": X, "b": X[::-1]}).line("x", "a", label="Curve")
    plot.scatter("x", "b", label="Points").legend(location="direct")
    with pytest.warns(UserWarning, match="panel 0"):
        figure = render(plot, quiet=False)
    ax = figure.axes[0]
    texts = [text.get_text() for text in ax.get_legend().get_texts()]
    assert texts == ["Curve", "Points"]
    assert not _labels(ax)


def test_svg_link_follows_the_name(tmp_path):
    plot = mp.plot({"x": X, "a": X, "b": X[::-1]}).size(3.5, 2.6)
    plot.line("x", "a", label="Ours [7]", href="https://example.org/ours")
    plot.line("x", "b", label="Other").legend(location="direct")
    target = tmp_path / "figure.svg"
    figure = plot.save(str(target))
    try:
        assert set(_labels(figure.axes[0])) == {"Ours [7]", "Other"}
        assert target.read_text().count('xlink:href="https://example.org/ours"') == 1
    finally:
        plt.close(figure)


def test_latex_citation_stays_with_the_name():
    plot = mp.plot({"x": X, "a": X}).size(3.5, 2.6)
    plot.line("x", "a", label="Ours", citation="smith2024")
    figure = mp.render(plot.legend(location="direct").spec, fmt="pgf")
    try:
        (name,) = _labels(figure.axes[0])
        mark = name.removeprefix("Ours").strip("`'")
        assert figure._mudplot_refs[int(mark)] == ("cite", "smith2024")
    finally:
        plt.close(figure)


@pytest.mark.parametrize("place", ["left", "center", "right"])
def test_horizontal_line_label_sits_just_above_at_the_named_place(render, place):
    plot = mp.plot({"x": X, "a": [1 + 0.1 * x for x in X]}).size(3.5, 2.6)
    plot.line("x", "a").hline(5, label="Limit", label_at=place).ylim(0, 8)
    figure = render(plot)
    renderer = drawn(figure)
    ax = figure.axes[0]
    box = _labels(ax, "line-label")["Limit"].get_window_extent(renderer)
    line = ax.transData.transform((0, 5))[1]
    assert 0 < (box.y0 - line) / figure.dpi * 72 < 4
    centre = (box.x0 + box.x1) / 2
    expected = {
        "left": box.width / 2 + ax.bbox.x0,
        "center": (ax.bbox.x0 + ax.bbox.x1) / 2,
        "right": ax.bbox.x1 - box.width / 2,
    }[place]
    assert centre == pytest.approx(expected, abs=figure.dpi * 6 / 72)
    assert ax.get_legend() is None


def test_vertical_line_label_moves_to_the_other_side_at_the_edge(render):
    plot = mp.plot({"x": X, "a": [1 + 0.1 * x for x in X]}).size(3.5, 2.6)
    plot.line("x", "a").ylim(0, 8).xlim(0, 10)
    plot.vline(3, label="Start", label_at="top").vline(9.8, label="End", label_at="top")
    figure = render(plot)
    drawn(figure)
    ax = figure.axes[0]
    labels = _labels(ax, "line-label")
    at = {x: ax.transData.transform((x, 0))[0] for x in (3, 9.8)}
    assert labels["Start"].get_window_extent().x0 > at[3]
    assert labels["End"].get_window_extent().x1 < at[9.8]
    assert set(_ink_under(figure, labels.values()).values()) == {0}


def test_line_label_and_curve_names_avoid_each_other(render):
    plot = _plot(_curves(3)).hline(5, label="Target", label_at="right")
    figure = render(plot)
    ax = figure.axes[0]
    labels = {**_labels(ax), **_labels(ax, "line-label")}
    assert set(labels) == {*NAMES[:3], "Target"}
    assert problems(figure) == []
    assert set(_ink_under(figure, labels.values()).values()) == {0}


def test_dropped_line_label_warns(render):
    plot = mp.plot({"x": X, "a": X}).line("x", "a").ylim(0, 8)
    plot.hline(20, label="Out of sight", label_at="left")
    with pytest.warns(UserWarning, match="'Out of sight'"):
        figure = render(plot, quiet=False)
    assert not _labels(figure.axes[0], "line-label")


def test_terminal_captions_name_directly_labelled_curves(capsys):
    from mudplot._terminal_view import show

    plot = _plot(_curves(2)).hline(5, label="Target", label_at="left")
    show(plot.panel_tags("(a)").spec, "text", width=60, height=20)
    output = capsys.readouterr().out
    assert "Panel 1 (a)" in output
    assert "Curves: Proposed, Baseline" in output
    assert "Lines: Target" in output


def test_a_name_at_a_line_keeps_its_link(tmp_path):
    plot = mp.plot({"x": X, "y": X}).line("x", "y")
    plot.hline(4, label="Limit", label_at="left", href="https://e.org/limit")
    plt.close(plot.save(tmp_path / "a.svg"))
    assert "https://e.org/limit" in (tmp_path / "a.svg").read_text()
