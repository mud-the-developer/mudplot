"""What lint, ``smart`` and ``balanced`` tell an author about a drawn figure."""

import warnings
from dataclasses import replace
from typing import Any

import matplotlib.pyplot as plt
import mudplot as mp
import numpy as np
import pytest
from mudplot._quality import assess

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


LINKS = ["https://e.org/a", "https://e.org/b"]


def _same_legend_twice(links, **legend):
    plot = mp.plot({"x": [0, 1, 2], "y": [0, 1, 2]}).size(7, 3).layout(1, 2)
    for panel, link in enumerate(links):
        plot.line("x", "y", label="Model", color="blue", href=link, panel=panel)
        plot.legend(location="center", panel=panel, **legend)
    return plot


def test_smart_keeps_the_legends_of_one_name_with_two_sources(tmp_path):
    plot = _same_legend_twice(LINKS)
    figure = plot.render(layout_policy="smart")
    assert len(legends(figure)) == 2
    assert "another source" in str(figure.mudplot_quality["repairs"])
    plot.save(tmp_path / "a.svg", layout_policy="smart")
    text = (tmp_path / "a.svg").read_text()
    assert all(link in text for link in LINKS)


def test_smart_keeps_the_only_link_of_a_common_legend(tmp_path):
    plot = _same_legend_twice([None, LINKS[1]])
    assert len(legends(plot.render(layout_policy="smart"))) == 1
    plot.save(tmp_path / "a.svg", layout_policy="smart")
    text = (tmp_path / "a.svg").read_text()
    assert LINKS[1] in text


def test_smart_keeps_the_panel_legends_without_room_for_a_common_one():
    data = grouped(6)
    data["g"] = [f"A very long name of method number {g[-1]}" for g in data["g"]]
    plot = mp.plot(data).size(2.6, 1.3).layout(1, 2)
    for panel in range(2):
        plot.line("x", "y", group="g", panel=panel)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        figure = plot.render(layout_policy="smart")
    assert len(legends(figure)) == 2 and not figure.legends
    assert all(legend.get_visible() for legend in legends(figure))
    assert "no free place" in str(figure.mudplot_quality["repairs"])


@pytest.mark.parametrize("field", [{"href": "not-a-uri"}, {"citation": "a}bad"}])
def test_a_malformed_reference_is_reported_before_drawing(field):
    plot = mp.plot({"x": [0, 1], "y": [0, 1]}).line("x", "y", label="A", **field)
    for visual in (False, True):
        report = plot.lint(visual=visual)
        assert not report.ok
        assert [i.code for i in report if i.level == "error"] == ["invalid-spec"]


def test_a_list_of_citations_is_reported_and_not_a_crash():
    cited = {"A": mp.Reference(citation=["a", "b"])}  # type: ignore[arg-type]
    plot = mp.plot({"x": [1, 2], "y": [2, 3], "g": ["A", "A"]})
    report = plot.line("x", "y", group="g", references=cited).lint()
    assert not report.ok


def test_every_pair_of_coincident_texts_counts():
    n = 1500
    data = {"x": [1.0] * n, "y": [1.0] * n}
    plot = mp.plot(data).scatter("x", "y").labels(**AXES)
    figure = plot.render()
    ax = figure.axes[0]
    for _ in range(n):
        ax.text(1, 1, "123")
    (issue,) = [i for i in assess(figure, plot.spec) if i.code == "text-overlap"]
    assert issue.message.startswith(f"{n * (n - 1) // 2} text overlaps")


def test_log_axes_only_lose_values_of_drawn_groups():
    data = {"x": [1, 2, 3], "y": [1, 2, -1], "g": ["A", "A", "B"]}
    plot = mp.plot(data).line("x", "y", group="g", hue_order=["A"]).yscale("log")
    assert not found(plot.labels(**AXES), "log-loss")
    assert found(mp.plot(data).line("x", "y", group="g").yscale("log"), "log-loss")
    named = {"line": {"predictor": "categorical"}}
    plot = mp.plot(data).line("g", "y", order=["A"], **named).yscale("log")
    assert not found(plot, "log-loss")
    assert found(mp.plot(data).line("g", "y", **named).yscale("log"), "log-loss")
    # A configured line has no curve for rows without a group.
    data["g"] = ["A", "A", None]
    plot = mp.plot(data).line("x", "y", group="g", orient="h").xscale("log")
    assert not found(plot, "log-loss")


def test_log_loss_distinguishes_raw_groups_from_semantic_gaps():
    data = {"x": [1, 2, 1, 2], "y": [1, 2, 3, -1], "g": ["A", "A", None, None]}
    assert found(mp.plot(data).line("x", "y", group="g").yscale("log"), "log-loss")
    assert not found(mp.plot(data).line("x", "y", hue="g").yscale("log"), "log-loss")


