"""Physical-size and data-integrity checks for whitespace-aware print sizing."""

import json
import warnings
from contextlib import contextmanager
from dataclasses import replace

import matplotlib.pyplot as plt
import mudplot as mp
import numpy as np
import pytest
from matplotlib.container import ErrorbarContainer
from mudplot.__main__ import main


def _plot(n=5):
    return (
        mp.plot({"x": list(range(n)), "y": list(range(n))})
        .line("x", "y", marker="o", label="A")
        .labels(x="Load (%)", y="Delay (ms)")
        .style("technical")
        .size(3.5, 3)
    )


@contextmanager
def _balanced(plot, dpi=120):
    old = plt.get_fignums()
    before = plot.to_json()
    fig = mp.render(replace(plot.spec, dpi=dpi), layout_policy="balanced")
    try:
        yield fig
    finally:
        plt.close(fig)
    assert plt.get_fignums() == old
    assert plot.to_json() == before


def test_spacing_uses_final_axes_not_pixels_or_sample_count():
    def weights(n, dpi):
        with _balanced(_plot(n), dpi=dpi) as fig:
            ax = fig.axes[0]
            (line,) = ax.lines
            assert list(line.get_ydata()) == list(range(n))
            key = ax.get_legend().legend_handles[0]
            assert key.get_markersize() == line.get_markersize()
            assert key.get_linewidth() == line.get_linewidth()
            return line.get_markersize(), line.get_linewidth()

    roomy = weights(5, 120)
    assert roomy == pytest.approx(weights(5, 300), abs=0.05)
    crowded = weights(85, 120)
    assert roomy[0] > crowded[0] > 0 and roomy[1] > crowded[1] > 0
    widths = []
    for count in (4, 400):
        x = np.linspace(0, 1, count)
        with _balanced(mp.plot({"x": x, "y": x}).line("x", "y")) as fig:
            line = fig.axes[0].lines[0]
            assert line.get_marker() == "None"
            widths.append(line.get_linewidth())
    assert widths[0] == widths[1]


def test_close_pair_limits_growth_without_moving_either_observation():
    plot = (
        mp.plot({"x": [10, 30, 50], "a": [4, 6, 11], "b": [3, 4, 6]})
        .line("x", "a", marker="o", label="A", href="https://example.org/a")
        .line("x", "b", marker="s", label="B", line_style="--")
        .ylim(0, 28)
        .labels(x="Load (%)", y="Delay (ms)")
        .size(3.5, 2.55)
    )
    sizes = []
    for height in (2.55, 4):
        with _balanced(plot.size(3.5, height)) as fig:
            ax = fig.axes[0]
            a, b = ax.lines
            assert ax.get_ylim() == pytest.approx([0, 28])
            assert tuple(a.get_xydata()[0]) == (10, 4)
            assert tuple(b.get_xydata()[0]) == (10, 3)
            step = ax.bbox.height * 72 / fig.dpi / 28
            ink = sum(l.get_markersize() + l.get_markeredgewidth() for l in (a, b)) / 2
            assert step - ink > 0.5
            sizes.append(a.get_markersize())
    assert sizes[0] < sizes[1]
    report = plot.lint(visual=True, layout_policy="balanced")
    assert not any(i.code == "marker-overlap" for i in report)


def test_tied_observations_keep_their_values_and_do_not_crowd_the_panel():
    values = [0, 1] + [2] * 300 + [3, 4]
    plot = _plot(5)
    with _balanced(plot) as fig:
        reference = fig.axes[0].lines[0]
        size = reference.get_markersize(), reference.get_linewidth()
    tied = (
        mp.plot({"x": values, "y": values})
        .line("x", "y", marker="o", label="A")
        .labels(x="Load (%)", y="Delay (ms)")
        .style("technical")
        .size(3.5, 3)
    )
    for example in (tied, plot.xlim(0, 4)):
        with _balanced(example) as fig:
            (line,) = fig.axes[0].lines
            x = example.spec.data.columns["x"]
            np.testing.assert_array_equal(line.get_xdata(), x)
            assert (line.get_markersize(), line.get_linewidth()) == size


