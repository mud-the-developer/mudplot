"""Publication mark diagnostics must describe output, not palette intentions."""

import xml.etree.ElementTree as ET

import matplotlib as mpl
import matplotlib.pyplot as plt
import mudplot as mp
import pytest
from matplotlib.container import BarContainer
from matplotlib.legend import Legend
from matplotlib.legend_handler import HandlerLine2D
from matplotlib.lines import Line2D
from PIL import Image


def rows(n):
    return {
        "x": [1, 2] * n,
        "y": [y for y in range(1, n + 1) for _ in range(2)],
        "g": [f"g{i}" for i in range(n) for _ in range(2)],
    }


MARK_CODES = {
    "color-separation",
    "grayscale-separation",
    "noncolor-cues",
    "background-contrast",
}


def check(report, code):
    return [i for i in report if i.code == code]


def unmeasured(report):
    """The single note about unread marks; none of the checks may also claim them."""
    (note,) = check(report, "unmeasured")
    assert note.measured is False and note.panel == 0 and note.suggestion
    return note


@pytest.mark.parametrize("kind", ["line", "scatter", "bar"])
def test_same_fill_is_independent_of_six_visible_glyphs(kind):
    p = mp.plot(rows(6)).palette(colors=["#807D00"])
    getattr(p, kind)("x", "y", group="g")
    for visual in (False, True):
        r = p.lint(visual=visual)
        for code in ("color-separation", "grayscale-separation"):
            (issue,) = check(r, code)
            assert (
                issue.level == "warning" and issue.measured and "0.00" in issue.message
            )
            assert issue.layer == 0 and issue.group == "g0" and "'g1'" in issue.message
            assert issue.legend_entry == (0 if visual else None)
        (cue,) = check(r, "noncolor-cues")
        assert cue.level == "ok" and cue.measured


@pytest.mark.parametrize(
    ("hatches", "distinct"),
    [
        (["+", "-|"], False),
        (["x", "/\\"], False),
        ([".o", "o."], False),
        (["+", "++"], True),
    ],
)
def test_bar_cues_follow_exported_hatch_paths(tmp_path, hatches, distinct):
    spec = mp.plot(rows(2)).bar("x", "y", group="g").palette(colors=["#807D00"]).spec
    spec.theme.hatches = hatches
    path = tmp_path / "hatches.svg"
    plt.close(mp.save(spec, str(path)))
    ns = {"s": "http://www.w3.org/2000/svg"}
    patterns = ET.parse(path).findall(".//s:pattern/s:path", ns)
    assert len({p.attrib["d"] for p in patterns}) == (2 if distinct else 1)
    for visual in (False, True):
        (issue,) = check(mp.lint_figure(spec, visual=visual), "noncolor-cues")
        assert issue.measured and issue.level == ("ok" if distinct else "warning")


def test_forced_same_glyph_and_ungrouped_lines_report_actual_peer():
    p = mp.plot(rows(3)).layout(1, 2).size(10, 4).palette(colors=["#555555"])
    p.line("x", "y", group="g", marker="o", line_style="-")
    for i in range(3):
        p.line("x", "y", label=str(i), panel=1)
    for visual in (False, True):
        a, b = check(p.lint(visual=visual), "noncolor-cues")
        assert a.level == b.level == "warning" and a.measured and b.measured
        assert (a.panel, a.layer, a.group) == (0, 0, "g0")
        assert "panel 0 layer 0 group 'g1'" in a.message
        assert (b.panel, b.layer, b.group) == (1, 0, None)
        assert "panel 1 layer 1" in b.message


