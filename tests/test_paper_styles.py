"""A paper style changes how to read the axes, never what the marks encode."""

import json

import matplotlib.pyplot as plt
import mudplot as mp
import pytest
from matplotlib.container import ErrorbarContainer
from matplotlib.font_manager import FontProperties
from mudplot import actions as A
from mudplot.__main__ import main
from mudplot.theme import journal_overrides


def chart():
    return (
        mp.plot({"x": [10, 30], "y": [3, 7]})
        .line("x", "y", marker="s", line_style="--", label="A")
        .labels(x="Load (%)", y="Delay (ms)")
        .ticks("x", {"locator": {"kind": "fixed", "values": [10, 30]}})
        .palette(profile="mono-lightstep")
        .tex_size("ieee", columns=2)
    )


@pytest.mark.parametrize(
    ("name", "sides", "guides", "ticks"),
    [
        ("classic", {"left", "bottom"}, False, True),
        ("technical", {"left", "right", "bottom", "top"}, False, True),
        ("modern", {"bottom"}, True, True),
        ("minimal", {"bottom"}, False, False),
        ("editorial", {"bottom", "top"}, True, False),
    ],
)
def test_saved_paper_frame_changes_ink_not_measurements(name, sides, guides, ticks):
    plot = chart()
    before = plot.spec
    plot.style(name)
    reopened = mp.Plot.from_json(plot.to_json())
    assert reopened.spec == mp.apply(plot.action_log)
    assert reopened.spec.panels == before.panels
    assert reopened.spec.data == before.data
    assert reopened.spec.theme.palette == before.theme.palette
    assert reopened.spec.size == before.size
    figure = reopened.render()
    try:
        (ax,) = figure.axes
        assert {k for k, v in ax.spines.items() if v.get_visible()} == sides
        assert any(line.get_visible() for line in ax.get_ygridlines()) == guides
        major = ax.xaxis.get_major_ticks()[0]
        assert (major.tick1line.get_markersize() > 0) == ticks
        assert major.tick2line.get_visible() == (name == "technical")
        assert list(ax.get_xticks()) == [10, 30]
        assert ax.xaxis.label.get_fontsize() == before.theme.font.label_size
        (line,) = ax.lines
        assert (line.get_marker(), line.get_linestyle()) == ("s", "--")
        assert list(line.get_ydata()) == [3, 7]
    finally:
        plt.close(figure)
    assert plot.store.undo() == before
    assert plot.store.redo() == reopened.spec


@pytest.mark.parametrize(
    ("name", "line", "error", "bar", "frame", "ticks", "hatch", "grid"),
    [
        ("fine", 0.9, 0.7, 0.55, 0.5, 0.4, 0.35, 0.25),
        ("regular", 1.2, 0.9, 0.8, 0.65, 0.55, 0.45, 0.35),
        ("bold", 1.6, 1.2, 1.1, 0.9, 0.8, 0.65, 0.45),
    ],
)
def test_stroke_weights_survive_style_and_export(
    tmp_path, name, line, error, bar, frame, ticks, hatch, grid
):
    plot = chart().style("modern")
    before = plot.spec
    assert "stroke" not in json.loads(plot.to_json())["theme"]
    plot.stroke(name)
    saved = mp.Plot.from_json(plot.to_json(), strict_fields=True)
    assert saved.spec == chart().stroke(name).style("modern").spec
    assert saved.spec == mp.apply(plot.action_log)
    assert saved.spec.panels == before.panels and saved.spec.data == before.data
    assert plot.store.undo() == before
    assert plot.store.redo() == saved.spec
    fig = saved.render()
    try:
        (ax,) = fig.axes
        assert ax.lines[0].get_linewidth() == line
        assert ax.spines["bottom"].get_linewidth() == frame
        assert ax.xaxis.get_major_ticks()[0].tick1line.get_markeredgewidth() == ticks
        assert ax.get_ygridlines()[0].get_linewidth() == grid
    finally:
        plt.close(fig)

    data = {"x": [1, 2, 1, 2], "y": [3, 4, 5, 6], "g": list("AABB"), "e": [0.5] * 4}
    bars = (
        mp.plot(data)
        .bar("x", "y", group="g")
        .theme("publication")
        .palette(profile="mono-pattern")
        .stroke(name)
    )
    dest = tmp_path / "bars.svg"
    with plt.rc_context({"hatch.linewidth": 2.5}):
        fig = mp.save(bars.spec, str(dest))
        try:
            (ax,) = fig.axes
            assert {p.get_linewidth() for p in ax.patches} == {bar}
            assert {p.get_linewidth() for p in ax.get_legend().get_patches()} == {bar}
            assert f"stroke-width: {hatch}" in dest.read_text(encoding="utf-8")
        finally:
            plt.close(fig)
        assert plt.rcParams["hatch.linewidth"] == 2.5
    for visual in (False, True):
        (cue,) = [i for i in bars.lint(visual=visual) if i.code == "noncolor-cues"]
        assert cue.measured and cue.level == "ok"
    for kind in ("bar", "errorbar"):
        fig = getattr(mp.plot(data), kind)("x", "y", yerr="e").stroke(name).render()
        try:
            (ranges,) = [
                c for c in fig.axes[0].containers if isinstance(c, ErrorbarContainer)
            ]
            _, caps, segments = ranges.lines
            assert {c.get_markeredgewidth() for c in caps} == {error}
            assert list(segments[0].get_linewidths()) == [error]
        finally:
            plt.close(fig)