def test_interval_lint_checks_the_dot_left_at_a_zero_height_bar():
    data = {"x": ["a", "b"], "y": [0, 3], "e": [0.001, 0.2]}
    plot = mp.plot(data).bar("x", "y", line_width=0)
    plot.interval("x", "y", yerr="e", marker_size=12).ylim(-1, 4)
    (issue,) = found(plot, "interval-marker")
    assert "1 of 1" in issue.message


def test_log_axes_lose_values_by_their_instant_and_not_by_its_spelling():
    data = {"t": ["2026-01-01T00:00:00Z", "2026-01-01T19:00:00-05:00"], "y": [1, -2]}
    days = ["2026-01-01T00:00:00Z", "2026-01-02T00:00:00Z"]
    plot = mp.plot(data).date_axis("x", timezone="UTC").line("t", "y", order=days)
    assert found(plot.yscale("log"), "log-loss")


def test_a_statistic_that_chooses_its_categories_is_not_blamed():
    plot = mp.plot({"x": [1, 2, -1]}).countplot("x", native_scale=True, order=[1, 2])
    assert not found(plot.xscale("log"), "log-loss")


@pytest.mark.parametrize("visual", [False, True])
def test_the_entry_limit_counts_the_legend_a_reader_gets(visual):
    def warned(plot, limit):
        report = plot.lint(visual=visual, max_legend_entries=limit)
        return any("legend contains" in i.message for i in report)

    data = {"x": [0, 1], "a": [0, 1], "b": [1, 2], "e": [0.1, 0.1]}
    plot = mp.plot(data).layout(1, 2).line("x", "a", label="A")
    plot.line("x", "b", label="B", panel=1)
    assert not warned(plot, 1)
    assert warned(plot.shared_legend(), 1) and not warned(plot, 2)
    plot = mp.plot(data).line("x", "a", label="A")
    plot.errorbar("x", "a", yerr="e", label="A")
    plot.hline(0.5, label="L", label_at="left")
    assert not warned(plot, 1)
    # Only the drawn legend tells that one name with two sources has two entries.
    plot = mp.plot(data).layout(1, 2)
    for panel, link in enumerate(LINKS):
        plot.line("x", "a", label="A", color="blue", href=link, panel=panel)
    assert warned(plot.shared_legend(), 1) is visual and not warned(plot, 2)
    # Groups that a layer leaves out are in no legend.
    data = {"x": [0, 1] * 2, "y": [1, 2, 3, 4], "g": list("aabb")}
    plot = mp.plot(data).line("x", "y", group="g", hue_order=["a"])
    assert not warned(plot, 1)
    plot.band("x", "y", "x", group="g")
    assert warned(plot, 1)
    data["g"] = ["a", "a", None, None]
    assert warned(mp.plot(data).line("x", "y", group="g"), 1)
    plot = mp.plot(data).line("x", "y", group="g", hue_order=["a", "unused"])
    assert not warned(plot, 1)


def test_the_entry_limit_sees_the_guides_beside_a_matrix():
    levels = [
        {"key": "a", "label": "North", "color": "#4060a0"},
        {"key": "b", "label": "South", "color": "#934728"},
    ]
    track = {"id": "s", "title": "Site", "values": ["a", "b", "a"], "levels": levels}
    plot = mp.plot().size(8, 6).matrix("m", [[1, 7, 2], [3, 5, 8], [2, 9, 6]])
    plot.clustermap("m", cluster={"row_tracks": [track]})
    report = plot.lint(visual=True, max_legend_entries=1)
    assert any("legend contains 2 entries" in i.message for i in report)


def test_bars_that_float_apart_hide_nothing():
    data = {"x": ["A"] * 3, "bottom": [4, 0, 8], "height": [1, 2, 2]}
    plot = mp.plot(data).bar("x", "height", geometry={"bottom": "bottom"})
    assert not found(plot, "hidden-bars")
    data = {"x": ["A"] * 3, "bottom": [1, 0, 2], "height": [2, 2, 2]}
    plot = mp.plot(data).bar("x", "height", geometry={"bottom": "bottom"})
    assert found(plot, "hidden-bars")


