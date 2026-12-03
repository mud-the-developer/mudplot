"""COLOR-06/07: finite patterns complement colour, not unlimited identification."""

import math

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import mudplot as mp
import numpy as np
import pytest
from matplotlib.collections import PathCollection, PolyCollection
from matplotlib.colors import to_rgba
from matplotlib.container import BarContainer
from matplotlib.lines import Line2D
from matplotlib.markers import MarkerStyle
from matplotlib.patches import Patch
from mudplot.color import palette as P


def data(groups):
    return {
        "cat": ["A", "B", "A", "B"] * groups,
        "value": [1, 2, 2, 3] * groups,
        "x": [1, 2, 3, 4] * groups,
        "g": [f"g{i}" for i in range(groups) for _ in range(4)],
    }


def handles(ax):
    leg = ax.get_legend()
    assert leg is not None
    return leg.legend_handles


@pytest.mark.parametrize("kind", ["bar", "box", "violin"])
def test_fill_hatches_repeat_finitely_and_match_legends_panels(kind):
    rows = data(7)
    if kind != "bar":
        rows["cat"] = ["A"] * len(rows["value"])
    p = mp.plot(rows).layout(1, 2).size(10, 4)
    for panel in (0, 1):
        if kind == "bar":
            p.bar("cat", "value", group="g", panel=panel)
        else:
            getattr(p, kind)("cat", "value", group="g", panel=panel)
    fig = p.render()
    expected = p.spec.theme.hatches
    try:
        observed = []
        for ax in fig.axes:
            if kind == "bar":
                patterns = [
                    container.patches[0].get_hatch()
                    for container in ax.containers
                    if isinstance(container, BarContainer)
                ]
            elif kind == "box":
                patterns = [patch.get_hatch() for patch in ax.patches]
            else:
                patterns = [
                    body.get_hatch()
                    for body in ax.collections
                    if isinstance(body, PolyCollection)
                    and np.asarray(body.get_facecolor()).size
                ]
            assert patterns == [expected[i % len(expected)] for i in range(7)]
            actual_handles = handles(ax)
            patch_handles = [h for h in actual_handles if isinstance(h, Patch)]
            assert len(patch_handles) == len(actual_handles)
            assert [h.get_hatch() for h in patch_handles] == patterns
            assert patterns[0] == patterns[len(expected)]
            observed.append(patterns)
        assert observed[0] == observed[1]
    finally:
        plt.close(fig)


@pytest.mark.parametrize("map_style", [False, True])
def test_mono_semantic_scatter_needs_style_mapping_for_distinct_glyphs(map_style):
    p = mp.plot(data(3)).palette(profile="mono-pattern")
    p.scatter("x", "value", hue="g", style="g" if map_style else None)
    fig = p.render()
    try:
        ax = fig.axes[0]
        glyphs = {
            collection.get_paths()[0].vertices.tobytes()
            for collection in ax.collections
            if isinstance(collection, PathCollection)
        }
        assert len(glyphs) == (3 if map_style else 1)
        for item in ax.collections:
            if isinstance(item, PathCollection):
                assert np.allclose(item.get_facecolors()[:, :3], 132 / 255)
        legends = handles(ax)
        assert len({h.get_marker() for h in legends if isinstance(h, Line2D)}) == (
            3 if map_style else 1
        )
    finally:
        plt.close(fig)