def test_legacy_generated_palette_matches_three_color_cycle_png(tmp_path):
    p = mp.plot(rows(2)).palette(colors=None)
    p.line("x", "y", group="g", line_width=5, line_style="-")
    p.legend(False)
    fig = p.save(tmp_path / "two.png")
    try:
        with Image.open(tmp_path / "two.png") as image:
            ax = fig.axes[0]
            observed = []
            for series_y in (1, 2):
                x, y = ax.transData.transform((1.5, series_y))
                pixel = image.getpixel((int(x), image.height - int(y) - 1))
                assert isinstance(pixel, tuple)
                observed.append("#" + bytes(pixel[:3]).hex().upper())
    finally:
        plt.close(fig)
    assert observed == ["#EF6C77", "#00B0B0"]
    for visual in (False, True):
        r = p.lint(visual=visual)
        assert [
            i.message.split(": ")[-2].split()[0]
            for i in check(r, "background-contrast")
        ] == observed
        (issue,) = check(r, "color-separation")
        assert (
            issue.measured and "16.58" in issue.message and issue.legend_entry is None
        )


@pytest.mark.parametrize(
    ("profile", "palette"),
    [
        (None, mp.plot({}).palette(profile="contrast").spec.theme.palette.colors),
        (
            "equal-lightness-blue",
            ["#0081FF", "#249388", "#D56210", "#9179B4", "#928356", "#E24C85"],
        ),
        (
            "equal-lightness",
            ["#DA5966", "#A08019", "#00966C", "#009396", "#0987E3", "#D45891"],
        ),
        (
            "lightstep",
            ["#9A1C35", "#A17F19", "#008663", "#006767", "#4264BF", "#E3659F"],
        ),
        ("mono-pattern", ["#848484"]),
        (
            "mono-lightstep",
            ["#505050", "#838383", "#757575", "#5C5C5C", "#696969", "#919191"],
        ),
    ],
)
def test_categorical_inks_match_saved_png_and_warn_on_repetition(
    tmp_path, profile, palette
):
    p = mp.plot(rows(7)).line("x", "y", group="g", line_width=5, line_style="-")
    if profile is not None:
        p.palette(profile=profile)
    p.legend(False)
    path = tmp_path / "series.mplot.json"
    mp.save_spec(p.spec, path)
    reopened = mp.load_spec(path, strict_fields=True)
    assert reopened.theme.palette.colors == palette
    image_path = tmp_path / "series.png"
    fig = mp.save(reopened, str(image_path))
    try:
        ax = fig.axes[0]
        with Image.open(image_path) as image:
            rgb = image.convert("RGB")
            inks = []
            for series_y in range(1, 8):
                x, y = ax.transData.transform((1.5, series_y))
                pixel = rgb.getpixel((int(x), rgb.height - int(y) - 1))
                assert isinstance(pixel, tuple)
                inks.append("#" + bytes(pixel).hex().upper())
        assert inks == [palette[i % len(palette)] for i in range(7)]
    finally:
        plt.close(fig)
    for visual in (False, True):
        (issue,) = check(mp.lint_figure(reopened, visual=visual), "color-separation")
        assert issue.level == "warning" and issue.measured and "0.00" in issue.message


@pytest.mark.parametrize("policy", ["smart", "smart-print"])
@pytest.mark.parametrize(
    "profile",
    [
        None,
        "equal-lightness-blue",
        "equal-lightness",
        "legacy",
        "lightstep",
        "mono-pattern",
        "mono-lightstep",
        "mono-tones",
    ],
)
def test_smart_layout_keeps_literal_inks_and_legacy_publication_theme(policy, profile):
    p = mp.plot(rows(2)).line("x", "y", group="g")
    if profile:
        p.palette(profile=profile)
    source = p.to_json()
    reopened = mp.Plot.from_json(source)
    legacy = profile == "legacy"
    cycle = p.spec.theme.palette.colors or mp.color_palette(3, preset="soft").hex
    expected = [cycle[i % len(cycle)] for i in range(2)]
    fig = reopened.render(layout_policy=policy)
    try:
        ax = fig.axes[0]
        assert [line.get_color() for line in ax.lines] == expected
        assert any(line.get_visible() for line in ax.get_ygridlines()) == legacy
    finally:
        plt.close(fig)
    findings = check(
        reopened.lint(visual=True, layout_policy=policy), "background-contrast"
    )
    assert [i.message.split(": ")[-2].split()[0] for i in findings] == expected
    assert reopened.to_json() == source


