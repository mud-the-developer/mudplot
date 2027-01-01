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
            segments = [np.round(s, 6) for s in lines.get_segments() if len(s)]
            result.append([(a[0], a[1], b[1]) for a, b in segments])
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
    assert _ranges(ax) == [[(0, 0.5, 1.5)]]
    lower, upper = container.lines[1]  # no cap marks a bound that was not given
    assert np.isfinite([lower.get_ydata(), upper.get_ydata()]).sum() == 2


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


def _centres(ax):
    return sorted(round(p.get_x() + p.get_width() / 2, 6) for p in ax.patches)


def _places(ax):
    return sorted(at for series in _ranges(ax) for at, *_ in series)


def test_intervals_follow_the_bar_of_their_group_in_any_order():
    data = {"m": ["A", "B"] * 2, "d": [1, 2, 3, 4], "e": [0.1] * 4}
    data["g"] = ["x", "x", "y", "y"]
    plot = mp.plot(data).bar("m", "d", group="g", hue_order=["x", "y"])
    plot.interval("m", "d", yerr="e", group="g", hue_order=["y", "x"])
    ax = plot.render().axes[0]
    ends = {round(p.get_x() + p.get_width() / 2, 6): p.get_height() for p in ax.patches}
    shown = {at: (low + high) / 2 for s in _ranges(ax) for at, low, high in s}
    assert shown == pytest.approx(ends)


def test_intervals_of_one_of_several_groups_stand_on_its_bars():
    plot = mp.plot({**DATA, "d": [4, 3, 2, 5, 1, 6]}).bar("m", "d", group="g")
    plot.interval("m", "d", yerr="e", group="g", hue_order=["train"])
    ax = plot.render().axes[0]
    assert set(_places(ax)) < set(_centres(ax)) and len(_places(ax)) == 3


@pytest.mark.parametrize("geometry", [None, {}])
def test_a_group_without_any_bar_does_not_move_the_intervals(geometry):
    data = {"m": ["a", "b"] * 3, "d": [1, 2, None, None, 3, 4], "e": [0.1] * 6}
    data["g"] = ["x", "x", "gone", "gone", "y", "y"]
    plot = mp.plot(data).bar("m", "d", group="g", geometry=geometry)
    ax = plot.interval("m", "d", yerr="e", group="g").render().axes[0]
    assert _places(ax) == pytest.approx(_centres(ax))


def test_bars_of_another_column_do_not_space_the_intervals():
    data = {"x": [0, 1] * 2, "other": [0, 5] * 2, "y": [1, 2, 3, 4], "e": [0.1] * 4}
    data["g"] = ["a", "a", "b", "b"]
    plot = mp.plot(data).bar("other", "y", group="g", bar_width=2)
    ax = plot.interval("x", "y", yerr="e", group="g").render().axes[0]
    assert _places(ax) == [0, 0, 1, 1]


@pytest.mark.parametrize("on_bars", [True, False])
def test_dates_keep_their_spacing(on_bars):
    data = {"t": [0, 60] * 2, "y": [1, 2, 3, 4], "e": [0.1] * 4, "g": list("aabb")}
    plot = mp.plot(data)
    if on_bars:
        plot.bar("t", "y", group="g", geometry={}, bar_width=40)
    plot.interval("t", "y", yerr="e", group="g", dodge=None if on_bars else 0.5)
    start = "1970-01-01T00:00:00Z"
    plot.date_axis("x", unit="s", origin=start, timezone="UTC")
    ax = plot.render().axes[0]
    if on_bars:
        assert _places(ax) == pytest.approx(_centres(ax), abs=1e-6)
    else:
        first, second = (s[0][0] for s in _ranges(ax))
        assert (second - first) * 86400 == pytest.approx(30, abs=1)


def test_an_axis_without_any_group_stays_empty():
    data = {"m": ["a", "b"], "y": [1, 2], "e": [0.1, 0.1], "g": [None, None]}
    plot = mp.plot(data).bar("m", "y", group="g", geometry={})
    ax = plot.interval("m", "y", yerr="e", group="g").render().axes[0]
    assert _ranges(ax) == []


