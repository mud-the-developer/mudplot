import math

import matplotlib.pyplot as plt
import mudplot as mp
import numpy as np
import pytest
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.colors import to_rgba
from matplotlib.patches import Rectangle, Wedge


@pytest.mark.parametrize("kind", ["raw", "bar", "barh", "barplot", "countplot"])
def test_paper_bars_separate_series_and_match_their_print_keys(kind):
    data = {"x": [1, 2, 1, 2], "y": [5, 6, 7, 8], "g": ["A", "A", "B", "B"]}
    plot = mp.plot(data).style("technical").palette(profile="mono-pattern")
    if kind == "countplot":
        plot.countplot("x", group="g", orient="h")
    elif kind == "barplot":
        plot.barplot("x", "y", group="g", errorbar=None)
    elif kind == "raw":
        plot.bar("x", "y", group="g")
    else:
        getattr(plot, kind)("x", "y", group="g", geometry={})
    figure = plot.render()
    try:
        ax = figure.axes[0]
        a, b = ax.containers
        horizontal = kind in {"barh", "countplot"}

        def start(rect):
            return rect.get_y() if horizontal else rect.get_x()

        width = a[0].get_height() if horizontal else a[0].get_width()
        within = start(b[0]) - start(a[0]) - width
        between = start(a[1]) - start(b[0]) - width
        assert 0 < within < width
        assert start(b[1]) - start(a[1]) - width == pytest.approx(within)
        assert between > within
        legend = ax.get_legend()
        assert legend is not None
        keys = legend.get_patches()
        for bars, key, hatch in zip((a, b), keys, ("", "//"), strict=True):
            for mark in (*bars, key):
                assert mark.get_facecolor() == to_rgba("#848484")
                assert mark.get_edgecolor() == to_rgba("black")
                assert mark.get_linewidth() == 0.8
                assert (mark.get_hatch() or "") == hatch
    finally:
        plt.close(figure)


@pytest.mark.parametrize("dpi", [100, 300])
def test_dodged_bar_gaps_keep_equal_white_coverage_on_the_pixel_grid(dpi):
    data = {"x": [1, 2, 3] * 2, "y": [1] * 6, "g": ["A"] * 3 + ["B"] * 3}
    plot = mp.plot(data).size(3.5, 2.25).legend(False).xlim(0.5, 3.5).ylim(0, 2)
    plot.bar("x", "y", group="g", geometry={}).palette(colors=["#000000"])
    figure = plot.render()
    try:
        figure.set_dpi(dpi)
        canvas = FigureCanvasAgg(figure)
        canvas.draw()
        ax = figure.axes[0]
        a, b = ax.containers
        y = int(ax.transData.transform((1, 0.5))[1])
        row = np.asarray(canvas.buffer_rgba())[::-1, :, 0][y]
        # Black bars on white: include fractional coverage at both edges.
        coverage = []
        for left, right in zip(a, b, strict=True):
            lo = left.get_window_extent().x1
            hi = right.get_window_extent().x0
            white = row[math.floor(lo) : math.ceil(hi)].sum() / 255
            expected = hi - lo - left.get_linewidth() * dpi / 72
            assert white == pytest.approx(expected, abs=0.25)
            coverage.append(white)
        assert min(coverage) > 1
        assert max(coverage) - min(coverage) < 0.25
    finally:
        plt.close(figure)


def test_native_row_outlines_override_the_layer_without_shrinking_overlaid_bars():
    plot = mp.plot({"x": [1, 1], "y": [4, 3], "g": ["A", "B"]}).bar(
        "x",
        "y",
        group="g",
        edge_color="red",
        line_width=2,
        geometry={
            "multiple": "layer",
            "styles": [{"edge_color": "blue"}, {"line_width": 0, "hatch": ""}],
        },
    )
    figure = plot.render()
    try:
        ax = figure.axes[0]
        a, b = ax.patches
        assert isinstance(a, Rectangle) and isinstance(b, Rectangle)
        assert [a.get_width(), b.get_width()] == pytest.approx([0.8, 0.8])
        assert a.get_edgecolor() == to_rgba("blue") and a.get_linewidth() == 2
        assert b.get_linewidth() == 0 and not b.get_hatch()
        legend = ax.get_legend()
        assert legend is not None and legend.get_patches()[1].get_linewidth() == 0
    finally:
        plt.close(figure)


