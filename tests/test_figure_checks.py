"""What lint, ``smart`` and ``balanced`` tell an author about a drawn figure."""

import warnings
from dataclasses import replace
from typing import Any

import matplotlib.pyplot as plt
import mudplot as mp
import numpy as np
import pytest

AXES: dict[str, Any] = {"x": "Load (%)", "y": "Delay (ms)"}


@pytest.fixture(autouse=True)
def _close_figures():
    yield
    plt.close("all")


def found(plot, code, **options):
    report = plot.lint(visual=True, **options)
    issues = [issue for issue in report if issue.code == code and issue.level != "ok"]
    for issue in issues:
        assert issue.message and issue.suggestion and issue.panel is not None
    return issues


def grouped(n, points=8, gap=1.0):
    steps = [(i, k) for i in range(n) for k in range(points)]
    return {
        "x": [k for _, k in steps],
        "y": [10 + gap * i + 3 * np.log1p(k) * (1 + 0.15 * i) for i, k in steps],
        "g": [f"Method {'ABCDEF'[i]}" for i, _ in steps],
        "e": [0.4] * len(steps),
    }


def legends(figure):
    own = [ax.get_legend() for ax in figure.axes if ax.get_legend() is not None]
    return [*own, *figure.legends]


def names(legend):
    return [text.get_text() for text in legend.get_texts()]


@pytest.mark.parametrize(
    "draw",
    [
        lambda p: p.barh("model_name", "test_score"),
        lambda p: p.box("model_name", "test_score", orient="h"),
        lambda p: p.barplot("model_name", "test_score", orient="h"),
    ],
)
def test_smart_names_follow_the_column_on_each_axis(draw):
    data = {"model_name": ["A", "B", "C"], "test_score": [0.8, 0.7, 0.9]}
    ax = draw(mp.plot(data)).render(layout_policy="smart").axes[0]
    assert (ax.get_xlabel(), ax.get_ylabel()) == ("Test score", "Model name")


def test_smart_does_not_name_an_axis_by_the_wrong_quantity():
    data = {"load": [1, 2, 3, 4], "delay": [2, 4, 5, 9]}
    fitted = mp.plot(data).regplot("load", "delay", orient="h", regression={})
    ax = fitted.render(layout_policy="smart").axes[0]
    assert (ax.get_xlabel(), ax.get_ylabel()) == ("Delay", "Load")
    residual = mp.plot(data).regplot("load", "delay", regression={"residual": True})
    ax = residual.render(layout_policy="smart").axes[0]
    assert (ax.get_xlabel(), ax.get_ylabel()) == ("Load", "")
    hidden = mp.plot(data).line("load", "delay")
    hidden.ticks("y", {"locator": {"kind": "none"}})
    assert hidden.render(layout_policy="smart").axes[0].get_ylabel() == ""


def test_smart_does_not_rename_a_quantity_that_the_author_named_once():
    data = {"snr": [0, 5, 10], "ber": [0.1, 0.02, 0.001], "block_rate": [3, 2, 1]}
    plot = mp.plot(data).layout(1, 3).size(9, 2.6)
    for panel, column in enumerate(("ber", "ber", "block_rate")):
        plot.line("snr", column, panel=panel)
    plot.labels(x="SNR (dB)", y="Bit error rate")
    axes = plot.render(layout_policy="smart").axes
    assert [ax.get_ylabel() for ax in axes] == ["Bit error rate", "", "Block rate"]


def _two_panels(second, **columns):
    plot = mp.plot({**grouped(2), **columns}).layout(1, 2).size(7.16, 2.6)
    plot.line("x", "y", group="g").labels(**AXES)
    second(plot).labels(**AXES, panel=1)
    return plot


def test_smart_merges_equal_legends_without_changing_a_name():
    plot = _two_panels(lambda p: p.line("x", "e", group="g", panel=1))
    (legend,) = legends(plot.render(layout_policy="smart"))
    assert names(legend) == ["Method A", "Method B"]
    markers = {line.get_marker() for line in legend.get_lines()}
    assert len(markers) == 2


