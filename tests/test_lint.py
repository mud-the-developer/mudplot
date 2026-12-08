"""Figure lint / publication preflight (P2-4): ``p.lint(journal=...)`` ->
a mix of ok/warning/error findings for a paper author to review, distinct
from ``validate()``'s all-or-nothing structural checks.
"""

import json
import subprocess
import sys

import mudplot as mp


def _levels(report) -> set[str]:
    return {i.level for i in report}


def _messages(report) -> list[str]:
    return [i.message for i in report]


def test_lint_needs_no_numpy_or_matplotlib_to_import():
    """mudplot._lint itself is part of the dependency-free core -- only running the
    palette check inside lint_figure() actually needs the colour engine.
    Runs in a fresh subprocess (like tests/test_no_deps.py) so the check
    isn't polluted by other tests in the same process already having
    imported numpy/matplotlib for unrelated reasons.
    """
    script = (
        "import sys\n"
        "import mudplot._lint\n"
        "assert 'numpy' not in sys.modules\n"
        "assert 'matplotlib' not in sys.modules\n"
        "print('OK')\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", script], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "OK"


def test_clean_small_figure_has_no_errors():
    p = mp.plot({"x": [1, 2, 3], "y": [1, 4, 9]}).line("x", "y")
    report = p.lint()
    assert report.ok
    assert "error" not in _levels(report)


def test_oversized_figure_fails_the_journal_width_check():
    p = mp.plot({"x": [1], "y": [1]}).line("x", "y").size(10, 5)
    report = p.lint(journal="ieee")
    assert not report.ok
    assert any("exceeds" in m for m in _messages(report))


def test_figure_within_a_single_column_passes():
    p = mp.plot({"x": [1], "y": [1]}).line("x", "y").tex_size("ieee", columns=1)
    report = p.lint(journal="ieee")
    assert report.ok
    assert any("single column" in m for m in _messages(report))


def test_figure_within_full_text_width_passes():
    p = mp.plot({"x": [1], "y": [1]}).line("x", "y").tex_size("ieee", columns=2)
    report = p.lint(journal="ieee")
    assert report.ok
    assert any("full text width" in m for m in _messages(report))


def test_unknown_journal_warns_instead_of_crashing():
    p = mp.plot({"x": [1], "y": [1]}).line("x", "y")
    report = p.lint(journal="not_a_real_journal")
    assert report.ok  # a warning, not an error
    assert any("no known TeX column geometry" in m for m in _messages(report))


def test_no_journal_skips_the_geometry_check_entirely():
    p = mp.plot({"x": [1], "y": [1]}).line("x", "y")
    report = p.lint()
    assert not any("column" in m or "text width" in m for m in _messages(report))


def test_tiny_font_is_flagged_as_a_warning_not_an_error():
    p = mp.plot({"x": [1], "y": [1]}).line("x", "y").font(size=3)
    report = p.lint()
    assert report.ok
    assert any(i.level == "warning" and "3pt" in i.message for i in report)


def test_custom_min_font_pt_threshold_is_respected():
    p = mp.plot({"x": [1, 2], "y": [1, 2]}).line("x", "y", color="#111111").font(size=6)
    assert not any(i.level == "warning" for i in p.lint(min_font_pt=5))
    assert any(i.level == "warning" for i in p.lint(min_font_pt=7))


def test_grouped_series_without_redundant_encoding_warns():
    p = (
        mp.plot({"x": [1, 2, 1, 2], "y": [1, 2, 3, 4], "g": ["a", "a", "b", "b"]})
        .line("x", "y", group="g")
        .encoding(redundant_encoding=False)
    )
    report = p.lint()
    assert any(i.code == "noncolor-cues" and i.level == "warning" for i in report)


def test_grouped_series_with_redundant_encoding_is_ok():
    p = mp.plot({"x": [1, 2, 1, 2], "y": [1, 2, 3, 4], "g": ["a", "a", "b", "b"]}).line(
        "x", "y", group="g"
    )
    report = p.lint()
    assert any(i.code == "noncolor-cues" and i.level == "ok" for i in report)


def test_ungrouped_single_series_skips_the_redundant_encoding_check():
    p = mp.plot({"x": [1, 2], "y": [1, 2]}).line("x", "y")
    report = p.lint()
    assert not any(i.code == "noncolor-cues" for i in report)