def test_empty_row_fill_does_not_gain_an_outline_or_hide_the_legend_key():
    plot = mp.plot({"x": [1, 2, 3], "y": [4, 2, 3]}).bar(
        "x",
        "y",
        label="Measurements",
        geometry={
            "styles": [
                {"color": "none"},
                None,
                {"color": "none", "edge_color": "red"},
            ]
        },
    )
    figure = plot.render()
    try:
        ax = figure.axes[0]
        hidden, shown, hollow = ax.patches
        assert hidden.get_facecolor() == hidden.get_edgecolor() == to_rgba("none")
        assert hollow.get_edgecolor() == to_rgba("red")
        legend = ax.get_legend()
        assert legend is not None
        key = legend.get_patches()[0]
        assert key.get_facecolor() == shown.get_facecolor()
        assert key.get_edgecolor() == shown.get_edgecolor() == to_rgba("black")
    finally:
        plt.close(figure)


def test_horizontal_signed_stack_alignment_uses_original_row_heights():
    data = {
        "lane": [True, 1, True, 1, True, 1],
        "delta": [2, -3, 4, -2, -1, 5],
        "group": ["A", "A", "B", "B", "C", "C"],
        "baseline": [10, 20, 10, 20, 10, 20],
    }
    style = mp.ComponentStyleSpec(color="#a44a3f", hatch="/", line_width=1.4)
    p = (
        mp.plot(data)
        .size(8, 5)
        .xlim(8, 28)
        .barh(
            "lane",
            "delta",
            group="group",
            bar_width=0.5,
            geometry=mp.BarGeometrySpec(
                bottom="baseline",
                align="edge",
                multiple="stack",
                styles=[None, None, style, None, None, None],
                value_format=".1f",
            ),
        )
    )
    figure = p.render()
    try:
        ax = figure.axes[0]
        patches = [m for c in ax.containers for m in c.patches]
        assert [
            (r.get_x(), r.get_y(), r.get_width(), r.get_height()) for r in patches
        ] == [
            (10, 0, 2, 0.5),
            (20, 1, -3, 0.5),
            (12, 0, 4, 0.5),
            (17, 1, -2, 0.5),
            (10, 0, -1, 0.5),
            (20, 1, 5, 0.5),
        ]
        assert list(ax.get_yticks()) == [0.25, 1.25]
        assert [t.get_text() for t in ax.get_yticklabels()] == ["True", "1"]
        assert [item.get_text() for item in ax.texts] == [
            "2.0",
            "-3.0",
            "4.0",
            "-2.0",
            "-1.0",
            "5.0",
        ]
        assert (
            patches[2].get_facecolor() == to_rgba("#a44a3f")
            and patches[2].get_hatch() == "/"
        )
        assert p.spec.data.columns == data and mp.apply(p.action_log) == p.spec
    finally:
        plt.close(figure)
    before = p.to_json()
    history = p.action_log
    from mudplot.actions import SetData

    with pytest.raises(ValueError, match="same explicit bottom"):
        p.dispatch(SetData({**data, "baseline": [10, 20, 11, 20, 10, 20]}))
    assert p.to_json() == before and p.action_log == history


def test_vertical_bar_native_edge_alignment_and_nonstatistical_labels():
    data = {
        "pos": [1, 4],
        "height": [3, 2],
        "baseline": [2, 5],
        "labels": ["initial", "repeat"],
    }
    p = mp.plot(data).bar(
        "pos",
        "height",
        bar_width=0.75,
        geometry={"align": "edge", "bottom": "baseline", "labels": "labels"},
    )
    fig = p.render()
    try:
        ax = fig.axes[0]
        assert [
            (v.get_x(), v.get_y(), v.get_width(), v.get_height()) for v in ax.patches
        ] == [(1, 2, 0.75, 3), (4, 5, 0.75, 2)]
        assert [t.get_text() for t in ax.texts] == ["initial", "repeat"]
        assert [t.xy for t in ax.texts] == [(1.375, 5), (4.375, 7)]
    finally:
        plt.close(fig)


