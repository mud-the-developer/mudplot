"""Verifies the named palette presets and greyscale-safe fills.

Locks in the actual measured claim ("safe up to max_verified_n"), not an
assumption, and checks that bar/box/violin fills stay distinguishable in
black & white print via hatch patterns, independent of palette size.
"""

import json

import matplotlib

matplotlib.use("Agg")

import mudplot as mp
import pytest
from mudplot.capabilities import PALETTE_PRESETS
from mudplot.color import convert as cv
from mudplot.color import palette as P


@pytest.mark.parametrize("name", sorted(PALETTE_PRESETS))
def test_preset_is_measured_safe_up_to_its_claimed_n(name):
    max_n = PALETTE_PRESETS[name]["max_verified_n"]
    for n in range(2, max_n + 1):
        pal = P.preset_qualitative(name, n)
        report = pal.report()
        assert report["cvd_safe"], f"{name} n={n} not CVD-safe: {report}"
        assert report["grayscale_safe"], f"{name} n={n} not greyscale-safe: {report}"


def test_unknown_preset_name_raises():
    with pytest.raises(ValueError, match="unknown palette preset"):
        P.preset_qualitative("does-not-exist", 3)


def test_color_palette_top_level_helper_supports_preset():
    pal = mp.color_palette(6, "qualitative", preset="paper")
    assert pal.hex == P.preset_qualitative("paper", 6).hex
    with pytest.raises(ValueError, match="only supported for kind='qualitative'"):
        mp.color_palette(5, "sequential", preset="paper")


def test_preset_overrides_individual_palette_fields():
    p = mp.plot({"x": [1], "y": [2], "g": ["a"]}).line("x", "y", group="g")
    p = p.palette(preset="vivid", hue_start=999, lightness=1)  # ignored: not
    # a preset_qualitative() kwarg -- SetPalette params must be valid
    # PaletteSpec fields regardless, so this exercises the same path a real
    # `.palette(preset="vivid")` call would.
    assert p.spec.theme.palette.preset == "vivid"
    fig = p.render()
    assert mp.validate(p.spec) == []
    assert fig.axes[0].lines


def test_unknown_preset_caught_by_validate_before_render():
    p = mp.plot({"x": [1], "y": [2]}).line("x", "y").palette(preset="nope")
    issues = mp.validate(p.spec)
    assert any("unknown palette preset" in i for i in issues)
    with pytest.raises(ValueError, match="invalid FigureSpec"):
        p.render()


@pytest.mark.parametrize(
    "fields",
    [
        {},
        {"theme": {}},
        {"theme": {"palette": {}}},
        {"theme": {"palette": {"colors": None}}},
    ],
)
def test_sparse_01_files_keep_generated_colours(fields):
    raw = {"version": "0.1", **fields}
    original = json.dumps(raw)
    for strict in (False, True):
        reopened = mp.FigureSpec.from_dict(raw, strict_fields=strict)
        assert reopened.theme.palette.colors is None
        assert mp.from_json(mp.to_json(reopened)) == reopened
    assert json.dumps(raw) == original


@pytest.mark.parametrize(
    "profile",
    [
        "contrast",
        "equal-lightness-blue",
        "equal-lightness",
        "lightstep",
        "mono-pattern",
        "mono-lightstep",
        "mono-tones",
    ],
)
@pytest.mark.parametrize(
    ("kind", "controls"),
    [
        (None, {"hue_start": 35}),
        (None, {"preset": "vivid"}),
        ("sequential", {}),
        ("diverging", {}),
        (None, {"colors": None}),
    ],
)
def test_explicit_generator_controls_work_after_reopening_a_profile(
    profile, kind, controls
):
    fresh = mp.plot({"x": [0, 1], "y": [1, 2]}).line("x", "y")
    fresh.palette(profile=profile)
    reopened = mp.Plot.from_json(fresh.to_json())
    legacy_raw = fresh.spec.to_dict()
    del legacy_raw["theme"]["palette"]["colors"]
    legacy = mp.Plot.from_json(json.dumps(legacy_raw))
    reopened.palette(kind, **controls)
    legacy.palette(kind, **controls)
    assert mp.validate(reopened.spec) == []
    assert reopened.spec == legacy.spec


def test_equal_lightness_and_lightstep_greys_match_quantized_source_inks():
    import numpy as np

    p = mp.plot({}).palette(profile="equal-lightness")
    inks = p.spec.theme.palette.colors
    designed = mp.color_palette(6, lightness=55, lightness_jitter=0)
    assert inks == designed.hex
    rgb = np.array([cv.hex_to_srgb(c) for c in inks])
    assert np.ptp(cv.srgb_to_lab(rgb)[:, 0]) < 0.3
    assert designed.report()["min_delta_e_cvd"] >= 8
    for source, target in (
        ("equal-lightness-blue", "mono-pattern"),
        ("equal-lightness", "mono-pattern"),
        ("lightstep", "mono-lightstep"),
    ):
        src = p.palette(profile=source).spec.theme.palette.colors
        neutral = p.palette(profile=target).spec.theme.palette.colors
        rgb = np.array([cv.hex_to_srgb(c) for c in src])
        y = cv.srgb_to_linear(rgb) @ [0.2126, 0.7152, 0.0722]
        gray = list(cv.srgb_to_hex(cv.linear_to_srgb(np.repeat(y[:, None], 3, axis=1))))
        assert gray == [neutral[i % len(neutral)] for i in range(6)]


