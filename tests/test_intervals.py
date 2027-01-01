"""Supplied estimates and bounds beside categories, positions and bars."""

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


DATA = {
    "m": ["Ours", "CNN", "Linear"] * 2,
    "d": [0.4, -0.2, -0.5, 0.3, -0.1, -0.3],
    "lo": [0.2, -0.3, -0.8, 0.1, -0.2, -0.5],
    "hi": [0.5, 0.0, -0.3, 0.6, 0.1, -0.2],
    "e": [0.1] * 6,
    "g": ["test"] * 3 + ["train"] * 3,
}


def _ranges(ax):
    """Supplied ranges per drawn series: ``[(position, low, high), ...]``."""
    result = []
    for container in ax.containers:
        for lines in getattr(container, "lines", (None, None, ()))[2]:
            result.append(
                [(a[0], a[1], b[1]) for a, b in np.round(lines.get_segments(), 6)]
            )
    return result


def _names(axis):
    return [t.get_text() for t in axis.get_ticklabels()]


def test_bounds_are_absolute_and_drawn_at_their_category():
    one = {name: values[:3] for name, values in DATA.items()}
    ax = mp.plot(one).interval("m", "d", lower="lo", upper="hi").render().axes[0]
    assert _names(ax.xaxis) == ["Ours", "CNN", "Linear"]
    assert _ranges(ax) == [[(0, 0.2, 0.5), (1, -0.3, 0.0), (2, -0.8, -0.3)]]


def test_a_forest_plot_reads_down_the_page_in_table_order():
    one = {name: values[:3] for name, values in DATA.items()}
    ax = mp.plot(one).interval("m", "d", yerr="e", orient="h").render().axes[0]
    pixels = {
        text.get_text(): ax.transData.transform((0, at))[1]
        for text, at in zip(ax.get_yticklabels(), ax.get_yticks(), strict=True)
    }
    assert pixels["Ours"] > pixels["CNN"] > pixels["Linear"]
    order = ["Linear", "Ours"]
    plot = mp.plot(one).interval("m", "d", yerr="e", orient="h", order=order)
    ax = plot.render().axes[0]
    (points,) = [c.lines[0] for c in ax.containers]
    shown = sorted(zip(points.get_ydata(), points.get_xdata(), strict=True))
    assert [value for _, value in shown][::-1] == [-0.5, 0.4]


def test_groups_of_a_category_stand_side_by_side_but_numbers_keep_their_place():
    named = mp.plot(DATA).interval("m", "d", yerr="e", group="g").render().axes[0]
    first, second = ([at for at, *_ in series] for series in _ranges(named))
    assert all(a < round(a) < b for a, b in zip(first, second, strict=True))
    numbers = {**DATA, "m": [1, 2, 4] * 2}
    plain = mp.plot(numbers).interval("m", "d", yerr="e", group="g").render().axes[0]
    assert [[at for at, *_ in s] for s in _ranges(plain)] == [[1, 2, 4]] * 2
    moved = mp.plot(numbers).interval("m", "d", yerr="e", group="g", dodge=0.2)
    left, right = ([at for at, *_ in s] for s in _ranges(moved.render().axes[0]))
    assert np.subtract(right, left) == pytest.approx([0.2] * 3)


@pytest.mark.parametrize("bars_first", [True, False])
@pytest.mark.parametrize("geometry", [None, {}])
@pytest.mark.parametrize("places", [["Ours", "CNN", "Linear"], [1, 2, 4]])
def test_intervals_stand_on_the_bars_of_their_group(places, geometry, bars_first):
    data = {**DATA, "m": places * 2, "d": [4, 3, 2, 5, 1, 6]}
    plot = mp.plot(data)
    steps = [
        lambda: plot.bar("m", "d", group="g", geometry=geometry),
        lambda: plot.interval("m", "d", yerr="e", group="g"),
    ]
    for step in steps if bars_first else reversed(steps):
        step()
    ax = plot.render().axes[0]
    centres = sorted(round(p.get_x() + p.get_width() / 2, 6) for p in ax.patches)
    assert sorted(at for s in _ranges(ax) for at, *_ in s) == pytest.approx(centres)
    # The bars already name the groups, and their end already marks the value.
    assert [t.get_text() for t in ax.get_legend().get_texts()] == ["test", "train"]
    assert all(
        c.lines[0].get_marker() == "none" for c in ax.containers if hasattr(c, "lines")
    )


def test_a_missing_bound_pair_leaves_the_point_alone():
    data = {"m": ["a", "b"], "d": [1, 2], "lo": [0.5, None], "hi": [1.5, None]}
    ax = mp.plot(data).interval("m", "d", lower="lo", upper="hi").render().axes[0]
    (container,) = ax.containers
    assert list(container.lines[0].get_ydata()) == [1, 2]
    assert _ranges(ax)[0][1] == (1, 2, 2)


def test_connected_estimates_break_where_a_category_is_missing():
    data = {"m": ["a", "b", "c", "d"], "d": [1, None, 2, 3]}
    ax = mp.plot(data).interval("m", "d", connect=True).render().axes[0]
    (container,) = ax.containers
    y = container.lines[0].get_ydata()
    assert np.isnan(y).tolist() == [False, True, False, False]


def test_facets_share_the_category_slots():
    data = {**DATA, "g": ["p"] * 2 + ["q"] * 4}
    figure = mp.plot(data).interval("m", "d", yerr="e").facet(col="g").render()
    assert all(_names(ax.xaxis) == ["Ours", "CNN", "Linear"] for ax in figure.axes)


def test_date_positions_use_the_clock():
    data = {"day": ["2024-01-01", "2024-03-01"], "d": [1, 2], "e": [0.1, 0.2]}
    plot = mp.plot(data).interval("day", "d", yerr="e")
    ax = plot.date_axis("x", timezone="UTC").render().axes[0]
    (series,) = _ranges(ax)
    assert series[1][0] - series[0][0] == 60


@pytest.mark.parametrize(
    "change, message",
    [
        ({"lower": "lo"}, "both y_lower and y_upper"),
        ({"lower": "hi", "upper": "lo"}, "outside the bounds"),
        ({"lower": "lo", "upper": "hi", "yerr": "e"}, "either y_lower/y_upper or yerr"),
        ({"yerr": "d"}, "must not be negative"),
        ({"yerr": "m"}, "finite numbers"),
        ({"dodge": 1.5}, "fraction in"),
        ({"order": ["Nope"]}, "matches no category"),
        ({"xerr": "e"}, "not other errors"),
    ],
)
def test_contradicting_intervals_are_refused_with_a_reason(change, message):
    with pytest.raises(ValueError, match=message):
        mp.plot(DATA).interval("m", "d", **change)


def test_intervals_survive_a_saved_file_and_stay_out_of_other_figures(tmp_path):
    plot = mp.plot(DATA).interval("m", "d", yerr="e", orient="h", group="g")
    mp.save_spec(plot.spec, tmp_path / "f.mplot.json")
    assert mp.load_spec(tmp_path / "f.mplot.json") == plot.spec
    assert mp.apply(plot.action_log) == plot.spec
    assert "interval" not in mp.plot(DATA).errorbar("m", "d", yerr="e").to_json()