def test_frame_clipped_errorbar_does_not_shrink_interior_line_markers():
    plot = (
        mp.plot({"x": [1, 3], "y": [1, 2], "x2": [0, 4], "m": [5, 5], "e": [1, 1]})
        .line("x", "y", marker="o")
        .errorbar("x2", "m", yerr="e")
        .ylim(0, 7)
        .size(3.5, 3)
    )
    with _balanced(plot.xlim(-1, 5)) as fig:
        ax = fig.axes[0]
        interior = ax.lines[0].get_markersize()
        roomy = ax.containers[0].lines[0].get_markersize()
    with _balanced(plot.xlim(0, 4)) as fig:
        ax = fig.axes[0]
        assert ax.lines[0].get_markersize() == interior
        assert ax.containers[0].lines[0].get_markersize() < roomy
        np.testing.assert_array_equal(ax.get_xlim(), [0, 4])


def test_zero_length_sides_keep_their_endpoints_without_shrinking_other_intervals():
    def measure(lo, hi):
        plot = (
            mp.plot({"x": [1, 2], "y": [1, 2], "lo": lo, "hi": hi})
            .errorbar("x", "y", y_lower="lo", y_upper="hi")
            .ylim(-1, 4)
            .size(3.5, 3)
        )
        with _balanced(plot) as fig:
            body, caps, stems = fig.axes[0].containers[0].lines
            np.testing.assert_allclose(caps[0].get_ydata(), lo)
            np.testing.assert_allclose(caps[1].get_ydata(), hi)
            return body.get_markersize(), stems[0].get_linewidths()[0]

    control = measure([0, 1], [2, 3])
    assert measure([1, 1], [2, 3]) == control
    assert measure([1, 1], [1, 3]) == control


def test_reject_thicker_dashes_if_the_legend_loses_its_only_distinction():
    plot = (
        mp.plot({"x": [1, 2, 3], "a": [1, 2, 4], "b": [3, 4, 8]})
        .line("x", "a", label="First", line_style="-")
        .line("x", "b", label="Second", line_style="--")
        .size(3.5, 3)
        .legend(location="upper left")
        .labels(x="Load", y="Time (s)")
    )
    with plt.rc_context({"legend.handlelength": 1.0}):
        original = plot.render()
        try:
            with _balanced(plot, dpi=plot.spec.dpi) as fig:
                assert "noncolor-cues" in fig.mudplot_quality["repairs"][0]
                original.canvas.draw()
                fig.canvas.draw()
                np.testing.assert_array_equal(
                    fig.canvas.buffer_rgba(), original.canvas.buffer_rgba()
                )
        finally:
            plt.close(original)


def test_interval_endpoints_and_reference_survive_scaling():
    plot = (
        mp.plot({"x": [1, 2], "y": [1, 2], "lo": [0.85, -1], "hi": [2, 3]})
        .errorbar("x", "y", y_lower="lo", y_upper="hi")
        .hline(0, line_width=0.7)
        .ylim(-2, 4)
        .size(3.5, 3.5)
    )
    with _balanced(plot) as fig:
        ax = fig.axes[0]
        (err,) = [c for c in ax.containers if isinstance(c, ErrorbarContainer)]
        body, caps, stems = err.lines
        assert list(caps[0].get_ydata()) == pytest.approx([0.85, -1])
        assert list(caps[1].get_ydata()) == pytest.approx([2, 3])
        radius = (body.get_markersize() + body.get_markeredgewidth()) / 2
        short_stem = ax.bbox.height * 72 / fig.dpi * 0.15 / 6
        assert radius + caps[0].get_markeredgewidth() / 2 < short_stem
        assert len(stems[0].get_segments()) == 2
        assert ax.lines[-1].get_linewidth() == 0.7


@pytest.mark.parametrize("kind", ["bar", "barh"])
def test_dodged_outlines_stay_inside_the_gap_and_keys_match(kind):
    data = {"x": list("ABCABC"), "g": list("aaabbb"), "y": [5, 8, 4, 6, 9, 3]}
    plot = (
        getattr(mp.plot(data), kind)("x", "y", group="g")
        .palette(profile="mono-pattern")
        .legend(location="outside right")
        .size(4, 3.5)
    )
    with _balanced(plot) as fig:
        ax = fig.axes[0]
        keys = ax.get_legend().get_patches()
        widths = {p.get_linewidth() for p in [*ax.patches, *keys]}
        (width,) = widths
        assert width > 0.8
        assert [k.get_hatch() or "" for k in keys] == ["", "//"]
        direction = "intervalx" if kind == "bar" else "intervaly"
        spans = sorted(
            tuple(getattr(p.get_window_extent(), direction)) for p in ax.patches
        )
        for i in (0, 2, 4):
            gap = (spans[i + 1][0] - spans[i][1]) * 72 / fig.dpi
            assert gap > width
    if kind == "bar":
        report = plot.lint(visual=True, layout_policy="balanced")
        (cue,) = [i for i in report if i.code == "noncolor-cues"]
        assert cue.measured and cue.level == "ok"