def test_group_larger_than_the_marker_style_cycle_warns():
    n = 10
    data = {
        "x": list(range(n)) * 2,
        "y": list(range(n)) * 2,
        "g": [f"g{i}" for i in range(n) for _ in range(2)],
    }
    p = mp.plot(data).line("x", "y", group="g")
    report = p.lint()
    (issue,) = (i for i in report if i.code == "noncolor-cues")
    assert issue.level == "warning" and issue.group == "g0"
    assert "group 'g8'" in issue.message


def test_legend_size_within_the_default_threshold_is_ok():
    p = mp.plot({"x": [1], "y": [1]}).line("x", "y", label="only one")
    report = p.lint()
    assert any(i.level == "ok" and "legend size" in i.message for i in report)


def test_legend_size_over_the_default_threshold_warns():
    n = 9
    data = {
        "x": list(range(n)) * 2,
        "y": list(range(n)) * 2,
        "g": [f"g{i}" for i in range(n) for _ in range(2)],
    }
    p = mp.plot(data).line("x", "y", group="g")
    report = p.lint()
    assert any("legend contains 9 entries" in m for m in _messages(report))


def test_custom_max_legend_entries_threshold_is_respected():
    p = mp.plot({"x": [1, 2], "y": [2, 1]}).line("x", "y", label="one", color="black")
    assert not any(i.level == "warning" for i in p.lint(max_legend_entries=8))
    # threshold of 0 makes even a single legend entry "too many"
    assert any(i.level == "warning" for i in p.lint(max_legend_entries=0))


def test_disabled_legend_is_not_counted_as_visible_clutter():
    p = mp.plot({"x": [1], "y": [1]}).line("x", "y", label="hidden").legend(False)
    assert not any(
        "legend" in message for message in _messages(p.lint(max_legend_entries=0))
    )


def test_disabled_panel_legend_does_not_hide_the_visible_panel_check():
    p = mp.plot({"x": [1], "y": [1]}).layout(1, 2)
    for label in ("hidden A", "hidden B", "hidden C"):
        p.line("x", "y", label=label, panel=0)
    p.legend(False, panel=0).line("x", "y", label="visible", panel=1)
    messages = _messages(p.lint(max_legend_entries=1))
    assert "legend size (1 entries) is reasonable" in messages
    assert not any("legend contains" in message for message in messages)


def test_no_labelled_layers_skips_the_legend_size_check():
    p = mp.plot({"x": [1], "y": [1]}).line("x", "y")
    report = p.lint()
    assert not any("legend" in m for m in _messages(report))


def test_malformed_citation_is_a_lint_error():
    p = mp.plot({"x": [1], "y": [1]}).line("x", "y", citation="a}bad")
    report = p.lint()
    assert not report.ok
    assert any(i.level == "error" for i in report)


def test_well_formed_reference_metadata_is_ok():
    p = mp.plot({"x": [1], "y": [1]}).line("x", "y", label="L", citation="fischler1981")
    report = p.lint()
    assert any(i.level == "ok" and "well-formed" in i.message for i in report)


def test_bib_lint_reports_every_site_and_unused_duplicate():
    p = (
        mp.plot({"x": [1, 2], "y": [3, 4], "g": ["a", "z"]})
        .layout(1, 2)
        .title_reference(citation="missing, Missing")
        .line("x", "y", citation="dup")
        .line(
            "x",
            "y",
            group="g",
            references={
                "z": mp.Reference(citation="dup, missing"),
                "a": mp.Reference(citation="Missing"),
            },
        )
        .title_reference(citation="dup", panel=1)
        .line("x", "y", citation="Missing", panel=1)
    )
    cat = mp.ReferenceCatalog.from_bib_text(
        "@misc{dup,} @misc{dup,} @misc{unused,} @misc{unused,} @misc{missing,}"
    )
    report = mp.lint_figure(p.spec, bib=cat)
    assert not report.ok
    errors = [i for i in report if i.level == "error"]
    assert [(i.code, i.panel, i.message.split(": ", 1)[0]) for i in errors] == [
        ("bib-missing", 0, "panel 0 title"),
        ("bib-duplicate", 0, "panel 0 layer 0"),
        ("bib-missing", 0, "panel 0 layer 1 reference['a']"),
        ("bib-duplicate", 0, "panel 0 layer 1 reference['z']"),
        ("bib-duplicate", 1, "panel 1 title"),
        ("bib-missing", 1, "panel 1 layer 0"),
        ("bib-duplicate", None, "bibliography"),
    ]
    keys = ["Missing", "dup", "Missing", "dup", "dup", "Missing", "unused"]
    assert all(repr(key) in i.message for i, key in zip(errors, keys, strict=True))
    assert [(i.layer, i.group) for i in errors] == [
        (None, None),
        (0, None),
        (1, "a"),
        (1, "z"),
        (None, None),
        (0, None),
        (None, None),
    ]
    assert all(i.measured is None and i.legend_entry is None for i in errors)


