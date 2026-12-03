"""Publication mark diagnostics must describe output, not palette intentions."""

import xml.etree.ElementTree as ET

import matplotlib as mpl
import matplotlib.pyplot as plt
import mudplot as mp
import pytest
from PIL import Image


def rows(n):
    return {
        "x": [1, 2] * n,
        "y": [y for y in range(1, n + 1) for _ in range(2)],
        "g": [f"g{i}" for i in range(n) for _ in range(2)],
    }


def check(report, code):
    return [i for i in report if i.code == code]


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
        (None, ["#DA5966", "#A08019", "#00966C", "#009396", "#0987E3", "#D45891"]),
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
    path = tmp_path / "lightstep.mplot.json"
    mp.save_spec(p.spec, path)
    reopened = mp.load_spec(path, strict_fields=True)
    assert reopened.theme.palette.colors == palette
    image_path = tmp_path / "lightstep.png"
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
    [None, "legacy", "lightstep", "mono-pattern", "mono-lightstep", "mono-tones"],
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
        for code in (
            "color-separation",
            "grayscale-separation",
            "noncolor-cues",
            "background-contrast",
        ):
            assert {i.group for i in check(r, code)} == {"g0", "g1"}
            assert all(
                i.measured is False and i.level == "warning" for i in check(r, code)
            )


def test_unmeasured_adaptive_scalar_plot_and_composited_opaque_paper():
    p = mp.plot(rows(2)).scatter("x", "y", c="y")
    r = p.lint(visual=True, layout_policy="smart")
    for code in (
        "color-separation",
        "grayscale-separation",
        "noncolor-cues",
        "background-contrast",
    ):
        (issue,) = check(r, code)
        assert issue.measured is False and issue.level == "warning"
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
        (contrast,) = check(p.lint(visual=visual), "background-contrast")
        assert not contrast.measured and contrast.level == "warning"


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


def test_short_dash_cannot_distinguish_short_segment():
    p = mp.plot({"x": [0, 0.00001], "y": [1, 1]}).line(
        "x", "y", line_style="--", color="#111111"
    )
    spec = p.spec
    spec.panels[0].x.limits = [0, 10]
    (issue,) = check(mp.lint_figure(spec, visual=True), "noncolor-cues")
    assert issue.measured is False and issue.level == "warning"


def test_long_dashed_curve_is_not_mistaken_for_its_short_sample_spacing():
    p = mp.plot({"x": list(range(1000)), "a": [1] * 1000, "b": [2] * 1000})
    p.line("x", "a", color="#444").line("x", "b", color="#444444", line_style="--")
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
