"""Where supplied bars stand, and marks that used to vanish."""

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import mudplot as mp
import numpy as np
import pytest


@pytest.fixture(autouse=True)
def _close():
    yield
    plt.close("all")


def _ticks(ax):
    return [t.get_text() for t in ax.get_xticklabels()]


def _centres(ax):
    return [round(p.get_x() + p.get_width() / 2, 6) for p in ax.patches]


def test_a_missing_height_keeps_its_category_in_table_order():
    data = {
        "c": ["Low", "Mid", "High"] * 2,
        "v": [1, None, 2, 2, 3, 4],
        "g": ["A"] * 3 + ["B"] * 3,
    }
    ax = mp.plot(data).bar("c", "v", group="g", geometry={}).render().axes[0]
    assert _ticks(ax) == ["Low", "Mid", "High"]
    assert [round(at) for at in _centres(ax)] == [0, 2, 0, 1, 2]


def test_empty_edge_categories_stay_in_view():
    data = {"c": ["Low", "Mid", "High"], "v": [None, 3, None]}
    ax = mp.plot(data).bar("c", "v", geometry={}).render().axes[0]
    low, high = ax.get_xlim()
    assert _ticks(ax) == ["Low", "Mid", "High"] and low < 0 and high > 2


@pytest.mark.parametrize("geometry", [None, {}])
@pytest.mark.parametrize("places", [[64, 128, 256, 512], [0.1, 0.2, 0.3, 0.4]])
def test_bars_on_numbers_are_as_wide_as_their_spacing_allows(places, geometry):
    data = {"x": places, "v": [1, 2, 3, 4]}
    ax = mp.plot(data).bar("x", "v", geometry=geometry).render().axes[0]
    spacing = np.diff(places).min()
    assert [p.get_width() for p in ax.patches] == pytest.approx([0.8 * spacing] * 4)


def test_every_facet_draws_bars_of_one_width():
    data = {"x": [1, 2, 10, 30], "v": [1, 2, 3, 4], "f": ["p", "p", "q", "q"]}
    figure = mp.plot(data).bar("x", "v").facet(col="f").render()
    widths = [p.get_width() for ax in figure.axes for p in ax.patches]
    assert widths == pytest.approx([0.8] * 4)


@pytest.mark.parametrize("kind", ["bar", "barplot", "countplot", "box", "violin"])
def test_groups_that_are_the_categories_stay_on_their_ticks(kind):
    data = {"m": ["Ours", "A", "B"] * 3, "v": [9, 8, 7, 8, 7, 6, 8.5, 7.5, 6.6]}
    plot = mp.plot({k: v[:3] for k, v in data.items()} if kind == "bar" else data)
    args = ("m",) if kind == "countplot" else ("m", "v")
    getattr(plot, kind)(*args, group="m")
    ax = plot.render().axes[0]
    if kind == "box":
        found = [float(np.mean(line.get_xdata())) for line in ax.lines]
        assert {round(at, 6) for at in found if at == at} == {0, 1, 2}
    elif kind == "violin":
        bodies = [c.get_paths()[0].vertices[:, 0] for c in ax.collections]
        assert {round((x.min() + x.max()) / 2, 6) for x in bodies} == {0, 1, 2}
    else:
        assert _centres(ax) == [0, 1, 2]
    assert len(set(ax.get_xticks())) == 3


@pytest.mark.parametrize("marker", [None, "s"])
def test_an_observation_between_gaps_is_drawn_as_a_dot(marker):
    data = {"x": [1, 2, 3, 4, 5], "y": [1, None, 4, None, 2]}
    ax = mp.plot(data).line("x", "y", marker=marker).render().axes[0]
    marked = [
        (x, y)
        for line in ax.lines
        if line.get_marker() not in ("None", None)
        for x, y in zip(line.get_xdata(), line.get_ydata(), strict=True)
        if y == y
    ]
    assert marked == [(1, 1), (3, 4), (5, 2)]
    assert len(ax.get_legend_handles_labels()[0]) == 0


def test_a_connected_curve_gets_no_extra_dots():
    ax = mp.plot({"x": [1, 2, 3], "y": [1, 4, 2]}).line("x", "y").render().axes[0]
    assert len(ax.lines) == 1


def test_error_bars_on_a_dark_fill_get_a_light_edge():
    data = {"c": ["a"], "v": [4], "e": [1]}

    def whites(fill):
        figure = mp.plot(data).bar("c", "v", yerr="e", color=fill).render()
        figure.canvas.draw()
        ax = figure.axes[0]
        (left, row), (right, _) = ax.transData.transform([(-0.3, 3.5), (0.3, 3.5)])
        pixels = np.asarray(figure.canvas.buffer_rgba())[::-1]
        crossing = pixels[int(row), int(left) : int(right), :3]
        return int((crossing.min(axis=1) > 200).sum())

    assert whites("#401050") > 0 and whites("#a0c0ff") == 0


@pytest.mark.parametrize("supplied", ["bar", "interval"])
def test_error_bars_of_one_panel_share_the_light_edge(supplied):
    data = {"c": ["a", "a"], "g": ["P", "Q"], "v": [4, 3], "e": [1, 1]}
    own = "e" if supplied == "bar" else None
    plot = mp.plot(data).bar("c", "v", group="g", yerr=own)
    if supplied == "interval":
        plot.interval("c", "v", yerr="e", group="g")
    plot.encoding(redundant_encoding=False)

    def whites(dark, pale):
        plot.series_styles({"P": {"color": dark}, "Q": {"color": pale}})
        figure = plot.render()
        figure.canvas.draw()
        pixels = np.asarray(figure.canvas.buffer_rgba())[::-1]
        found = []
        for center, height in ((-0.2, 3.5), (0.2, 2.5)):
            (left, row), (right, _) = figure.axes[0].transData.transform(
                [(center - 0.15, height), (center + 0.15, height)]
            )
            crossing = pixels[int(row), int(left) : int(right), :3]
            found.append(int((crossing.min(axis=1) > 200).sum()))
        return found

    assert min(whites("#401050", "#a0c0ff")) > 0
    assert whites("#90b0f0", "#a0c0ff") == [0, 0]


def test_an_error_bar_with_a_line_style_joins_its_points():
    data = {"x": [1, 2, 3], "y": [1, 3, 2], "e": [0.1] * 3}
    plain, joined = (
        mp.plot(data).errorbar("x", "y", yerr="e", line_style=style).render().axes[0]
        for style in (None, "--")
    )
    assert plain.containers[0].lines[0].get_linestyle() == "None"
    assert joined.containers[0].lines[0].get_linestyle() == "--"


def test_grid_lines_stay_below_the_bars():
    data = {"c": ["a", "b"], "v": [3, 4]}
    plot = mp.plot(data).theme("paper-grid").bar("c", "v")
    assert plot.render().axes[0].get_axisbelow() is True