@pytest.mark.parametrize("swapped", [True, False])
def test_smart_keeps_panel_legends_that_one_legend_would_falsify(swapped):
    labels = ["Method B"] * 8 + ["Method A"] * 8 if swapped else ["C"] * 8 + ["D"] * 8
    plot = _two_panels(lambda p: p.line("x", "y", group="h", panel=1), h=labels)
    for panel in (0, 1):  # Right on top of the curves, so a repair is due.
        plot.legend(location="center", panel=panel)
    figure = plot.render(layout_policy="smart")
    assert [names(legend) for legend in legends(figure)] == [
        ["Method A", "Method B"],
        labels[::8],
    ]
    (note,) = (r for r in figure.mudplot_quality["repairs"] if "Kept" in r)
    assert "panels 0 and 1" in note or "in panel 1" in note
    changed = found(plot, "changing-series")
    assert len(changed) == (2 if swapped else 0)


def test_one_colour_as_line_and_points_is_one_look():
    plot = _two_panels(
        lambda p: p.line("x", "y", group="g", marker="none", line_style="-", panel=1)
    )
    assert not found(plot, "changing-series")


def test_bars_hidden_by_a_later_layer_are_an_error():
    data = {"t": ["T1", "T2", "T3"], "ours": [80, 85, 90], "base": [70, 88, 75]}
    plot = mp.plot(data).bar("t", "ours", label="Ours").bar("t", "base", label="Base")
    (issue,) = found(plot, "hidden-bars")
    assert issue.level == "error" and (issue.panel, issue.layer) == (0, 0)
    assert "1 of 3 bars of 'Ours'" in issue.message and "'Base'" in issue.message
    assert "group" in issue.suggestion and "stack" in issue.suggestion


@pytest.mark.parametrize("kind", ["bar", "barh"])
def test_side_by_side_stacked_and_narrow_bars_hide_nothing(kind):
    data = {
        "t": ["T1", "T2"] * 2,
        "v": [3, 4, 5, 6],
        "g": ["A", "A", "B", "B"],
    }
    dodged = getattr(mp.plot(data), kind)("t", "v", group="g")
    stacked = getattr(mp.plot(data), kind)(
        "t", "v", group="g", geometry={"multiple": "stack"}
    )
    # Totals first and a part in front is a stack made by hand; one part is zero.
    by_hand = mp.plot({"t": ["T1", "T2"], "all": [5, 4], "part": [3, 4]})
    getattr(by_hand, kind)("t", "all", label="Rest")
    getattr(by_hand, kind)("t", "part", label="Part")
    bullet = mp.plot({"t": ["T1", "T2"], "goal": [5, 4], "v": [6, 7]})
    getattr(bullet, kind)("t", "goal")
    getattr(bullet, kind)("t", "v", bar_width=0.3)
    for plot in (dodged, stacked, by_hand, bullet):
        assert not found(plot, "hidden-bars")


def test_repeated_rows_of_one_bar_series_are_reported():
    plot = mp.plot({"t": ["T1", "T1", "T2"], "v": [3, 5, 4]}).bar("t", "v")
    (issue,) = found(plot, "hidden-bars")
    assert "1 of 3" in issue.message and "barplot" in issue.suggestion


def test_cut_bar_baseline_reports_drawn_and_real_ratio():
    plot = mp.plot({"t": ["Base", "Ours"], "v": [95.1, 96.0]}).bar("t", "v")
    assert not found(plot, "bar-baseline")
    (issue,) = found(plot.ylim(95, 96.1), "bar-baseline")
    assert "10-fold in length" in issue.message and "1.01-fold" in issue.message


def test_values_a_log_axis_cannot_show_are_counted():
    data = {"x": [1, 2, 3, 4, 5], "y": [10.0, 5.0, 0.0, -1.0, 0.5]}
    plot = mp.plot(data).line("x", "y", marker="o")
    assert not found(plot, "log-loss")
    (issue,) = found(plot.yscale("log"), "log-loss")
    assert issue.level == "warning" and issue.layer == 0
    assert "2 of 5" in issue.message
    lost = mp.plot(data).line("x", "y", orient="h").xscale("log")
    assert "2 of 5" in found(lost, "log-loss")[0].message


def test_tilted_labels_are_compared_as_tilted():
    data = {"t": [f"Configuration {i}" for i in range(5)], "v": range(1, 6)}
    plot = mp.plot(data).bar("t", "v").size(3.5, 2.8)
    assert not found(plot.ticks("x", {"rotation": 45}), "text-overlap")
    plot.text("first", [2, 3]).text("second", [2, 3])
    assert found(plot, "text-overlap")