@pytest.mark.parametrize("profile", ["mono-pattern", "mono-lightstep", "mono-tones"])
def test_print_profiles_distinguish_grouped_bars_by_the_promised_cue(tmp_path, profile):
    p = mp.plot(rows(6)).bar("x", "y", group="g").palette(profile=profile)
    patterned = profile != "mono-tones"
    single_grey = profile == "mono-pattern"
    path = tmp_path / "bars.svg"
    fig = p.save(path)
    try:
        ax = fig.axes[0]
        patches = [c.patches[0] for c in ax.containers]
        guides = ax.get_legend().legend_handles
        hatches = [p.get_hatch() or "" for p in patches]
        assert [h.get_hatch() or "" for h in guides] == hatches
        assert len(set(hatches)) == (6 if patterned else 1)
        inks = [p.get_facecolor()[:3] for p in patches]
        assert len(set(inks)) == (1 if single_grey else 6)
        assert all(r == g == b for r, g, b in inks)
        assert (
            bool(ET.parse(path).findall(".//{http://www.w3.org/2000/svg}pattern"))
            == patterned
        )
    finally:
        plt.close(fig)
    for visual in (False, True):
        report = p.lint(visual=visual)
        (gap,) = check(report, "grayscale-separation")
        (cues,) = check(report, "noncolor-cues")
        assert gap.measured and gap.level == ("warning" if single_grey else "ok")
        assert cues.measured and cues.level == ("ok" if patterned else "warning")


def test_custom_long_and_short_cycles_and_layer_override_dont_advance_cursor():
    colors = ["#112233", "#667788", "#994433", "#22AAEE"]
    for n, palette in ((2, colors), (5, colors[:2])):
        p = mp.plot(rows(n)).palette(colors=palette)
        p.line("x", "y", color="#010203").scatter("x", "y", group="g")
        expected = ["#010203", *(palette[i % len(palette)] for i in range(n))]
        for visual in (False, True):
            r = p.lint(visual=visual)
            assert [
                i.message.split(": ")[-2].split()[0]
                for i in check(r, "background-contrast")
            ] == expected


def test_locations_follow_displayed_primary_then_twin_handles_not_legend_text():
    p = mp.plot(rows(2)).layout(1, 2).size(10, 4).secondary_yaxis("Rate")
    p.line("x", "y", label="g0", citation="twin", axis="y2")
    p.line("x", "y", group="g", references={"g0": mp.Reference(citation="group")})
    p.line("x", "y", label="g0", citation="primary")
    p.line("x", "y", label="g0", citation="hidden", panel=1).legend(False, panel=1)
    p.palette(colors=["#555555"])
    r = p.lint(visual=True, bib=mp.ReferenceCatalog())
    sites = [
        (i.panel, i.layer, i.group, i.legend_entry) for i in check(r, "bib-missing")
    ]
    assert sites == [
        (0, 0, None, 3),
        (0, 1, "g0", 0),
        (0, 2, None, 2),
        (1, 0, None, None),
    ]
    assert all(i.measured is None for i in check(r, "bib-missing"))
    assert "legend entry 3" in str(check(r, "bib-missing")[0])
    assert not r.to_dict()["ok"]


@pytest.mark.parametrize("appearance", [{"alpha": 0}, {"marker_size": 0}])
def test_invisible_scatter_never_passes_mark_checks(appearance):
    p = mp.plot(rows(2)).scatter("x", "y", group="g", **appearance)
    for visual in (False, True):
        r = p.lint(visual=visual)
        note = unmeasured(r)
        assert note.level == "warning" and "2 of 2 series" in note.message
        assert note.layer == 0
        assert not MARK_CODES & {i.code for i in r}