def test_bib_lint_skips_absent_citations_and_resolves_path(tmp_path):
    p = (
        mp.plot({"x": [1], "y": [2], "g": ["a"]})
        .line("x", "y", group="g", references={"a": mp.Reference(href="https://x.org")})
        .title_reference(href="https://x.org")
        .line("x", "y", citation="Book, Article")
    )
    before = p.to_json()
    path = tmp_path / "refs.bib"
    path.write_text(
        '@book{Book, title="Title", year=1931}\n@article{Article,}', encoding="utf-8"
    )
    assert p.lint(bib=path).ok
    assert p.to_json() == before
    assert not p.lint(bib=mp.ReferenceCatalog()).ok


def test_cli_bib_lint_is_opt_in_and_sets_exit_status(tmp_path):
    p = mp.plot({"x": [1], "y": [2]}).line("x", "y", citation="Book")
    spec = tmp_path / "figure.mplot.json"
    mp.save_spec(p.spec, spec)
    cmd = [sys.executable, "-m", "mudplot", "lint", str(spec)]
    default = subprocess.run(cmd, capture_output=True, text=True, check=True)
    assert "well-formed" in default.stdout
    bib = tmp_path / "refs.bib"
    bib.write_text("@misc{other,} @misc{other,}", encoding="utf-8")
    bad = subprocess.run(
        [*cmd, "--bib", str(bib), "--json"], capture_output=True, text=True
    )
    assert bad.returncode == 1
    result = json.loads(bad.stdout)
    assert not result["ok"]
    assert {i["code"] for i in result["issues"] if i["level"] == "error"} == {
        "bib-missing",
        "bib-duplicate",
    }
    bib.write_text("@book{Book, year=1931}", encoding="utf-8")
    good = subprocess.run(
        [*cmd, "--bib", str(bib), "--json"], capture_output=True, text=True, check=True
    )
    assert json.loads(good.stdout)["ok"]


def test_report_str_matches_symbol_per_level():
    p = mp.plot({"x": [1], "y": [1]}).line("x", "y").size(10, 5)
    text = str(p.lint(journal="ieee"))
    assert "\u2713" in text  # ok
    assert "\u2717" in text  # error


def test_report_is_iterable_and_sized():
    report = mp.plot({"x": [1], "y": [1]}).line("x", "y").lint()
    assert len(report) == len(list(report))
    assert len(report) > 0


def test_lint_figure_top_level_function_matches_the_fluent_method():
    p = mp.plot({"x": [1], "y": [1]}).line("x", "y")
    assert mp.lint_figure(p.spec).ok == p.lint().ok


def test_lint_auto_detects_journal_from_spec():
    p = (
        mp.plot({"x": [1, 2], "y": [3, 4]})
        .line("x", "y")
        .journal("ieee")
        .tex_size("ieee", columns=1)
    )
    # caller passes no journal= kwarg -> picks up spec.journal == "ieee"
    report = p.lint()
    assert report.ok
    assert any("ieee single column" in m for m in _messages(report))
    assert any("meets ieee recommendation" in m for m in _messages(report))


def test_lint_flags_low_dpi_for_journal():
    p = (
        mp.plot({"x": [1, 2], "y": [3, 4]})
        .line("x", "y")
        .journal("nature")
        .dispatch(mp.actions.SetDpi(150))
    )
    report = p.lint()
    assert any(
        i.level == "warning" and "below nature's recommended 300 DPI" in i.message
        for i in report
    )


def test_lint_accepts_journal_profile_instance_directly():
    prof = mp.get_journal_profile("acm")
    p = mp.plot({"x": [1], "y": [1]}).line("x", "y").tex_size("acm", columns=1)
    report = p.lint(journal=prof)
    assert report.ok
    assert any("acm single column" in m for m in _messages(report))