def test_reference_lines_and_error_bars_do_not_silence_the_colour_checks():
    data = grouped(1)
    pale = mp.plot(data).line("x", "y", color="#ffff99").hline(12).labels(**AXES)
    assert "1.05:1" in found(pale, "background-contrast")[0].message
    assert not found(pale, "unmeasured")
    for kind in ("errorbar", "bar"):
        plot = getattr(mp.plot(grouped(3, 2)), kind)("x", "y", yerr="e", group="g")
        report = plot.lint(visual=True)
        assert not any(issue.measured is False for issue in report)
        cues = [issue for issue in report if issue.code == "noncolor-cues"]
        assert [issue.level for issue in cues] == ["ok"]


def test_static_checks_judge_named_looks():
    plot = mp.plot(grouped(3)).line("x", "y", group="g").labels(**AXES)
    plot.series_styles(
        {
            "Method A": {"marker": "s", "line_style": "-", "color": "#777777"},
            "Method B": {"marker": "s", "line_style": "-", "color": "#787878"},
        }
    )
    cues = [i for i in plot.lint() if i.code == "noncolor-cues"]
    assert [i.level for i in cues] == ["warning"]
    assert "'Method B'" in cues[0].message
    colours = [i for i in plot.lint() if i.code == "color-separation"]
    assert [i.level for i in colours] == ["warning"]


@pytest.mark.parametrize(("error", "hidden"), [(0.05, True), (0.4, False)])
def test_intervals_inside_their_marker_are_reported_at_default_sizes(error, hidden):
    data = grouped(1)
    data["e"] = [error] * 8
    plot = mp.plot(data).errorbar("x", "y", yerr="e").labels(**AXES).size(3.5, 2.6)
    issues = found(plot, "interval-marker")
    assert bool(issues) is hidden
    if hidden:
        assert "8 of 8" in issues[0].message


def test_only_hatches_that_blur_in_print_are_reported():
    plot = mp.plot(grouped(6, 3)).bar("x", "y", group="g").size(3.5, 2.6)
    assert not found(plot, "hatch-noise")
    assert (
        "pt apart" in found(plot.encoding(hatches=["//////"]), "hatch-noise")[0].message
    )
    thin = mp.plot(grouped(6, 20)).bar("x", "y", group="g").size(3.5, 2.6)
    assert "pt wide" in found(thin, "hatch-noise")[0].message


def test_text_over_curves_and_pale_text_are_reported():
    data = grouped(2)
    plot = mp.plot(data).line("x", "y", group="g").labels(**AXES).size(3.5, 2.6)
    plot.text("empty corner", [4, 11], color="#222222")
    assert not found(plot, "text-on-data") and not found(plot, "faint-text")
    plot.text("across the curve", [2, data["y"][3]], color="#222222")
    plot.text("pale", [5.5, 11.8], color="#e8e8e8")
    (issue,) = found(plot, "text-on-data")
    assert "across the curve" in issue.message and issue.layer == 2
    (issue,) = found(plot, "faint-text")
    assert "'pale'" in issue.message and issue.layer == 3


@pytest.mark.parametrize(("color", "faint"), [("white", False), ("#1a5fd0", True)])
def test_text_inside_its_bar_is_judged_against_the_bar(color, faint):
    plot = mp.plot({"t": ["A", "B"], "v": [80, 90]})
    plot.bar("t", "v", color="#1f6feb").text("80", [-0.1, 40], color=color)
    assert not found(plot, "text-on-data")
    assert bool(found(plot, "faint-text")) is faint


def test_gaps_in_a_line_are_not_drawn_data():
    data = {"x": [0, 1, 2, 3, 4], "y": [1.0, 1.0, None, 9.0, 9.0]}
    plot = mp.plot(data).line("x", "y").labels(**AXES)
    assert not found(plot.text("gap", [1.9, 5.0], color="black"), "text-on-data")


def test_wide_scale_needs_a_series_that_lies_on_zero():
    rates = {"x": [0, 5, 10, 15], "y": [1e-1, 2e-2, 1e-4, 1e-6]}
    assert not found(mp.plot(rates).line("x", "y").yscale("log"), "wide-scale")
    wave = np.sin(np.linspace(0, 2 * np.pi, 101))
    assert not found(mp.plot({"v": wave, "t": range(101)}).line("t", "v"), "wide-scale")
    both = {"x": [1, 2, 3], "large": [900, 1000, 950], "small": [1, 3, 2]}
    plot = mp.plot(both).line("x", "large", label="A").line("x", "small", label="B")
    (issue,) = found(plot, "wide-scale")
    assert "'B' peaks at 3" in issue.message and issue.layer == 1


