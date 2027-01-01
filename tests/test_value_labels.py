"""Numbers written at supplied marks without hand-placed text."""

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import mudplot as mp
import pytest
from matplotlib.colors import to_hex
from mudplot import actions as A


@pytest.fixture(autouse=True)
def _close():
    yield
    plt.close("all")


def _labels(ax):
    return [t for t in ax.texts if t.get_visible() and t.get_text()]


def _boxes(figure, artists):
    renderer = figure.canvas.get_renderer()
    return [artist.get_window_extent(renderer) for artist in artists]


def _overlap(a, b):
    return min(a.x1, b.x1) - max(a.x0, b.x0) > 0.5 and (
        min(a.y1, b.y1) - max(a.y0, b.y0) > 0.5
    )


def _render(plot):
    figure = plot.render()
    figure.canvas.draw()
    return figure, figure.axes[0]


@pytest.mark.parametrize("kind", ["bar", "barh"])
@pytest.mark.parametrize("geometry", [None, {}])
def test_bar_labels_stand_beyond_the_bar_and_inside_the_axes(kind, geometry):
    if kind == "barh" and geometry is None:
        pytest.skip("horizontal bars always use native geometry")
    data = {"m": ["Ours", "CNN", "Drop"], "v": [91.25, 88, -20.5]}
    plot = mp.plot(data)
    getattr(plot, kind)("m", "v", geometry=geometry, value_labels=".1f%")
    figure, ax = _render(plot)
    texts = _labels(ax)
    assert [t.get_text() for t in texts] == ["91.2%", "88.0%", "\N{MINUS SIGN}20.5%"]
    frame = ax.get_window_extent()
    along = (lambda b: (b.x0, b.x1)) if kind == "barh" else (lambda b: (b.y0, b.y1))
    for label, bar, value in zip(
        _boxes(figure, texts), _boxes(figure, ax.patches), data["v"], strict=True
    ):
        (low, high), (start, end) = along(label), along(bar)
        assert low >= end if value > 0 else high <= start
        assert along(frame)[0] <= low and high <= along(frame)[1]


def test_fixed_limits_keep_the_label_readable_inside_its_bar():
    data = {"m": ["a", "b"], "v": [99.0, 30.0]}
    figure, ax = _render(
        mp.plot(data).bar("m", "v", value_labels=".0f", color="#102040").ylim(0, 100)
    )
    assert ax.get_ylim() == (0, 100)
    full, short = _labels(ax)
    bars = _boxes(figure, ax.patches)
    inside, outside = _boxes(figure, [full, short])
    assert bars[0].y0 < inside.y0 and inside.y1 < bars[0].y1
    assert to_hex(full.get_color()) == "#ffffff"
    assert outside.y0 > bars[1].y1


def test_crowded_group_labels_turn_instead_of_overlapping():
    groups = ["A", "B", "C"]
    data = {
        "c": [f"T{i}" for i in range(6)] * 3,
        "v": [80 + i / 3 for i in range(18)],
        "g": [g for g in groups for _ in range(6)],
    }
    figure, ax = _render(
        mp.plot(data).bar("c", "v", group="g", value_labels=".1f").legend(False)
    )
    texts = _labels(ax)
    assert len(texts) == 18 and {t.get_rotation() for t in texts} == {90}
    boxes = _boxes(figure, texts)
    assert not any(_overlap(a, b) for i, a in enumerate(boxes) for b in boxes[i + 1 :])


@pytest.mark.parametrize("supplied", ["own", "errorbar", "interval"])
def test_bar_labels_clear_the_error_bar_whoever_draws_it(supplied):
    data = {"c": ["a", "b"] * 2, "v": [3, 5, 4, 6], "e": [1, 0.5, 0.8, 1.2]}
    data["g"] = ["A", "A", "B", "B"]
    plot = mp.plot(data)
    if supplied == "own":
        plot.bar("c", "v", group="g", yerr="e", value_labels=True)
    elif supplied == "interval":
        plot.bar("c", "v", group="g", geometry={}, value_labels=True)
        plot.interval("c", "v", yerr="e", group="g")
    else:
        data["c"] = ["a", "b", "c", "d"]
        plot = mp.plot(data).bar("c", "v", geometry={}, value_labels=True)
        plot.errorbar("c", "v", yerr="e")
    figure, ax = _render(plot)
    texts = _labels(ax)
    bounds = dict(zip(map(str, data["v"]), data["e"], strict=True))
    assert sorted(t.get_text() for t in texts) == sorted(bounds)
    for text, box in zip(texts, _boxes(figure, texts), strict=True):
        name = text.get_text()
        cap = ax.transData.transform((0, float(name) + bounds[name]))[1]
        assert box.y0 > cap


def test_stacked_numbers_stay_in_their_own_segment():
    data = {"c": ["a", "b"] * 2, "v": [2, 3, 4, 0.05], "g": ["A", "A", "B", "B"]}
    plot = mp.plot(data).bar(
        "c", "v", group="g", geometry={"multiple": "stack"}, value_labels=".2f"
    )
    with pytest.warns(UserWarning, match=r"1 value label\(s\) do not fit"):
        figure, ax = _render(plot)
    texts = _labels(ax)
    assert [t.get_text() for t in texts] == ["2.00", "3.00", "4.00"]
    for box, bar in zip(
        _boxes(figure, texts), _boxes(figure, ax.patches), strict=False
    ):
        assert bar.y0 < box.y0 and box.y1 < bar.y1