@pytest.mark.parametrize("kind", ["barh", "bar"])
def test_partial_bar_layers_share_ticks_and_center_edge_groups(kind):
    data = {"cat": ["A", "B"], "left": [4, 7], "right": [None, 9]}
    p = mp.plot(data)
    add = getattr(p, kind)
    add("cat", "left", geometry={"align": "center"})
    add("cat", "right", geometry={"align": "edge"}, bar_width=0.5)
    fig = p.render()
    try:
        ax = fig.axes[0]
        horizontal = kind == "barh"
        axis = ax.yaxis if horizontal else ax.xaxis
        assert list(axis.get_ticklocs()) == [0, 1]
        assert [t.get_text() for t in axis.get_ticklabels()] == ["A", "B"]
        assert [
            r.get_y() + r.get_height() / 2
            if horizontal
            else r.get_x() + r.get_width() / 2
            for r in ax.patches
        ] == pytest.approx([0, 1, 1])
    finally:
        plt.close(fig)


def test_shared_barh_domain_preserves_typed_order_native_positions_and_y2():
    data = {
        "cat": [True, 1, "1"],
        "n": [7, 11, 19],
        "first": [None, 5, None],
        "all": [3, 4, 5],
        "other": ["east", "west", "east"],
    }
    p = mp.plot(data).size(8, 5).layout(1, 2).share(y="all")
    p.barh("cat", "first", geometry={"align": "edge"}, bar_width=0.5)
    p.barh("cat", "all", panel=1).barh("n", "all", panel=1)
    p.secondary_yaxis("Other categories").barh("other", "all", axis="y2")
    fig = p.render()
    try:
        first, second = [ax for ax in fig.axes if hasattr(ax, "_mudplot_panel")]
        twin = first._mudplot_secondary_axis
        # Source order, although the first and last category lack a value here.
        assert [t.get_text() for t in first.get_yticklabels()] == ["True", "1", "1"]
        assert list(second.get_yticks()) == [0.25, 1.25, 2.25]
        assert [
            r.get_y() + r.get_height() / 2 for r in second.patches
        ] == pytest.approx([0.25, 1.25, 2.25, 7, 11, 19])
        assert [t.get_text() for t in twin.get_yticklabels()] == ["east", "west"]
        assert list(twin.get_yticks()) == [0, 1]
    finally:
        plt.close(fig)


@pytest.mark.parametrize("share,expected", [("all", [1, 2]), ("none", [0, 1])])
def test_faceted_vertical_bar_positions_follow_actual_x_sharing(share, expected):
    data = {"c": ["A", "B", "B", "C"], "v": [2, 3, 4, 5], "f": ["p", "p", "q", "q"]}
    p = mp.plot(data).bar("c", "v", geometry={}).facet(col="f", share_x=share)
    fig = p.render()
    try:
        second = fig.axes[1]
        assert [r.get_x() + r.get_width() / 2 for r in second.patches] == pytest.approx(
            expected
        )
        labels = ["A", "B", "C"] if share == "all" else ["B", "C"]
        assert [t.get_text() for t in second.get_xticklabels()] == labels
    finally:
        plt.close(fig)


@pytest.mark.parametrize("raw_first", [False, True])
def test_raw_series_share_supplied_bar_positions_and_add_categories(raw_first):
    data = {
        "c": ["A", "B", "unused", None],
        "a": ["B", "A", "C", None],
        "height": [2, 7, None, 4],
        "v": [2, 7, 3, 4],
    }
    p = mp.plot(data)
    if not raw_first:
        p.bar("c", "height", geometry={}, label="supplied")
    p.line("a", "v").scatter("a", "v").bar("a", "v", label="raw")
    if raw_first:
        p.bar("c", "height", geometry={}, label="supplied")
    fig = p.render()
    try:
        FigureCanvasAgg(fig).draw()
        ax = fig.axes[0]
        # A named category keeps its slot although its height is missing.
        assert list(ax.get_xticks()) == [0, 1, 2, 3]
        names = [t.get_text() for t in ax.get_xticklabels()]
        assert names == ["A", "B", "unused", "C"]
        centers = {
            b.get_label(): [r.get_x() + r.get_width() / 2 for r in b.patches]
            for b in ax.containers
        }
        assert centers["supplied"] == pytest.approx([0, 1])
        assert centers["raw"][:3] == pytest.approx([1, 0, 3])
        assert math.isnan(centers["raw"][3])
        coordinates = ax.lines[0].get_xdata()
        assert list(coordinates[:3]) == [1, 0, 3]
        assert math.isnan(coordinates[3])
        offsets = ax.collections[0].get_offsets()
        assert offsets[:3, 0].tolist() == [1, 0, 3]
        assert offsets.mask[3, 0]
    finally:
        plt.close(fig)