def test_marker_overlap_ignores_touching_symbols_and_trends_over_clouds():
    plot = mp.plot(grouped(6)).line("x", "y", group="g").size(3.5, 2.6)
    assert not found(plot, "marker-overlap")
    rng = np.random.default_rng(0)
    cloud = {"x": rng.normal(size=200), "y": rng.normal(size=200)}
    bins = {"bx": [-1, 0, 1] + [None] * 197, "by": [0, 0, 0] + [None] * 197}
    trend = mp.plot({**cloud, **bins}).scatter("x", "y").line("bx", "by", marker="s")
    assert not found(trend, "marker-overlap")
    same = mp.plot({"x": [1, 2, 3], "a": [1, 2, 3], "b": [1, 2, 5]})
    same.line("x", "a", marker="o").line("x", "b", marker="s")
    (issue,) = found(same, "marker-overlap")
    assert issue.panel == 0 and issue.layer == 1 and "2 of 3" in issue.message


def test_histograms_on_different_bins_recommend_one_layer():
    rng = np.random.default_rng(0)
    values = [*rng.normal(0, 0.3, 200), *rng.normal(0, 3, 200)]
    data = {"v": values, "g": ["Narrow"] * 200 + ["Wide"] * 200}
    (issue,) = found(mp.plot(data).hist("v", group="g"), "separate-bins")
    assert "'Narrow'" in issue.message and "multiple" in issue.suggestion
    shared = mp.plot(data).hist("v", group="g", multiple="layer")
    edges = mp.plot(data).hist("v", group="g", bins=[-9, -3, 0, 3, 9])
    for plot in (shared, edges, mp.plot(data).hist("v", group="g", density=True)):
        assert not found(plot, "separate-bins")


def test_named_ticks_and_shared_labels_need_no_description():
    plot = mp.plot({"t": ["GPU", "CPU"], "v": [1, 2]}).bar("t", "v")
    (issue,) = found(plot, "axis-description")
    assert issue.message.startswith("y-axis")
    row = mp.plot(grouped(1)).layout(1, 2).size(7, 2.6)
    for panel in (0, 1):
        row.line("x", "y", panel=panel).labels(x="Load (%)", panel=panel)
        row.ylim(0, 20, panel=panel)
    row.labels(y="Delay (ms)", panel=0)
    assert not found(row, "axis-description")


def test_options_that_drop_data_or_draw_nothing_are_noted():
    plot = mp.plot(grouped(3)).line("x", "y", group="g", hue_order=["Method A"])
    (issue,) = (i for i in plot.lint() if i.code == "omitted-groups")
    assert "2 group(s)" in issue.message and "16 rows" in issue.message
    assert "Method B" not in issue.message
    bar = mp.plot({"t": ["A", "B"], "v": [1, 2]})
    bar.scatter("t", "v", colorbar=True)
    assert [i.layer for i in bar.lint() if i.code == "missing-colorbar"] == [0]
    mapped = mp.plot({"x": [1, 2], "v": [1, 2]}).scatter("x", "v", c="v", colorbar=True)
    assert not [i for i in mapped.lint() if i.code == "missing-colorbar"]
    repeated = mp.plot({"t": ["A", "B"], "v": [1, 2]}).bar("t", "v", group="t")
    assert not [i for i in repeated.lint() if i.code == "repeated-names"]
    repeated.legend(location="outside right")
    assert [i for i in repeated.lint() if i.code == "repeated-names"]
    assert not [i for i in repeated.legend(False).lint() if i.code == "repeated-names"]


def _balanced(plot):
    figure = mp.render(plot.spec, layout_policy="balanced")
    return figure, figure.mudplot_quality["repairs"]


@pytest.mark.parametrize("seed", range(4))
def test_balanced_keeps_a_cloud_readable_despite_close_points(seed):
    rng = np.random.default_rng(seed)
    x = rng.normal(size=40)
    plot = mp.plot({"x": x, "y": 2 * x + rng.normal(size=40)}).scatter("x", "y")
    figure, _ = _balanced(plot.labels(**AXES).size(3.5, 2.6))
    (points,) = figure.axes[0].collections
    assert np.sqrt(points.get_sizes()[0]) >= 4.5


def test_balanced_keeps_error_bar_markers_near_one_reference_line():
    plot = mp.plot(grouped(1)).errorbar("x", "y", yerr="e").hline(13)
    figure, _ = _balanced(plot.labels(**AXES).size(3.5, 2.6))
    (errors,) = figure.axes[0].containers
    assert errors.lines[0].get_markersize() >= 4