def test_preserve_explicit_sizes_and_mapped_scatter_on_reopen():
    plot = (
        mp.plot({"x": [1, 2], "y": [2, 3]})
        .line("x", "y", marker="o", marker_size=4.2, line_width=0)
        .line("x", "y", marker="s", marker_size=0)
        .stroke("fine")
        .font(tick_size=9.25)
    )
    with _balanced(mp.Plot.from_json(plot.to_json())) as fig:
        ax = fig.axes[0]
        assert [l.get_markersize() for l in ax.lines] == [4.2, 0]
        assert [l.get_linewidth() for l in ax.lines] == [0, 0.9]
        assert ax.get_xticklabels()[0].get_fontsize() == 9.25
    mapped = mp.plot({"x": [1, 2], "y": [3, 4], "s": [10, 40]}).scatter(
        "x", "y", size="s"
    )
    plain = mapped.render()
    try:
        with _balanced(mapped) as fig:
            np.testing.assert_array_equal(
                fig.axes[0].collections[0].get_sizes(),
                plain.axes[0].collections[0].get_sizes(),
            )
            assert "Kept" in fig.mudplot_quality["repairs"][0]
    finally:
        plt.close(plain)


def test_cli_balanced_export_and_lint_preserve_source(tmp_path, capsys):
    src, output = tmp_path / "s.json", tmp_path / "view.svg"
    plot = _plot()
    mp.save_spec(plot.spec, src)
    original = src.read_bytes()
    args = ["--layout-policy", "balanced", "--json"]
    assert main(["render", str(src), str(output), *args]) == 0
    capsys.readouterr()
    assert 'width="252pt"' in output.read_text(encoding="utf-8")
    assert main(["lint", str(src), *args]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["measurements"]["repairs"]
    assert src.read_bytes() == original


def test_a_warning_as_error_leaves_no_figure_open():
    plot = mp.plot({"m": ["a", "b"], "v": [1, 2]}).bar("m", "v", label="A")
    plot.legend(location="direct")
    before = plt.get_fignums()
    with warnings.catch_warnings():
        warnings.simplefilter("error", UserWarning)
        with pytest.raises(UserWarning):
            plot.render(layout_policy="balanced")
    assert plt.get_fignums() == before


def test_larger_type_never_costs_a_number():
    def shown(figure):
        texts = [t for ax in figure.axes for t in ax.texts if t.get_visible()]
        return sorted(t.get_text() for t in texts)

    data = {"m": ["a", "b"] * 3, "v": [3, 4, 1, 1, 3, 2], "g": list("ppqqrr")}
    plot = mp.plot(data)
    plot.bar("m", "v", group="g", geometry={"multiple": "stack"}, value_labels=".2f")
    for height in (1.2, 1.35, 1.5, 1.65, 1.8):
        plot.size(3.5, height)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            assert shown(plot.render(layout_policy="balanced")) == shown(plot.render())


def test_only_a_moved_legend_is_reported():
    plot = _plot().legend(bbox_to_anchor=[0.5, 0.5])
    with _balanced(plot) as fig:
        assert not any("moved" in note for note in fig.mudplot_quality["repairs"])


def test_equal_numbers_do_not_replace_each_other():
    """A wide flat and a narrow tall bar, whose labels fit in different directions."""

    def shown(figure):
        return [t.get_visible() for ax in figure.axes for t in ax.texts]

    data = {"a": [0.5], "b": [1.5], "flat": [0.075], "tall": [0.4]}
    plot = mp.plot(data).xlim(0, 2).ylim(0, 1)
    stacked = {"geometry": {"multiple": "stack"}, "value_labels": ".0f ms"}
    plot.bar("a", "flat", bar_width=0.6, **stacked)
    plot.bar("b", "tall", bar_width=0.12, **stacked)
    for height in (1.9, 2.0, 2.1, 2.2, 2.3, 2.4):
        plot.size(3.5, height)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            plain, fitted = plot.render(), plot.render(layout_policy="balanced")
        assert all(b >= a for a, b in zip(shown(plain), shown(fitted), strict=True))