@pytest.mark.parametrize("kind", ["bar", "barh"])
def test_numbers_of_bars_piled_up_by_hand_stay_in_their_own_segment(kind):
    data = {"c": ["a", "b"], "p": [2.1, 3], "q": [4, 2.2], "sum": [6.1, 5.2]}
    plot = mp.plot({**data, "r": [3, 3]}).size(4, 4)
    draw = getattr(plot, kind)
    draw("c", "p", label="P", value_labels=".1f")
    draw("c", "q", label="Q", geometry={"bottom": "p"}, value_labels=".1f")
    draw("c", "r", label="R", geometry={"bottom": "sum"}, value_labels=".1f")
    figure, ax = _render(plot)
    texts = _labels(ax)
    assert [t.get_text() for t in texts] == ["2.1", "3.0", "4.0", "2.2", "3.0", "3.0"]
    for box, bar in zip(_boxes(figure, texts), _boxes(figure, ax.patches), strict=True):
        assert bar.x0 < box.x0 and box.x1 < bar.x1
        assert bar.y0 < box.y0 and box.y1 < bar.y1
    assert not any(text.get_rotation() for text in texts)


def test_bars_side_by_side_or_from_one_zero_are_no_stack():
    data = {"c": ["a", "b"], "up": [2, 3], "down": [-1, -2], "from": [3, 4]}
    plot = mp.plot({**data, "more": [1, 1]}).bar("c", "up", value_labels=".0f")
    plot.bar("c", "down", value_labels=".0f")
    figure, ax = _render(plot)
    for box, bar in zip(
        _boxes(figure, _labels(ax)), _boxes(figure, ax.patches), strict=True
    ):
        assert box.y0 > bar.y1 or box.y1 < bar.y0


@pytest.mark.parametrize("kind", ["bar", "barh"])
def test_numbers_keep_off_the_ticks_of_a_frame(kind):
    plot = mp.plot({"c": ["a", "b"], "v": [30, 90]}).style("technical")
    getattr(plot, kind)("c", "v", value_labels=".0f")
    figure, ax = _render(plot)
    frame, pixel = ax.get_window_extent(), figure.dpi / 72
    ticks = (ax.xaxis if kind == "bar" else ax.yaxis).get_major_ticks()
    size = ticks[0].tick2line.get_markersize()
    for box in _boxes(figure, _labels(ax)):
        room = frame.y1 - box.y1 if kind == "bar" else frame.x1 - box.x1
        assert room >= size * pixel


def test_author_text_on_the_last_segment_names_the_whole_stack():
    data = {
        "c": ["a", "b"] * 2,
        "v": [2, 3, 4, 1],
        "g": ["A", "A", "B", "B"],
        "sum": [None, None, "6 s", "4 s"],
    }
    geometry = {"multiple": "stack", "labels": "sum"}
    figure, ax = _render(mp.plot(data).bar("c", "v", group="g", geometry=geometry))
    tops = _boxes(figure, ax.patches)[2:]
    for box, bar in zip(_boxes(figure, _labels(ax)), tops, strict=True):
        assert box.y0 > bar.y1


@pytest.mark.parametrize("kind", ["line", "scatter", "errorbar"])
def test_point_labels_avoid_curves_and_each_other(kind):
    x = list(range(6)) * 2
    data = {
        "x": x,
        "y": [v * v / 4 for v in x[:6]] + [v * v / 4 + 1.2 for v in x[:6]],
        "g": ["A"] * 6 + ["B"] * 6,
    }
    plot = mp.plot(data).size(5, 3.5)
    getattr(plot, kind)("x", "y", group="g", value_labels=".1f")
    figure, ax = _render(plot.legend(False))
    texts = _labels(ax)
    assert len(texts) == 12
    boxes = _boxes(figure, texts)
    assert not any(_overlap(a, b) for i, a in enumerate(boxes) for b in boxes[i + 1 :])
    frame = ax.get_window_extent()
    assert all(frame.y0 <= b.y0 and b.y1 <= frame.y1 for b in boxes)


def test_missing_values_have_no_label_and_integers_keep_their_digits():
    data = {"c": ["a", "b", "c"], "v": [9007199254740993, None, 12]}
    _, ax = _render(mp.plot(data).bar("c", "v", geometry={}, value_labels=True))
    assert [t.get_text() for t in _labels(ax)] == ["9007199254740993", "12"]


def test_linked_panels_make_room_together():
    data = {"c": ["a", "b"] * 2, "v": [3, 5, 4, 9], "f": ["p", "p", "q", "q"]}
    plot = mp.plot(data).bar("c", "v", geometry={}, value_labels=True).size(6, 2.5)
    figure = plot.facet(col="f").render()
    first, second = figure.axes
    assert first.get_ylim() == second.get_ylim()
    label = _boxes(figure, _labels(second))[1]
    assert label.y1 <= second.get_window_extent().y1


def test_labels_refuse_what_they_cannot_say():
    data = {"c": ["a", "b"], "v": [1, 2], "t": [0.0, 1.0]}
    polar = mp.plot(data).bar("t", "v", value_labels=True)
    polar.dispatch(A.SetProjection("polar"))
    bad = mp.plot(data).bar("c", "v", value_labels="{:.1f}")
    for plot, message in (
        (polar, "need a 2d panel"),
        (bad, "label_format must be"),
    ):
        assert any(message in issue for issue in mp.validate(plot.spec))
    with pytest.raises(ValueError, match="not both"):
        mp.plot(data).bar("c", "v", geometry={"value_format": "g"}, value_labels=True)