def test_barless_shared_panel_and_twin_use_supplied_x_domain():
    data = {
        "c": ["A", "B", None],
        "a": ["B", "C", "A"],
        "v": [2, 7, 3],
        "t": ["2026-01-01", "2026-01-02", "2026-01-11"],
    }
    p = mp.plot(data).size(8, 5).layout(1, 2).share(x="all")
    p.secondary_yaxis("Time").date_axis("y2", timezone="UTC")
    p.line("a", "t", axis="y2").bar("c", "v", geometry={}, panel=1)
    fig = p.render()
    try:
        first, second = [ax for ax in fig.axes if hasattr(ax, "_mudplot_panel")]
        line = first._mudplot_secondary_axis.lines[0]
        assert list(line.get_xdata()) == [1, 2, 0]
        assert list(line.get_ydata()) == [20454, 20455, 20464]
        assert not first.patches
        for ax in (first, second):
            assert [t.get_text() for t in ax.get_xticklabels()] == ["A", "B", "C"]
    finally:
        plt.close(fig)


def test_horizontal_raw_line_uses_only_its_supplied_y2_domain():
    data = {"c": ["A", "B", None], "a": ["B", "", "A"], "v": [2, 7, 3]}
    p = mp.plot(data).secondary_yaxis("Categories")
    p.line("a", "v", orient="h").line("a", "v", orient="h", axis="y2")
    p.barh("c", "v", geometry={"align": "edge"}, bar_width=0.5, axis="y2")
    fig = p.render()
    try:
        ax = fig.axes[0]
        twin = ax._mudplot_secondary_axis
        assert list(ax.lines[0].get_ydata()) == [0, 1, 2]
        assert [t.get_text() for t in ax.get_yticklabels()] == ["B", "", "A"]
        assert list(twin.lines[0].get_ydata()) == [1.25, 2.25, 0.25]
        assert list(twin.get_yticks()) == [0.25, 1.25, 2.25]
        assert [t.get_text() for t in twin.get_yticklabels()] == ["A", "B", ""]
    finally:
        plt.close(fig)


@pytest.mark.parametrize("share,expected", [("all", [1.25, 3.25]), ("none", [1, 5])])
def test_raw_numeric_subset_uses_typed_slots_only_on_its_domain(share, expected):
    data = {
        "c": [True, 1, "1", 1, 5],
        "v": [2, 3, 4, 5, 6],
        "n": [7, 11, 19, 11, 19],
        "f": ["a", "a", "a", "b", "b"],
    }
    p = (
        mp.plot(data)
        .bar("c", "v", geometry={"align": "edge"}, bar_width=0.5)
        .facet(col="f", share_x=share)
    )
    p.line("c", "v").line("c", "v", panel=1).line("n", "v", panel=1)
    fig = p.render()
    try:
        first, second = fig.axes
        assert list(first.lines[0].get_xdata()) == [0.25, 1.25, 2.25]
        assert [t.get_text() for t in first.get_xticklabels()][:3] == ["True", "1", "1"]
        assert list(second.lines[0].get_xdata()) == expected
        assert list(second.lines[1].get_xdata()) == [11, 19]
    finally:
        plt.close(fig)


@pytest.mark.parametrize("raw_first", [False, True])
def test_numeric_looking_text_uses_supplied_bar_slots_across_columns(raw_first):
    data = {
        "c": ["01", "02", None, None],
        "k": ["02", "01", "03", None],
        "n": [7, 11, 13, 17],
        "height": [2, 7, 4, 5],
        "v": [2, 7, 3, 4],
    }
    p = mp.plot(data)

    def supplied():
        p.bar(
            "c",
            "height",
            geometry={"align": "edge"},
            bar_width=0.5,
            label="supplied",
        )

    if not raw_first:
        supplied()
    p.line("k", "v").scatter("k", "v").bar("k", "v", label="raw").line("n", "v")
    if raw_first:
        supplied()
    fig = p.render()
    try:
        FigureCanvasAgg(fig).draw()
        ax = fig.axes[0]
        # "03" is a new category after the supplied ones, never the number 3.
        assert list(ax.get_xticks()) == [0.25, 1.25, 2.25]
        assert [t.get_text() for t in ax.get_xticklabels()] == ["01", "02", "03"]
        centers = {
            b.get_label(): [r.get_x() + r.get_width() / 2 for r in b.patches]
            for b in ax.containers
        }
        assert centers["supplied"] == pytest.approx([0.25, 1.25])
        assert centers["raw"][:3] == pytest.approx([1.25, 0.25, 2.25])
        assert math.isnan(centers["raw"][3])
        text_line, number_line = ax.lines
        assert list(text_line.get_xdata()[:3]) == [1.25, 0.25, 2.25]
        assert math.isnan(text_line.get_xdata()[3])
        offsets = ax.collections[0].get_offsets()
        assert offsets[:3, 0].tolist() == [1.25, 0.25, 2.25]
        assert offsets.mask[3, 0]
        assert list(number_line.get_xdata()) == [7, 11, 13, 17]
    finally:
        plt.close(fig)


