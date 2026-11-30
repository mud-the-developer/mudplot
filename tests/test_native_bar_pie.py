import math

import matplotlib.pyplot as plt
import mudplot as mp
import pytest
from matplotlib.colors import to_rgba
from matplotlib.patches import Wedge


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
        assert [t.get_text() for t in first.get_yticklabels()] == ["1", "True", "1"]
        assert list(second.get_yticks()) == [0.25, 1.25, 2.25]
        assert [
            r.get_y() + r.get_height() / 2 for r in second.patches
        ] == pytest.approx([1.25, 0.25, 2.25, 7, 11, 19])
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
    fig = p.render()
    try:
        ax = fig.axes[0]
        assert [r.get_x() + r.get_width() / 2 for r in ax.patches] == pytest.approx(
            [0.2, 1.2, 0.6, 1.6, 1.4]
        )
        assert [text.get_text() for text in ax.get_xticklabels()] == ["Left", "Right"]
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