def test_bounds_keep_their_own_digits():
    data = {"m": ["a", "b"], "y": [1e18, 2e18], "lo": [1.0, 3.0], "hi": [3e18, 4e18]}
    plot = mp.plot(data).interval("m", "y", lower="lo", upper="hi")
    ax = plot.yscale("log").render().axes[0]
    assert [low for (_, low, _) in _ranges(ax)[0]] == [1.0, 3.0]
    (container,) = ax.containers
    assert list(container.lines[1][0].get_ydata()) == [1.0, 3.0]
    assert ax.get_ylim()[0] <= 1


@pytest.mark.parametrize("geometry", [{"bottom": 1}, {"multiple": "stack"}])
def test_an_estimate_that_no_bar_ends_at_keeps_its_marker(geometry):
    data = {"m": ["a", "b"] * 2, "y": [1, 2, 3, 4], "e": [0.1] * 4, "g": list("ppqq")}
    plot = mp.plot(data).bar("m", "y", group="g", geometry=geometry)
    ax = plot.interval("m", "y", yerr="e", group="g").render().axes[0]
    markers = {c.lines[0].get_marker() for c in ax.containers if hasattr(c, "lines")}
    assert "none" not in markers


def test_an_unnamed_category_without_a_value_is_left_out():
    data = {"m": ["a", ""], "y": [1, None], "e": [0.1, None]}
    plot = mp.plot(data).bar("m", "y", geometry={}).interval("m", "y", yerr="e")
    assert mp.validate(plot.spec) == []
    assert _names(plot.render().axes[0].xaxis) == ["a"]


def _ends(ax):
    return {
        (round(p.get_x() + p.get_width() / 2, 6), round(p.get_y() + p.get_height(), 6))
        for p in ax.patches
    }


def _estimates(ax):
    points = [c.lines[0].get_xydata() for c in ax.containers if hasattr(c, "lines")]
    return {(round(x, 6), round(y, 6)) for x, y in np.concatenate(points)}


SECONDS = {"unit": "s", "origin": "1970-01-01T00:00:00Z", "timezone": "UTC"}


@pytest.mark.parametrize(
    "data, second, dates",
    [
        # Raw layers take True and 1 for one group.
        ({"x": ["a", "a"], "g": [True, 1], "y": [2, 5]}, None, False),
        # Another layer piles up on the same bars.
        ({"x": [0, 0], "g": ["A", "B"], "y": [2, 5], "top": [1, 2]}, "top", False),
        # Text that is a number, of a group that is not drawn.
        (
            {"x": [0, 10, "20"], "g": ["A", "B", "C"], "y": [2, 5, 6]},
            None,
            False,
        ),
        # A date axis drops the first row before it orders the groups.
        ({"x": [0, 0, 0], "g": ["A", "B", "A"], "y": [None, 5, 2]}, None, True),
    ],
)
def test_every_estimate_stands_at_the_end_of_its_own_bar(data, second, dates):
    plot = mp.plot({**data, "e": [0.2] * len(data["x"])})
    chosen = {"group": "g", "hue_order": ["A", "B"] if "C" in data["g"] else None}
    plot.bar("x", "y", **chosen)
    if second:
        plot.bar("x", second, group="g", geometry={"bottom": "y"})
    plot.interval("x", "y", yerr="e", **chosen)
    if dates:
        plot.date_axis("x", **SECONDS)
    ax = plot.render().axes[0]
    assert len(_estimates(ax)) == 2 and _estimates(ax) <= _ends(ax)


def test_dates_as_their_own_groups_keep_bars_and_intervals_together():
    data = {"t": [0, 86400], "y": [2, 5], "e": [0.2, 0.3]}
    plot = mp.plot(data).bar("t", "y", group="t")
    plot.interval("t", "y", group="t", yerr="e").date_axis("x", **SECONDS)
    ax = plot.render().axes[0]
    assert _estimates(ax) == _ends(ax) == {(0, 2), (1, 5)}


def test_a_group_without_a_bar_stands_beside_the_others():
    data = {"x": ["k", "k"], "g": ["A", "B"], "y": [2, 5], "e": [0.2, 0.3]}
    plot = mp.plot(data).bar("x", "y", group="g", hue_order=["A"])
    ax = plot.interval("x", "y", group="g", yerr="e").render().axes[0]
    on_bar, alone = (c.lines[0] for c in ax.containers if hasattr(c, "lines"))
    assert on_bar.get_xdata()[0] == 0 and on_bar.get_marker() == "none"
    assert alone.get_xdata()[0] != 0 and alone.get_marker() != "none"