def test_unmeasured_adaptive_scalar_plot_and_composited_opaque_paper():
    p = mp.plot(rows(2)).scatter("x", "y", c="y")
    r = p.lint(visual=True, layout_policy="smart")
    # Colour stands for a number here, so there are no series to tell apart.
    assert unmeasured(r).level == "ok"
    assert not MARK_CODES & {i.code for i in r}
    with mpl.rc_context({"axes.facecolor": "black"}):
        p = mp.plot(rows(2)).scatter("x", "y", color="#FFFFFF", alpha=0.5)
        for visual in (False, True):
            (contrast,) = check(p.lint(visual=visual), "background-contrast")
            assert (
                "#808080 on #000000" in contrast.message
                and "5.28:1" in contrast.message
            )
            assert contrast.level == "ok" and contrast.measured


def test_no_colour_credit_for_a_single_unmarked_point():
    p = mp.plot({"x": [0], "y": [1]}).line("x", "y", color="#000000")
    for visual in (False, True):
        report = p.lint(visual=visual)
        assert unmeasured(report).level == "warning"
        assert not check(report, "background-contrast")


def test_displayed_guide_cannot_claim_markers_suppressed_by_native_handler():
    p = mp.plot(rows(2)).line("x", "y", group="g", line_style="-")
    with mpl.rc_context({"legend.markerscale": 0}):
        cues = check(p.lint(visual=True), "noncolor-cues")
    assert {i.legend_entry for i in cues} == {0, 1}
    assert all(i.measured is False and i.level == "warning" for i in cues)


def test_zero_length_legend_handle_cannot_distinguish_unmarked_line_styles():
    p = mp.plot(rows(2))
    p.line("x", "y", label="A", line_style="-")
    p.line("x", "y", label="B", line_style="--")
    with mpl.rc_context({"legend.handlelength": 0}):
        cues = check(p.lint(visual=True), "noncolor-cues")
    assert {i.legend_entry for i in cues} == {0, 1}
    assert all(i.level == "warning" and i.measured is False for i in cues)


@pytest.mark.parametrize(("second", "level"), [("o", "warning"), ("s", "ok")])
def test_zero_length_marked_legend_compares_only_visible_markers(second, level):
    p = mp.plot(rows(2))
    p.line("x", "y", label="A", marker="o", line_style="-", color="#333333")
    p.line("x", "y", label="B", marker=second, line_style="--", color="#333333")
    with mpl.rc_context({"legend.handlelength": 0}):
        (issue,) = check(p.lint(visual=True), "noncolor-cues")
    assert issue.measured and issue.level == level


def _legend_line_spec(styles, *, markers=("o", "o"), marker_size=4, width=1, dpi=288):
    p = mp.plot(rows(2)).size(3.2, 2.4)
    for label, style, marker in zip(("A", "B"), styles, markers, strict=True):
        p.line(
            "x",
            "y",
            label=label,
            color="#333333",
            line_style=style,
            marker=marker,
            marker_size=marker_size,
            line_width=width,
        )
    spec = p.spec
    spec.dpi = dpi
    spec.theme.font.tick_size = 10
    return spec


@pytest.mark.parametrize(
    ("dpi", "length", "second_marker", "expected"),
    [
        (72, 0.5, "o", "warning"),
        (288, 0.5, "o", "warning"),
        (288, 0.5, "s", "ok"),
        (72, 3, "o", "ok"),
    ],
)
def test_compact_first_dash_looks_solid_but_visible_markers_still_count(
    dpi, length, second_marker, expected
):
    spec = _legend_line_spec(("-", "--"), markers=("o", second_marker), dpi=dpi)
    with mpl.rc_context(
        {
            "legend.handlelength": length,
            "lines.scale_dashes": False,
            "lines.dashed_pattern": [8, 4],
        }
    ):
        (issue,) = check(mp.lint_figure(spec, visual=True), "noncolor-cues")
    assert issue.level == expected
    assert issue.legend_entry in (0, 1)
    if expected == "ok":
        assert issue.measured