def test_palette_choice_is_atomic_and_preserves_authored_styles():
    p = mp.plot({"x": [1], "y": [2]}).theme("publication")
    p.line("x", "y", color="#146A95", marker="D").encoding(hatches=["", "++"])
    original = p.to_json()
    for kwargs in (
        {"profile": "unknown"},
        {"profile": "lightstep", "preset": "soft"},
        {"profile": "mono-pattern", "kind": "sequential"},
    ):
        with pytest.raises(ValueError):
            p.palette(**kwargs)
        assert p.to_json() == original
    p.palette(profile="mono-lightstep").palette(profile="mono-pattern")
    assert p.spec.theme.palette.preset is None and p.spec.theme.redundant_encoding
    assert p.spec.theme.hatches == ["", "++"]
    assert p.spec.theme.font == mp.from_json(original).theme.font
    assert p.spec.panels == mp.from_json(original).panels
    assert mp.apply(p.action_log) == p.spec
    assert mp.from_json(p.to_json(), strict_fields=True) == p.spec


def test_legacy_profile_resets_generator_but_clearing_swatches_keeps_tuning():
    p = mp.plot({}).palette(lightness=40, chroma=35, hue_start=90, cvd_safe=False)
    tuned = p.spec.theme.palette
    p.palette(profile="lightstep").palette(colors=None)
    assert p.spec.theme.palette == tuned
    p.palette(profile="legacy")
    assert p.spec.theme.palette == mp.FigureSpec.from_dict({}).theme.palette
    assert p.spec.theme.palette != tuned


def test_capabilities_and_docs_expose_presets_consistently():
    caps = mp.capabilities()
    assert set(caps["palette_presets"]) == set(PALETTE_PRESETS)
    default = caps["custom_categorical_palette"]["new_figure_default"]
    assert default["colors"] == mp.FigureSpec().theme.palette.colors
    assert default["name"] in mp.reference_markdown()
    for name, meta in PALETTE_PRESETS.items():
        assert caps["palette_presets"][name] == meta
    assert "paper" in mp.reference_markdown()


def test_grouped_bar_hatches_differ_per_series_regardless_of_palette_size():
    data = {
        "cat": ["A", "B"] * 3,
        "value": [1, 2, 3, 4, 5, 6],
        "g": ["x"] * 2 + ["y"] * 2 + ["z"] * 2,
    }
    p = mp.plot(data).bar("cat", "value", group="g")
    fig = p.render()
    hatches = {patch.get_hatch() for patch in fig.axes[0].patches}
    assert len(hatches) == 3


def test_grouped_box_and_violin_hatches_differ_per_series():
    data = {"value": [1, 2, 3, 4, 5, 6], "g": ["a", "a", "b", "b", "c", "c"]}
    box = mp.plot(data).box("value", group="g").render()
    box_hatches = {patch.get_hatch() for patch in box.axes[0].patches}
    assert len(box_hatches) == 3

    violin = mp.plot(data).violin("value", group="g").render()
    # violinplot() draws several collections (bodies + median/min/max bars);
    # only the body polygons carry the fill hatch.
    bodies = [c for c in violin.axes[0].collections if c.get_facecolor().size]
    body_hatches = {body.get_hatch() for body in bodies}
    assert len(body_hatches) == 3


def test_ungrouped_bar_box_violin_get_no_hatch():
    data = {"cat": ["A", "B"], "value": [1, 2]}
    bar = mp.plot(data).bar("cat", "value").render()
    assert all(p.get_hatch() is None for p in bar.axes[0].patches)

    dist = {"value": [1, 2, 3]}
    box = mp.plot(dist).box("value").render()
    assert all(p.get_hatch() is None for p in box.axes[0].patches)


def test_encoding_disabled_removes_hatches_too():
    data = {"cat": ["A", "B"] * 2, "value": [1, 2, 3, 4], "g": ["x", "x", "y", "y"]}
    p = mp.plot(data).bar("cat", "value", group="g").encoding(redundant_encoding=False)
    fig = p.render()
    assert all(patch.get_hatch() is None for patch in fig.axes[0].patches)


def test_empty_hatches_or_encoding_fields_caught_by_validate():
    p = mp.plot({"x": [1], "y": [2]}).line("x", "y")
    p.dispatch(mp.actions.SetEncoding(params={"hatches": []}))
    assert any("hatches" in i for i in mp.validate(p.spec))