def test_bounds_without_an_estimate_are_not_drawn():
    data = {"x": list("abc"), "y": [1, None, 3], "lo": [0, -50, 2], "hi": [2, 50, 4]}
    plot = mp.plot(data).interval("x", "y", lower="lo", upper="hi", connect=True)
    ax = plot.render().axes[0]
    drawn = [low for _, low, _ in _ranges(ax)[0] if np.isfinite(low)]
    assert drawn == [0, 2] and ax.get_ylim()[1] < 10


def test_an_invisible_bar_does_not_stand_for_an_estimate():
    data = {"x": ["a", "b"], "y": [2, 3]}
    hidden = {"styles": [{"alpha": 0}, None]}
    for geometry, marker in ((hidden, "o"), ({}, "none")):
        plot = mp.plot(data).bar("x", "y", geometry=geometry).interval("x", "y")
        ax = plot.render().axes[0]
        assert ax.containers[-1].lines[0].get_marker() == marker


def test_only_drawn_groups_need_a_place_on_a_log_axis():
    data = {"x": [1, 10, 0], "y": [2, 3, 4], "g": ["A", "A", "B"]}
    plot = mp.plot(data).xscale("log").interval("x", "y", group="g", hue_order=["A"])
    assert _estimates(plot.render().axes[0]) == {(1, 2), (10, 3)}
    data["x"] = ["2025-01-01", "2025-01-02", "unknown"]
    plot = mp.plot(data).interval("x", "y", group="g", hue_order=["A"], dodge=0.2)
    assert mp.validate(plot.date_axis("x", timezone="UTC").spec) == []


@pytest.mark.parametrize(("scale", "x"), [("log", 0.1), ("logit", 0.9)])
def test_group_centres_must_fit_the_position_scale(scale, x):
    plot = mp.plot({"x": [x, x], "g": ["A", "B"], "y": [2, 3], "e": [0.1, 0.1]})
    plot.bar("x", "y", group="g").interval("x", "y", group="g", yerr="e")
    spec = plot.spec
    spec.panels[0].x.scale = scale
    assert any("endpoints" in issue for issue in mp.validate(spec))
    with pytest.raises(ValueError, match="endpoints"):
        mp.render(spec)


def test_an_ungrouped_row_does_not_determine_clock_spacing():
    def estimates(last):
        data = {"t": ["2025-01-01", "2025-01-02", last], "g": ["A", "B", None]}
        plot = mp.plot({**data, "y": [1, 2, 3]}).interval(
            "t", "y", group="g", dodge=0.2
        )
        return _estimates(plot.date_axis("x", timezone="UTC").render().axes[0])

    assert estimates("unknown") == estimates("2025-01-01T00:01:00Z")


def _marked(ax):
    """Places of the estimates that carry a marker."""
    (line,) = (c.lines[0] for c in ax.containers if hasattr(c, "lines"))
    if line.get_marker() == "none":
        return []
    return [float(x) for x in line.get_xdata()[line.get_markevery() or slice(None)]]


def test_a_marker_stays_wherever_no_bar_shows_the_estimate():
    # One second beside the bar, far from the origin of the axis.
    start = 1_700_000_000
    data = {"start": [start], "end": [start + 1], "y": [3]}
    plot = mp.plot(data).bar("start", "y").interval("end", "y")
    assert _marked(plot.render().axes[0]) == [start + 1]
    # A bar of height zero has no end to see, its neighbour has.
    data = {"x": ["a", "b"], "y": [0, 3]}
    plot = mp.plot(data).bar("x", "y", line_width=0).interval("x", "y")
    assert _marked(plot.render().axes[0]) == [0]


def test_raw_bars_keep_their_own_reading_of_groups_and_places():
    def places(**columns):
        plot = mp.plot(columns).bar("x", "y", group="g")
        return sorted(at for at, _ in _ends(plot.render().axes[0]))

    # No name and the name "None" are two groups.
    assert places(x=["a", "a"], g=[None, "None"], y=[2, 5]) == [-0.2, 0.2]
    # The text "NaN" is a missing number between numbers.
    found = places(x=["NaN", "1", "1"], g=["gone", "A", "B"], y=[3, 4, 5])
    assert found == [0.8, 1.2]