@pytest.mark.parametrize("kind", ["line", "scatter"])
def test_grouped_point_line_cycles_and_guides_match_but_are_finite(kind):
    p = mp.plot(data(9)).layout(1, 2).size(10, 4)
    for panel in (0, 1):
        getattr(p, kind)("x", "value", group="g", panel=panel)
    fig = p.render()
    try:
        for ax in fig.axes:
            legends = handles(ax)
            if kind == "line":
                assert [a.get_marker() for a in ax.lines] == [
                    p.spec.theme.markers[i % len(p.spec.theme.markers)]
                    for i in range(9)
                ]
                assert [a.get_linestyle() for a in ax.lines] == [
                    p.spec.theme.line_styles[i % len(p.spec.theme.line_styles)]
                    for i in range(9)
                ]
                line_handles = [h for h in legends if isinstance(h, Line2D)]
                assert len(line_handles) == len(legends)
                assert [(h.get_marker(), h.get_linestyle()) for h in line_handles] == [
                    (a.get_marker(), a.get_linestyle()) for a in ax.lines
                ]
                period = math.lcm(
                    len(p.spec.theme.markers), len(p.spec.theme.line_styles)
                )
                assert period == 8
                assert line_handles[0].get_marker() == line_handles[period].get_marker()
            else:
                assert len(ax.collections) == len(legends) == 9
                scatter_handles = [h for h in legends if isinstance(h, PathCollection)]
                assert len(scatter_handles) == len(legends)
                for artist, handle in zip(ax.collections, scatter_handles, strict=True):
                    np.testing.assert_allclose(
                        np.asarray(artist.get_paths()[0].vertices),
                        np.asarray(handle.get_paths()[0].vertices),
                    )
                np.testing.assert_allclose(
                    np.asarray(scatter_handles[0].get_paths()[0].vertices),
                    np.asarray(scatter_handles[8].get_paths()[0].vertices),
                )
    finally:
        plt.close(fig)


@pytest.mark.parametrize("profile", ["lightstep", "mono-lightstep"])
@pytest.mark.parametrize("kind", ["bar", "barh", "stacked", "barplot", "countplot"])
def test_lightstep_six_fills_match_all_bars_and_legend_after_reopen(profile, kind):
    plot = mp.plot(data(6)).palette(profile=profile)
    if kind == "countplot":
        plot.countplot("cat", group="g")
    elif kind == "stacked":
        plot.bar("x", "value", group="g", geometry={"multiple": "stack"})
    else:
        opts = {"errorbar": None} if kind == "barplot" else {}
        getattr(plot, kind)("cat", "value", group="g", **opts)
    fig = mp.Plot.from_json(plot.to_json(), strict_fields=True).render()
    try:
        ax = fig.axes[0]
        expected = plot.spec.theme.hatches[:6]
        assert len(set(expected)) == 6
        assert [h.get_hatch() or "" for h in handles(ax)] == expected
        for bars, hatch in zip(ax.containers, expected, strict=True):
            assert {p.get_hatch() or "" for p in bars.patches} == {hatch}
    finally:
        plt.close(fig)


@pytest.mark.parametrize("profile", ["lightstep", "mono-lightstep"])
@pytest.mark.parametrize("kind", ["lineplot", "scatter", "swarmplot"])
@pytest.mark.parametrize("semantic", [False, True])
def test_lightstep_six_native_markers_match_series_and_guides(profile, kind, semantic):
    p = mp.plot(data(6)).palette(profile=profile)
    roles = {"semantics": {"hue": "g"}} if semantic else {"group": "g"}
    x = "cat" if kind == "swarmplot" else "x"
    getattr(p, kind)(
        x, "value", **roles, **({"errorbar": None} if kind == "lineplot" else {})
    )
    fig = p.render()
    try:
        ax = fig.axes[0]
        expected = p.spec.theme.markers[:6]
        assert len(set(expected)) == 6
        guides = handles(ax)
        if kind == "lineplot":
            assert [a.get_marker() for a in ax.lines if len(a.get_xdata())] == expected
        else:
            paths = (
                ax.collections[0].get_paths()[::4]
                if kind == "swarmplot"
                else [c.get_paths()[0] for c in ax.collections]
            )
            for marker, path in zip(expected, paths, strict=True):
                style = MarkerStyle(marker)
                np.testing.assert_allclose(
                    path.vertices,
                    style.get_transform().transform(style.get_path().vertices),
                )
        for marker, guide in zip(expected, guides, strict=True):
            if isinstance(guide, PathCollection):
                style = MarkerStyle(marker)
                np.testing.assert_allclose(
                    guide.get_paths()[0].vertices,
                    style.get_transform().transform(style.get_path().vertices),
                )
            else:
                assert guide.get_marker() == marker
    finally:
        plt.close(fig)