def test_stroke_preserves_explicit_zeroes_and_journal_with_atomic_reset():
    plot = (
        mp.plot({"x": [1, 2], "y": [3, 5], "e": [0.2, 0.4]})
        .bar("x", "y", yerr="e", line_width=0, error_line_width=0, capthick=0.4)
        .stroke("bold")
        .journal("ieee")
    )
    fig = plot.render()
    try:
        (ax,) = fig.axes
        assert (
            ax.spines["bottom"].get_linewidth()
            == journal_overrides("ieee")["axes.linewidth"]
        )
        assert {patch.get_linewidth() for patch in ax.patches} == {0}
        _, caps, segments = ax.containers[-1].errorbar.lines
        assert {c.get_markeredgewidth() for c in caps} == {0.4}
        assert list(segments[0].get_linewidths()) == [0]
    finally:
        plt.close(fig)
    before, history = plot.spec, plot.action_log
    for invalid in (None, "heavy", []):
        with pytest.raises(ValueError, match="stroke weight"):
            plot.stroke(invalid)
        assert plot.spec == before and plot.action_log == history
    assert plot.theme("paper").spec.theme.stroke is None


def test_custom_theme_survives_and_style_does_not_leak_between_documents():
    plot = (
        chart()
        .theme("publication")
        .context("poster")
        .encoding(hatches=["oo", "//"], redundant_encoding=False)
        .font(size=12, tick_size=11, title_size=14, label_size=13, use_tex=True)
    )
    original = plot.spec.theme
    changed = plot.style("minimal").spec.theme
    assert changed.name == original.name and changed.palette == original.palette
    assert changed.font == original.font and changed.context == "poster"
    assert changed.hatches == ["oo", "//"] and not changed.redundant_encoding
    edited = mp.reduce(plot.spec, A.SetStyle("modern"))
    edited.theme.grid.show = False
    edited.theme.ticks.top = True
    edited.theme.axes.spines = "LRTB"
    fresh = mp.reduce(plot.spec, A.SetStyle("modern")).theme
    assert fresh.grid.show and not fresh.ticks.top and fresh.axes.spines == "B"
    assert plot.style("technical").style("minimal").spec.theme == changed


def test_journal_overrides_typeface_without_erasing_stored_style():
    plot = chart().journal("ieee").style("modern")
    assert plot.spec == chart().style("modern").journal("ieee").spec
    configured = plot.spec.theme
    assert configured.font.family == "sans-serif"
    figure = plot.render()
    try:
        (ax,) = figure.axes
        journal = journal_overrides("ieee")
        with plt.rc_context(journal):
            expected = FontProperties().get_name()
        with plt.rc_context({"font.serif": ["DejaVu Sans Mono"]}):
            figure.canvas.draw()
            assert ax.xaxis.label.get_fontname() == expected
        assert ax.spines["bottom"].get_linewidth() == journal["axes.linewidth"]
        assert not ax.spines["left"].get_visible()
    finally:
        plt.close(figure)
    assert plot.journal(None).spec.theme == configured


