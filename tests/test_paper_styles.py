"""A paper style changes how to read the axes, never what the marks encode."""

import json

import matplotlib.pyplot as plt
import mudplot as mp
import pytest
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