@pytest.mark.parametrize("profile", ["lightstep", "mono-lightstep"])
@pytest.mark.parametrize(
    ("kind", "semantic"),
    [
        ("lineplot", False),
        ("lineplot", True),
        ("line", True),
        ("scatter", True),
    ],
)
@pytest.mark.parametrize("reserve", [False, True])
def test_one_observed_series_uses_a_cue_only_for_a_multi_level_domain(
    profile, kind, semantic, reserve
):
    p = mp.plot({"x": [1, 2], "y": [3, 4], "g": ["A", "A"]}).palette(profile=profile)
    p.encoding(markers=["D", "s"])
    order = {"hue_order": ["absent", "A"]} if reserve else {}
    roles = (
        {"semantics": {"hue": "g", **order}} if semantic else {"group": "g", **order}
    )
    getattr(p, kind)(
        "x", "y", **roles, **({"errorbar": None} if kind == "lineplot" else {})
    )
    fig = p.render()
    try:
        ax = fig.axes[0]
        (guide,) = handles(ax)
        expected = "s" if reserve else "o" if kind == "scatter" else "None"
        assert guide.get_marker() == expected
        if kind == "scatter":
            (collection,) = ax.collections
            style = MarkerStyle(expected)
            np.testing.assert_array_equal(
                collection.get_paths()[0].vertices,
                style.get_path().transformed(style.get_transform()).vertices,
            )
        else:
            (line,) = [line for line in ax.lines if len(line.get_xdata())]
            assert line.get_marker() == expected
    finally:
        plt.close(fig)


@pytest.mark.parametrize("kind", ["line", "bar", "barh"])
def test_lightstep_separately_labelled_series_and_old_tone_only_files(kind):
    p = mp.plot({"x": [0, 1], **{f"y{i}": [1 + i, 2 + i] for i in range(6)}})
    for i in range(6):
        getattr(p, kind)("x", f"y{i}", label=f"method {i}")
    p.palette(profile="mono-lightstep")
    original = p.to_json()
    for enabled in (True, False):
        spec = p.spec.to_dict()
        spec["theme"]["redundant_encoding"] = enabled
        restored = mp.FigureSpec.from_dict(spec, strict_fields=True)
        fig = mp.render(restored)
        try:
            ax = fig.axes[0]
            guides = handles(ax)
            if kind == "line":
                actual = [line.get_marker() for line in ax.lines]
                assert [guide.get_marker() for guide in guides] == actual
            else:
                actual = [bars.patches[0].get_hatch() or "" for bars in ax.containers]
                assert [guide.get_hatch() or "" for guide in guides] == actual
            assert len(set(actual)) == (6 if enabled else 1)
            if kind != "barh":
                for visual in (True, False):
                    (finding,) = [
                        issue
                        for issue in mp.lint_figure(restored, visual=visual)
                        if issue.code == "noncolor-cues"
                    ]
                    assert finding.measured and finding.level == (
                        "ok" if enabled else "warning"
                    )
        finally:
            plt.close(fig)
    assert original == p.to_json()