def test_every_source_of_a_common_entry_keeps_its_slot(tmp_path):
    bib = tmp_path / "refs.bib"
    bib.write_text("@article{known, title={T}}")
    plot = mp.plot({"x": [0, 1], "y": [0, 1]}).layout(1, 2)
    for panel in range(2):
        plot.line("x", "y", label="Model", citation="missing", panel=panel)
    report = plot.shared_legend().lint(visual=True, bib=bib)
    missing = [i for i in report if i.code == "bib-missing"]
    assert [(i.panel, i.legend_entry) for i in missing] == [(0, 0), (1, 0)]
    plot = mp.plot({"x": ["A", "B"], "y": [1, 2], "g": ["M", "M"]}).layout(1, 2)
    cited = {"M": mp.Reference(citation="missing")}
    config = {"predictor": "categorical"}
    for panel in range(2):
        plot.line("x", "y", group="g", line=config, references=cited, panel=panel)
    report = plot.shared_legend().lint(visual=True, bib=bib)
    missing = [i for i in report if i.code == "bib-missing"]
    assert [(i.panel, i.legend_entry) for i in missing] == [(0, 0), (1, 0)]


def test_bars_cover_the_ticks_of_a_frame_without_a_grid():
    data = {"m": ["a", "b"], "v": [1, 2]}
    plot = mp.plot(data).bar("m", "v").grid_style(show=False)
    figure = plot.secondary_yaxis("B").bar("m", "v", axis="y2").render()
    assert [ax.get_axisbelow() for ax in figure.axes] == [True, True]


def test_smart_repairs_latex_output_like_every_other_format():
    plot = mp.plot({"x": [0, 1], "y": [0, 1]}).size(7, 3).layout(1, 2)
    for panel in range(2):
        plot.line("x", "y", label="Model", color="blue", citation="ref", panel=panel)
        plot.legend(location="upper left", panel=panel)
    for fmt in ("png", "pgf"):
        assert len(legends(mp.render(plot.spec, fmt=fmt, layout_policy="smart"))) == 1


def test_quotes_around_a_number_are_no_latex_reference():
    plot = mp.plot({"x": [0, 1], "y": [0, 1]}).line("x", "y", label="Run `12'")
    plot.legend(location="center")
    figure = mp.render(plot.spec, fmt="pgf", layout_policy="smart")
    (legend,) = legends(figure)
    assert [t.get_text() for t in legend.get_texts()] == ["Run `12'"]


def test_smart_only_warns_about_the_layout_it_returns():
    data = {"x": [0, 1], **{f"y{i}": [i, i + 5] for i in range(24)}}
    plot = mp.plot(data).size(14, 1.3).layout(1, 2)
    for panel in range(2):
        for i in range(24):
            shade = f"#{i * 9:02x}{255 - i * 9:02x}{i * 37 % 256:02x}"
            plot.line("x", f"y{i}", label=f"m{i}", color=shade, panel=panel)
        plot.legend(ncols=8, panel=panel)
    with warnings.catch_warnings():
        warnings.simplefilter("error", UserWarning)
        figure = plot.render(layout_policy="smart")
    assert len(legends(figure)) == 2


@pytest.mark.parametrize("tilt", [35, 90])
def test_only_words_that_touch_overlap(tilt):
    plot = mp.plot({"x": [0, 1], "y": [0, 1]}).scatter("x", "y").size(5, 5)
    figure = plot.render()
    ax = figure.axes[0]
    for shift in (0, 0.02, 0.5):  # two that print over each other and one apart
        ax.text(0.2 + shift, 0.4, "a longer remark", rotation=tilt)
    (issue,) = [i for i in assess(figure, plot.spec) if i.code == "text-overlap"]
    assert issue.message.startswith("1 text overlap")


def test_a_panel_without_any_row_can_be_checked():
    data = {"x": [1, 2], "y": [1, -2], "g": ["a", "b"], "s": ["u", "u"]}
    plot = mp.plot(data).line("x", "y", group="g", hue_order=["a", "b"]).yscale("log")
    plot.facet(col="s", col_order=["u", "v"])
    (lost,) = found(plot, "log-loss")
    assert lost.panel == 0


def test_only_the_final_merged_layout_reports_crowding():
    plot = mp.plot({"c": ["a"] * 100, "v": [1.0] * 100}).layout(1, 2)
    for i in range(2):
        plot.swarmplot(
            "c", "v", label="Sample", width=0.1, marker_size=12, warn_thresh=0, panel=i
        )
    with pytest.warns(UserWarning) as raised:
        figure = plot.render(layout_policy="smart")
    assert len(legends(figure)) == 1
    assert sum("swarmplot" in str(one.message) for one in raised) == 2


def test_crowding_is_reported_although_the_layout_is_tried_several_times():
    data = {"c": ["a"] * 13, "v": [1.0] * 13}
    plot = mp.plot(data).size(2.5, 2).swarmplot("c", "v", marker_size=10, warn_thresh=0)
    plot.labels(x="A long name that has to be wrapped " * 3)
    with pytest.warns(UserWarning) as raised:
        plot.render()
    assert sum("swarmplot" in str(one.message) for one in raised) == 1