@pytest.mark.parametrize("text", [False, True])
def test_balanced_improves_ordinary_figures_it_used_to_refuse(text):
    plot = mp.plot(grouped(4)).line("x", "y", group="g").labels(**AXES).size(3.5, 2.6)
    if text:
        plot.text("knee", [3, 11], color="#333333")
    figure, notes = _balanced(plot)
    assert not any("Kept" in note for note in notes)
    plain = plot.render().axes[0].lines[0]
    assert figure.axes[0].lines[0].get_linewidth() > plain.get_linewidth()
    assert figure.mudplot_quality["ok"]


def test_balanced_moves_a_legend_off_the_data():
    data = {**grouped(2, 3), "x": ["T1", "T2", "T3"] * 2}
    plot = mp.plot(data).bar("x", "y", group="g").labels(**AXES).size(3.5, 2.6)
    plot.ylim(0, 16).legend(location="upper right")
    assert found(plot, "legend-data")
    figure, notes = _balanced(plot)
    assert figure.mudplot_quality["measurements"]["legend_data_collisions"] == 0
    assert any("moved the legend" in note for note in notes)


def test_balanced_reports_only_warnings_of_the_returned_figure(monkeypatch):
    from mudplot import _render

    original = _render.render
    drawn = []

    def render(spec, **options):
        figure = original(spec, **options)
        drawn.append(figure)
        warnings.warn(f"drawing {len(drawn)}", UserWarning, stacklevel=2)
        return figure

    plot = mp.plot(grouped(4)).line("x", "y", group="g").labels(**AXES).size(3.5, 2.6)
    monkeypatch.setattr(_render, "render", render)
    from mudplot._balance import render_balanced

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        figure = render_balanced(replace(plot.spec, dpi=100), "")
    assert len(drawn) > 1
    messages = [str(w.message) for w in caught if "drawing" in str(w.message)]
    assert messages == [f"drawing {drawn.index(figure) + 1}"]


def test_recommended_settings_exist_and_fit_the_data():
    def calls(data, **roles):
        advice = mp.recommend(data, **roles)["recommendations"]
        settings = [setting for item in advice for setting in item["settings"]]
        assert all(s["reason"].count(". ") == 0 for s in settings)
        for setting in settings:
            method = setting["call"].split("(")[0].lstrip(".")
            assert method == 'value_labels=".3g"' or hasattr(mp.Plot, method)
        return " ".join(setting["call"] for setting in settings)

    times = {**grouped(3), "y": [float(v) for v in grouped(3)["y"]]}
    assert 'location="direct"' in calls(times, x="x", y="y", group="g", time=True)
    assert "value_labels" in calls({"t": ["A", "B"], "v": [3, 9]}, x="t", y="v")
    close = calls({"t": ["A", "B"], "v": [95.1, 96.0]}, x="t", y="v")
    assert ".interval(" in close and "value_labels" not in close


@pytest.mark.parametrize("visual", [False, True])
def test_a_dark_frame_makes_a_pale_bar_visible(visual):
    def pale(**style):
        plot = mp.plot({"t": ["A", "B"], "v": [1, 2]})
        plot.bar("t", "v", label="Ours", color="#CBD5E1", **style)
        return [
            issue
            for issue in plot.lint(visual=visual)
            if issue.code == "background-contrast" and issue.level != "ok"
        ]

    assert pale() == []  # bars have a black frame unless it is removed
    (issue,) = pale(line_width=0)
    assert "#CBD5E1 on #FFFFFF" in issue.message


def test_error_bars_on_bars_are_no_second_series():
    data = {"t": ["A", "B"] * 2, "v": [3, 4, 2, 3], "e": [0.2] * 4, "m": list("PPQQ")}
    plot = mp.plot(data).bar("t", "v", group="m")
    plot.interval("t", "v", yerr="e", group="m")
    report = plot.lint(visual=True)
    assert not [i for i in report if i.code == "noncolor-cues" and i.level != "ok"]


@pytest.mark.parametrize("visual", [False, True])
def test_a_figure_that_cannot_be_drawn_fails_the_check(visual):
    plot = mp.plot({"x": [1, 2], "y": [3, 4]}).line("x", "y")
    spec = plot.spec
    spec.panels[0].layers[0].y = "speed"
    report = mp.lint_figure(spec, visual=visual)
    assert not report.ok and [issue.code for issue in report] == ["invalid-spec"]
    assert "speed" in report.issues[0].message