def test_journal_exports_do_not_re_resolve_the_host_font_list(tmp_path):
    p = chart().journal("nature").style("classic")
    before = p.to_json()
    images = []
    for family in ("DejaVu Sans", "DejaVu Sans Mono"):
        with plt.rc_context({"font.sans-serif": [family]}):
            target = tmp_path / f"{family}.png"
            plt.close(mp.save(p.spec, str(target)))
            assert plt.rcParams["font.sans-serif"] == [family]
            images.append(target.read_bytes())
    assert images[0] == images[1]
    assert p.to_json() == before


@pytest.mark.parametrize("bad", [None, "unknown", "paper-grid", []])
def test_invalid_style_does_not_change_figure_or_history(bad):
    plot = chart()
    before, history = plot.spec, plot.action_log
    with pytest.raises(ValueError, match="unknown paper style"):
        plot.style(bad)
    assert plot.spec == before and plot.action_log == history


def test_invalid_style_in_action_batch_keeps_existing_output(tmp_path, capsys):
    src, edits, out = (tmp_path / n for n in ("in.json", "edits.json", "out.json"))
    src.write_text(chart().to_json())
    out.write_bytes(b"previous figure")
    edits.write_text(
        json.dumps(
            [
                {"type": "SetStyle", "name": "technical"},
                {"type": "SetStyle", "name": "missing"},
            ]
        )
    )
    assert main(["apply", str(src), str(edits), "-o", str(out), "--json"]) == 1
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "invalid"
    assert out.read_bytes() == b"previous figure"


@pytest.mark.parametrize(
    ("action", "params"),
    [
        ("SetGridStyle", {"axis": "z"}),
        ("SetGridStyle", {"alpha": 2}),
        ("SetTicksStyle", {"direction": "sideways"}),
        ("SetTicksStyle", {"major_size": True}),
        ("SetFont", {"size": -2}),
        ("SetAxesStyle", {"line_width": -1}),
    ],
)
def test_invalid_style_override_preserves_existing_output(
    tmp_path, capsys, action, params
):
    src, edits, out = (tmp_path / n for n in ("in.json", "edits.json", "out.json"))
    src.write_text(chart().to_json())
    out.write_bytes(b"previous figure")
    edits.write_text(
        json.dumps(
            [
                {"type": "SetStyle", "name": "modern"},
                {"type": action, "params": params},
            ]
        )
    )
    assert main(["apply", str(src), str(edits), "-o", str(out), "--json"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "invalid"
    assert next(iter(params)) in json.dumps(report)
    assert out.read_bytes() == b"previous figure"


@pytest.mark.parametrize("axis", ["x", "y"])
def test_technical_converted_ruler_replaces_only_its_mirror(axis):
    p = chart().style("technical").secondary_axis(axis, {"kind": "celsius_fahrenheit"})
    f = p.render()
    try:
        ax = f.axes[0]
        secondary = ax.child_axes[0]
        for name in ("x", "y"):
            ticks = getattr(ax, name + "axis").get_major_ticks()
            assert all(t.tick2line.get_visible() == (axis != name) for t in ticks)
        converted = getattr(secondary, axis + "axis").get_major_ticks()
        assert any(t.tick2line.get_visible() for t in converted)
        assert not any(t.gridline.get_visible() for t in converted)
    finally:
        plt.close(f)


def test_paper_rulers_keep_primary_numbers_and_only_one_grid():
    p = chart().style("modern").secondary_yaxis("Rate")
    p.line("x", "x", axis="y2")
    rc = {
        "xtick.labelbottom": False,
        "ytick.labelleft": False,
        "axes.grid.which": "minor",
    }
    with plt.rc_context(rc):
        f = p.render()
        try:
            primary, twin = f.axes
            assert primary.get_xticklabels() and primary.get_yticklabels()
            assert twin.get_yticklabels()
            assert any(g.get_visible() for g in primary.get_ygridlines())
            assert not any(g.get_visible() for g in twin.get_ygridlines())
            assert all(plt.rcParams[key] == value for key, value in rc.items())
        finally:
            plt.close(f)