@pytest.mark.parametrize("profile", ["lightstep", "mono-lightstep"])
@pytest.mark.parametrize("horizontal", [True, False])
def test_labelled_horizontal_and_ordered_lines_match_their_guides(profile, horizontal):
    categories = ["first", "second"]
    p = mp.plot(
        {
            "step": [2, 1] if horizontal else categories,
            "a": [3, 5],
            "b": [2, 4],
        }
    ).palette(profile=profile)
    options = (
        {"orient": "h"}
        if horizontal
        else {
            "line": {"predictor": "categorical"},
            "order": categories[::-1],
        }
    )
    p.line("step", "a", label="A", **options).line("step", "b", label="B", **options)
    fig = p.render()
    try:
        ax = fig.axes[0]
        for series in (ax.lines, handles(ax)):
            assert [(line.get_marker(), line.get_linestyle()) for line in series] == [
                ("o", "-"),
                ("s", "--"),
            ]
        assert [t.get_text() for t in ax.get_legend().get_texts()] == ["A", "B"]
    finally:
        plt.close(fig)


def test_lightstep_hue_hatch_stays_with_its_group_when_outline_width_varies():
    p = mp.plot(
        {
            "x": ["a"] * 4,
            "y": [1, 2, 3, 4],
            "g": ["A", "A", "B", "B"],
            "s": ["lo", "hi", "lo", "hi"],
        }
    )
    p.palette(profile="mono-lightstep").barplot(
        "x",
        "y",
        errorbar=None,
        semantics={
            "hue": "g",
            "size": "s",
            "size_kind": "categorical",
            "hue_order": ["missing", "B", "A"],
        },
    )
    fig = p.render()
    try:
        ax = fig.axes[0]
        legend = ax.get_legend()
        by_name = {
            t.get_text(): h.get_hatch()
            for t, h in zip(legend.get_texts(), handles(ax), strict=True)
        }
        assert by_name["hue: g=B"] == "//" and by_name["hue: g=A"] == "xx"
        for bars in ax.containers:
            body = bars.patches[0]
            idx = p.spec.theme.palette.colors.index(
                matplotlib.colors.to_hex(body.get_facecolor()).upper()
            )
            assert body.get_hatch() == p.spec.theme.hatches[idx]
    finally:
        plt.close(fig)


def test_grayscale_is_linear_relative_luminance_not_ideal_equal_lightness():
    pal = P.qualitative(6, lightness_jitter=0)
    assert np.ptp(pal.lch[:, 0]) == 0
    rgb = pal.srgb
    linear = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    Y = linear @ np.array([0.2126, 0.7152, 0.0722])
    expected = np.where(Y <= 0.0031308, 12.92 * Y, 1.055 * Y ** (1 / 2.4) - 0.055)
    gray = pal.grayscale_srgb()
    np.testing.assert_allclose(
        gray, np.repeat(expected[:, None], 3, axis=1), atol=1e-12
    )
    assert np.ptp(gray[:, 0]) < 0.001 and pal.report()["grayscale_safe"] is False


def test_public_docs_describe_finite_patterns_and_measured_report_conditions():
    from pathlib import Path

    reference = mp.reference_markdown()
    assert "cycles are finite and repeat" in reference
    assert "not printing/accessibility certification" in reference
    root = Path(__file__).resolve().parents[1]
    assert "regardless of colour count" not in (root / "README.md").read_text(
        encoding="utf-8"
    )
    assert "색상 개수와 상관없이" not in (root / "README.ko.md").read_text(
        encoding="utf-8"
    )


def test_single_column_palette_quality_does_not_imply_pattern_distinction():
    p = (
        mp.plot(data(6))
        .line("x", "value", group="g", line_width=0.6, marker_size=2)
        .tex_size("ieee", columns=1)
        .labels(title="Six groups")
        .encoding(redundant_encoding=True)
    )
    fig = p.render()
    try:
        assert fig.get_size_inches()[0] == pytest.approx(
            mp.TEX_PRESETS["ieee"].columnwidth_pt / 72.27
        )
        assert (
            len({(a.get_marker(), a.get_linestyle()) for a in fig.axes[0].lines}) == 6
        )
        assert all(
            a.get_linewidth() == 0.6 and a.get_markersize() == 2
            for a in fig.axes[0].lines
        )
        assert all(to_rgba(a.get_color())[3] > 0 for a in fig.axes[0].lines)
    finally:
        plt.close(fig)