def test_numeric_looking_text_reaches_shared_and_twin_bar_slots():
    data = {"c": ["01", "02", None], "k": ["02", "03", "01"], "v": [2, 7, 3]}
    p = mp.plot(data).size(8, 5).layout(1, 2).share(x="all")
    p.secondary_yaxis("Second")
    p.line("k", "v", axis="y2").bar("c", "v", geometry={}, panel=1)
    fig = p.render()
    try:
        first, second = [ax for ax in fig.axes if hasattr(ax, "_mudplot_panel")]
        line = first._mudplot_secondary_axis.lines[0]
        assert list(line.get_xdata()) == [1, 2, 0]
        assert [r.get_x() + r.get_width() / 2 for r in second.patches] == [0, 1]
        for ax in (first, second):
            assert [t.get_text() for t in ax.get_xticklabels()] == ["01", "02", "03"]
    finally:
        plt.close(fig)


@pytest.mark.parametrize("bridge_first", [True, False])
def test_other_numeric_text_stays_numeric_in_either_layer_order(bridge_first):
    data = {"c": ["01", "02"], "bridge": ["02", "05"], "d": ["05", "06"], "v": [2, 7]}
    p = mp.plot(data).bar("c", "v", geometry={})
    columns = ("bridge", "d") if bridge_first else ("d", "bridge")
    for column in columns:
        p.line(column, "v", label=column)
    fig = p.render()
    try:
        ax = fig.axes[0]
        lines = {line.get_label(): list(line.get_xdata()) for line in ax.lines}
        assert lines == {"bridge": [1, 2], "d": [5, 6]}
        assert [r.get_x() + r.get_width() / 2 for r in ax.patches] == [0, 1]
        assert [t.get_text() for t in ax.get_xticklabels()] == ["01", "02", "05"]
    finally:
        plt.close(fig)


def test_shared_peer_without_bars_keeps_category_ticks_and_explicit_limits():
    p = mp.plot({"cat": ["A", "B", "C"], "v": [2, 5, 3]}).layout(1, 2).share(x="all")
    p.secondary_yaxis("Height").bar("cat", "v", geometry={}, axis="y2")
    p.xlim(0.25, 1.5)
    fig = p.render()
    try:
        panels = [ax for ax in fig.axes if hasattr(ax, "_mudplot_panel")]
        assert not panels[1].patches
        for ax in panels:
            assert ax.get_xlim() == pytest.approx([0.25, 1.5])
            assert [t.get_text() for t in ax.get_xticklabels()] == ["A", "B", "C"]
    finally:
        plt.close(fig)


def test_dodged_edge_bars_and_centered_overlay_respect_custom_ticks():
    data = {
        "c": ["A", "B", "A", "B"],
        "g": ["u", "u", "v", "v"],
        "height": [1, 2, 3, 4],
        "overlay": [None, 5, None, None],
    }
    p = mp.plot(data).bar("c", "height", group="g", geometry={"align": "edge"})
    p.bar("c", "overlay", geometry={}).ticks(
        "x",
        {
            "locator": {"kind": "fixed", "values": [0.4, 1.4]},
            "formatter": {"kind": "fixed", "labels": ["Left", "Right"]},
        },
    )
    p.line("c", "height").xlim(1.6, -0.2)
    fig = p.render()
    try:
        ax = fig.axes[0]
        # Edge alignment fixes the leading edge of each slot, not the bar centre.
        bars = [r for r in ax.patches if isinstance(r, Rectangle)]
        assert [r.get_x() for r in bars[:4]] == pytest.approx([0, 1, 0.4, 1.4])
        overlay = bars[4]
        assert overlay.get_x() + overlay.get_width() / 2 == pytest.approx(1.4)
        assert [text.get_text() for text in ax.get_xticklabels()] == ["Left", "Right"]
        assert list(ax.lines[0].get_xdata()) == [0.4, 1.4, 0.4, 1.4]
        assert ax.get_xlim() == pytest.approx([1.6, -0.2])
    finally:
        plt.close(fig)