@pytest.mark.parametrize(
    ("length", "shorten_second", "expected"),
    [(1.2, False, "warning"), (3, True, "warning"), (3, False, "ok")],
)
def test_legend_compares_visible_dash_prefixes(
    monkeypatch, length, shorten_second, expected
):
    class ShorterKey(HandlerLine2D):
        def create_artists(self, legend, orig_handle, *args):
            artists = super().create_artists(legend, orig_handle, *args)
            if orig_handle.get_label() == "B":
                key = artists[0]
                key.set_xdata(key.get_xdata() * 0.4)
            return artists

    if shorten_second:
        monkeypatch.setitem(Legend.get_default_handler_map(), Line2D, ShorterKey())
    spec = _legend_line_spec(("--", "-."), marker_size=2)
    with mpl.rc_context(
        {
            "legend.handlelength": length,
            "lines.scale_dashes": False,
            "lines.dashed_pattern": [4, 4, 5, 4],
            "lines.dashdot_pattern": [4, 4, 5, 10],
        }
    ):
        (issue,) = check(mp.lint_figure(spec, visual=True), "noncolor-cues")
    assert issue.level == expected


@pytest.mark.parametrize(("cap", "expected"), [("butt", "ok"), ("round", "warning")])
def test_legend_dash_caps_can_close_gaps(cap, expected):
    spec = _legend_line_spec(("-", "--"), width=4, marker_size=7)
    with mpl.rc_context(
        {
            "legend.handlelength": 4,
            "lines.scale_dashes": False,
            "lines.dashed_pattern": [6, 2],
            "lines.dash_capstyle": cap,
        }
    ):
        (issue,) = check(mp.lint_figure(spec, visual=True), "noncolor-cues")
    assert issue.level == expected


@pytest.mark.parametrize(("size", "expected"), [(2, "ok"), (10, "warning")])
def test_center_marker_can_hide_the_only_legend_dash_gap(size, expected):
    spec = _legend_line_spec(("-", "--"), marker_size=size)
    with mpl.rc_context(
        {
            "legend.handlelength": 2,
            "legend.numpoints": 1,
            "lines.scale_dashes": False,
            "lines.dashed_pattern": [6, 8, 24, 8],
        }
    ):
        (issue,) = check(mp.lint_figure(spec, visual=True), "noncolor-cues")
    assert issue.level == expected


@pytest.mark.parametrize(("phase", "expected"), [(0, "warning"), (7, "ok")])
def test_legend_dash_phase_changes_whether_a_gap_is_drawn(monkeypatch, phase, expected):
    class PhasedKey(HandlerLine2D):
        def create_artists(self, legend, orig_handle, *args):
            artists = super().create_artists(legend, orig_handle, *args)
            if orig_handle.get_linestyle() == "--":
                artists[0].set_linestyle((phase, [18, 4, 15, 4]))
            return artists

    monkeypatch.setitem(Legend.get_default_handler_map(), Line2D, PhasedKey())
    spec = _legend_line_spec(("-", "--"), marker_size=2)
    with mpl.rc_context(
        {
            "legend.handlelength": 2,
            "legend.numpoints": 1,
            "lines.scale_dashes": False,
            "lines.dashed_pattern": [18, 4, 15, 4],
        }
    ):
        (issue,) = check(mp.lint_figure(spec, visual=True), "noncolor-cues")
    assert issue.level == expected


def test_legend_line_extending_off_canvas_is_unmeasured(monkeypatch):
    class ClippedKey(HandlerLine2D):
        def create_artists(self, legend, orig_handle, *args):
            artists = super().create_artists(legend, orig_handle, *args)
            if orig_handle.get_label() == "B":
                key = artists[0]
                key.set_xdata(key.get_xdata() * 100)
            return artists

    monkeypatch.setitem(Legend.get_default_handler_map(), Line2D, ClippedKey())
    spec = _legend_line_spec(("-", "--"), markers=("o", "s"))
    (issue,) = check(mp.lint_figure(spec, visual=True), "noncolor-cues")
    assert issue.legend_entry == 1
    assert issue.level == "warning" and not issue.measured