def test_category_limit_is_per_layer_not_per_axis():
    p = (
        mp.plot(
            {
                "a": [f"a{i}" for i in range(33)],
                "b": [f"b{i}" for i in range(33)],
                "v": [1] * 33,
            }
        )
        .barh("a", "v")
        .barh("b", "v")
    )
    fig = p.render()
    try:
        assert list(fig.axes[0].get_yticks()) == list(range(66))
    finally:
        plt.close(fig)


def test_pie_uses_native_wedges_and_original_raw_annotations():
    raw = {"names": ["A", "B", "C"], "v": [2, 3, 5]}
    style = mp.ComponentStyleSpec(color="#5494ad", edge_color="white", line_width=2.0)
    p = (
        mp.plot(raw)
        .size(7, 6)
        .pie(
            "names",
            "v",
            geometry=mp.PieGeometrySpec(
                start_angle=90,
                counterclock=False,
                radius=1.2,
                center=[0.1, -0.2],
                width=0.42,
                explode=[0, 0.08, 0],
                styles=[style, None, None],
                text_size=11,
                value="raw",
                value_format=".0f",
                label_distance=1.1,
                value_distance=0.8,
                annotations=[None, "native edge", None],
            ),
        )
    )
    fig = p.render()
    try:
        ax = fig.axes[0]
        wedges = [item for item in ax.patches if isinstance(item, Wedge)]
        assert len(wedges) == 3 and math.isclose(wedges[0].theta2, 90)
        assert [w.theta2 - w.theta1 for w in wedges] == pytest.approx(
            [72, 108, 180], rel=2e-6
        )
        assert all(w.width == 0.42 and w.r == 1.2 for w in wedges)
        assert wedges[0].center == (0.1, -0.2) and wedges[1].center != wedges[0].center
        assert wedges[0].get_edgecolor() == to_rgba("white")
        texts = {item.get_text(): item for item in ax.texts}
        assert set(texts) == {"A", "B", "C", "2", "3", "5", "native edge"}
        # Native insertion order differs across providers; require visible
        # positions and row-to-wedge ownership instead.
        for wedge, label, value in zip(
            wedges, ("A", "B", "C"), ("2", "3", "5"), strict=True
        ):
            for key, distance in ((label, 1.1), (value, 0.8)):
                point = texts[key].get_position()
                assert math.dist(point, wedge.center) == pytest.approx(
                    distance * wedge.r
                )
        edge = texts["native edge"]
        assert edge.anncoords == "offset points" and edge.arrow_patch is not None
        assert math.dist(edge.xy, wedges[1].center) == pytest.approx(wedges[1].r)
        assert (
            mp.Plot.from_json(p.to_json()).spec == p.spec and p.spec.data.columns == raw
        )
    finally:
        plt.close(fig)


def test_partial_pie_uses_absolute_fraction_and_checks_original_total():
    raw = {"label": ["Small", "Large"], "fraction": [0.25, 0.5]}
    plot = (
        mp.plot(raw)
        .size(6, 5)
        .pie(
            "label",
            "fraction",
            geometry=mp.PieGeometrySpec(normalize=False, value="percent", labels=False),
        )
    )
    figure = plot.render()
    try:
        axes = figure.axes[0]
        assert [w.theta2 - w.theta1 for w in axes.patches] == [90, 180]
        assert [text.get_text() for text in axes.texts if text.get_text()] == [
            "25.0%",
            "50.0%",
        ]
    finally:
        plt.close(figure)
    before = plot.to_json()
    from mudplot.actions import SetData

    with pytest.raises(ValueError, match="total <= 1"):
        plot.dispatch(SetData({**raw, "fraction": [0.75, 0.75]}))
    assert plot.to_json() == before