def test_legend_marker_covering_all_stroke_matches_a_marker_only_peer():
    spec = _legend_line_spec(("-", "--"), marker_size=10)
    spec.panels[0].layers[0].line_width = 0
    with mpl.rc_context(
        {
            "legend.handlelength": 0.5,
            "legend.numpoints": 1,
            "lines.scale_dashes": False,
            "lines.dashed_pattern": [8, 4],
        }
    ):
        (issue,) = check(mp.lint_figure(spec, visual=True), "noncolor-cues")
    assert issue.level == "warning" and issue.measured


@pytest.mark.parametrize("shown", [0, 1])
@pytest.mark.parametrize(
    ("length", "marker_size", "unguided_style", "expected"),
    [
        (0, 4, "-.", "warning"),
        (0.5, 10, "-.", "warning"),
        (0.5, 2, "-.", "warning"),
        (3, 4, "-", "ok"),
    ],
)
def test_single_dashed_key_needs_visible_stroke_difference_from_unguided_peer(
    shown, length, marker_size, unguided_style, expected
):
    styles = ("--", unguided_style) if shown == 0 else (unguided_style, "--")
    spec = _legend_line_spec(styles, marker_size=marker_size)
    spec.panels[0].layers[1 - shown].label = None
    with mpl.rc_context(
        {
            "legend.handlelength": length,
            "legend.numpoints": 1,
            "lines.scale_dashes": False,
            "lines.dashed_pattern": [8, 4],
            "lines.dashdot_pattern": [8, 4, 6, 4],
        }
    ):
        (issue,) = check(mp.lint_figure(spec, visual=True), "noncolor-cues")
    assert issue.level == expected
    assert issue.measured is (expected == "ok")
    if expected == "warning":
        assert (issue.layer, issue.legend_entry) == (shown, 0)


@pytest.mark.parametrize("shown", [0, 1])
@pytest.mark.parametrize("marker", [None, "o"])
@pytest.mark.parametrize(("length", "expected"), [(0.5, "warning"), (3, "ok")])
def test_labeled_solid_key_measures_unguided_dash_on_the_same_geometry(
    shown, marker, length, expected
):
    styles = ("-", "--") if shown == 0 else ("--", "-")
    spec = _legend_line_spec(styles, markers=(marker, marker))
    spec.theme.redundant_encoding = False
    spec.panels[0].layers[1 - shown].label = None
    with mpl.rc_context(
        {
            "legend.handlelength": length,
            "legend.numpoints": 1,
            "lines.scale_dashes": False,
            "lines.dashed_pattern": [8, 4],
        }
    ):
        (issue,) = check(mp.lint_figure(spec, visual=True), "noncolor-cues")
    assert issue.level == expected
    assert issue.measured is (expected == "ok")
    if expected == "warning":
        assert (issue.layer, issue.legend_entry) == (shown, 0)


def test_short_dash_cannot_distinguish_short_segment():
    p = mp.plot({"x": [0, 0.00001], "y": [1, 1]}).line(
        "x", "y", line_style="--", color="#111111"
    )
    spec = p.spec
    spec.panels[0].x.limits = [0, 10]
    report = mp.lint_figure(spec, visual=True)
    assert unmeasured(report).level == "warning"
    assert not check(report, "noncolor-cues")


def test_long_dashed_curve_is_not_mistaken_for_its_short_sample_spacing():
    p = mp.plot({"x": list(range(1000)), "a": [1] * 1000, "b": [2] * 1000})
    p.line("x", "a", label="A", color="#444")
    p.line("x", "b", label="B", color="#444444", line_style="--")
    report = p.lint(visual=True)
    (cue,) = check(report, "noncolor-cues")
    (color,) = check(report, "color-separation")
    assert cue.measured and cue.level == "ok"
    assert color.measured and color.level == "warning" and "0.00" in color.message


def test_mixed_typed_groups_keep_native_slots_but_have_no_unique_bib_slot():
    p = mp.plot({"x": [1, 2, 1, 2], "y": [1, 1, 2, 2], "g": [1, 1, "1", "1"]})
    p.line("x", "y", group="g", references={"1": mp.Reference(citation="missing")})
    p.palette(colors=["#555555"])
    report = p.lint(visual=True, bib=mp.ReferenceCatalog())
    marks = check(report, "background-contrast")
    assert [(i.group, i.legend_entry) for i in marks] == [("1", 0), ("1", 1)]
    assert "group 1 legend entry 0" in marks[0].message
    assert "group '1' legend entry 1" in marks[1].message
    (bib,) = check(report, "bib-missing")
    assert (bib.layer, bib.group, bib.legend_entry) == (0, "1", None)


@pytest.mark.parametrize("order", [[1, 2], [9, 2, 1]])
def test_ordered_numeric_group_references_use_displayed_level_not_data_spelling(order):
    p = mp.plot({"x": [1, 2, 1, 2], "y": [1, 1, 2, 2], "g": [1.0, 1.0, 2.0, 2.0]})
    p.line(
        "x",
        "y",
        group="g",
        hue_order=order,
        references={"1": mp.Reference(citation="missing")},
    )
    expected = [str(key) for key in order if key != 9]
    for visual in (False, True):
        report = p.lint(visual=visual, bib=mp.ReferenceCatalog())
        marks = check(report, "background-contrast")
        assert [m.group for m in marks] == expected
        (missing,) = check(report, "bib-missing")
        assert (missing.layer, missing.group) == (0, "1")
        assert missing.legend_entry == (expected.index("1") if visual else None)


@pytest.mark.parametrize("kind", ["line", "scatter"])
def test_marker_overlap_uses_visible_ink_and_displayed_identity(kind):
    p = mp.plot({"x": [0, 1, 0, 1], "y": [2, 3, 2, 4], "g": ["A", "A", "B", "B"]})
    getattr(p, kind)("x", "y", group="g", marker_size=6)
    before = p.to_json()
    assert not check(p.lint(), "marker-overlap")
    (issue,) = check(p.lint(visual=True), "marker-overlap")
    assert issue.measured and issue.level == "warning"
    assert (issue.panel, issue.layer, issue.group, issue.legend_entry) == (0, 0, "B", 1)
    assert "group 'A' legend entry 0" in issue.message
    assert before == p.to_json()
    p.xlim(0.5, 1.5)
    assert not check(p.lint(visual=True), "marker-overlap")


def test_overlays_crossings_and_invisible_marks_are_not_marker_collisions():
    p = mp.plot({"x": [0, 1], "y": [0, 1], "z": [1, 0]})
    p.line("x", "y", marker="o").scatter("x", "y", marker="s")
    p.line("x", "z", marker="o").scatter("x", "y", label="hidden", alpha=0)
    assert not check(p.lint(visual=True), "marker-overlap")


def test_marker_clearance_changes_with_size_not_measurements():
    data = {"x": [1, 2], "a": [5, 2], "b": [5.15, 8]}
    p = mp.plot(data).size(4, 3).ylim(0, 10)
    p.line("x", "a", marker="o", marker_size=7)
    p.scatter("x", "b", marker="s", marker_size=7)
    assert check(p.lint(visual=True), "marker-overlap")
    p.size(4, 10)
    assert not check(p.lint(visual=True), "marker-overlap")


@pytest.mark.parametrize("kind", ["bar", "barh"])
def test_native_bars_trace_actual_ink_and_recover_hidden_first_key(kind):
    p = mp.plot({"x": [1, 2, 1, 2], "y": [5, 8, 4, 6], "g": ["A", "A", "B", "B"]})
    getattr(p, kind)(
        "x",
        "y",
        group="g",
        geometry={"styles": [{}, {}, {"alpha": 0}, {}]},
        references={"B": mp.Reference(citation="missing")},
    )
    f = p.render()
    try:
        ax = f.axes[0]
        series = ax.containers[1]
        legend = ax.get_legend()
        assert isinstance(series, BarContainer) and legend is not None
        hidden, shown = series.patches
        key = legend.get_patches()[1]
        assert hidden.get_alpha() == 0 and not hidden.get_hatch()
        assert hidden.get_edgecolor() == (0, 0, 0, 0)
        assert key.get_edgecolor() == shown.get_edgecolor() == (0, 0, 0, 1)
        assert key.get_linewidth() == shown.get_linewidth() == 0.8
        assert key.get_facecolor() == shown.get_facecolor()
        assert key.get_hatch() == shown.get_hatch() == "//"
    finally:
        plt.close(f)
    report = p.lint(visual=True, bib=mp.ReferenceCatalog())
    (bib,) = check(report, "bib-missing")
    assert (bib.group, bib.legend_entry) == ("B", 1)
    assert all(i.measured for i in check(report, "background-contrast"))
    (cue,) = check(report, "noncolor-cues")
    assert cue.measured and cue.level == "ok"


def test_covered_bar_does_not_hide_other_visible_fills_or_create_false_credit():
    p = mp.plot({"x": [1, 2, 1, 2], "y": [1e-6, 8, 4, 6], "g": ["A", "A", "B", "B"]})
    p.bar("x", "y", group="g").palette(profile="mono-pattern")
    report = p.lint(visual=True)
    (cue,) = check(report, "noncolor-cues")
    (color,) = check(report, "color-separation")
    assert cue.measured and cue.level == "ok"
    assert color.measured and color.level == "warning"

    p.ylim(0, 1e8)
    report = p.lint(visual=True)
    assert "2 of 2 series" in unmeasured(report).message
    assert not check(report, "noncolor-cues")


@pytest.mark.parametrize("kind", ["errorbar", "band"])
def test_grouped_interval_citations_locate_the_displayed_key(kind):
    p = mp.plot({"x": [1, 2, 1, 2], "y": [5, 8, 4, 6], "lo": [4, 7, 3, 5]})
    opts = {
        "group": "x",
        "hue_order": [2, 1],
        "references": {"2": mp.Reference(citation="missing")},
    }
    if kind == "band":
        p.band("lo", "lo", "y", **opts)
    else:
        p.errorbar("lo", "y", yerr="x", **opts)
    report = p.lint(visual=True, bib=mp.ReferenceCatalog())
    (bib,) = check(report, "bib-missing")
    assert (bib.group, bib.legend_entry) == ("2", 0)


@pytest.mark.parametrize("direction", ["x", "y"])
@pytest.mark.parametrize(
    ("error", "capsize", "alpha", "warn"),
    [
        (0.01, 0, 1, True),
        (0.01, 1, 1, True),
        (0.01, 8, 1, False),
        (0.01, 0, 0.5, False),
        (1, 0, 1, False),
        (0, 0, 1, False),
        (None, 0, 1, False),
    ],
)
def test_interval_marker_checks_actual_caps_and_missing_values(
    direction, error, capsize, alpha, warn
):
    p = mp.plot({"x": [2, 5], "y": [2, 5], "err": [error, 1]}).size(4, 3)
    p.xlim(0, 10).ylim(0, 10)
    p.errorbar(
        "x",
        "y",
        marker="o",
        marker_size=8,
        label="Observed",
        capsize=capsize,
        alpha=alpha,
        **{direction + "err": "err"},
    )
    if error is None:
        # A missing magnitude is invalid, never a zero or an occluded tip.
        (issue,) = p.lint(visual=True)
        assert issue.code == "invalid-spec"
        assert direction + "err values must be finite" in issue.message
        return
    tips = check(p.lint(visual=True), "interval-marker")
    assert bool(tips) is warn
    if warn:
        (tip,) = tips
        assert (tip.layer, tip.legend_entry, tip.measured) == (0, 0, True)
        assert f"{direction} interval" in tip.message
