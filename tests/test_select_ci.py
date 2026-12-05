"""Exercise CI selection at real Git endpoints; never modify the project index."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from scripts.run_affected import flags
from scripts.select_ci import select

ROOT = Path(__file__).resolve().parents[1]


def git(*args):
    return subprocess.check_output(
        [
            "git",
            "-c",
            "user.email=test@example.com",
            "-c",
            "user.name=Selector Test",
            "-c",
            f"core.hooksPath={os.devnull}",
            *args,
        ],
        text=True,
    ).strip()


def snapshot():
    git("add", "-A", "--", ".")
    git("commit", "--quiet", "--no-gpg-sign", "-m", "test tree")
    return git("rev-parse", "HEAD")


def put(path, text=""):
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def copy_source(path):
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / path, target)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    git("init", "--quiet")
    put("tests/test_unrelated.py", "def test_other(): pass\n")
    return snapshot()


def domain(stems):
    return {f"tests/test_{s}.py" for s in stems.split()}


def test_union_preserves_indirect_runtime_consumers_without_public_export_fanout(repo):
    # Real test inventory: no invented units derived from source filenames.
    for test in (ROOT / "tests").glob("test_*.py"):
        shutil.copy(test, Path("tests") / test.name)
    start = snapshot()
    for path in ("mudplot/bib.py", "mudplot/color/cvd.py", "mudplot/_native_bars.py"):
        put(path)
    plan = select(start, snapshot())
    required = domain(
        "bib references lint agent review_offline_execution palette palette_design "
        "distance_cvd review_color_references review_palette_reports "
        "review_redundant_encoding visual_quality native_bar_pie review_group_identity "
        "review_numeric_geometry raw_group_order histogram_statistics weighted_counts "
        "preflight_sources preflight_editor_browser rust_editor_preflight"
    )
    assert required <= set(plan["tests"])
    assert "tests/test_unrelated.py" not in plan["tests"]
    # Bibliography repair runs in both real editors, but not the full Rust job.
    assert plan["tex"] and plan["browser"] and not plan["rust"]
    assert plan["lint"] == sorted(
        ["mudplot/bib.py", "mudplot/color/cvd.py", "mudplot/_native_bars.py"]
    )


@pytest.mark.parametrize(
    ("module", "own", "callers"),
    [
        ("_swarm", "swarm", "categorical_scales"),
        ("_quality", "lint", "panel_layout"),
        ("_cli_view", "cli_workflow", "terminal_view"),
        ("_terminal_ink", "terminal_scatter", "terminal_view terminal_browse"),
        ("_terminal_cells", "terminal_view", "terminal_scatter terminal_browse"),
        ("capabilities", "schema_export", "dashboard dashboard_editor palette_presets"),
    ],
)
def test_mapped_module_keeps_real_importers(repo, module, own, callers):
    for path in domain(f"{own} {callers}"):
        shutil.copy(ROOT / path, path)
    put("tests/plugin.py", f"from mudplot import {module} as mod\n")
    put("tests/test_via_plugin.py", 'pytest_plugins = ["plugin"]\n')
    start = snapshot()
    put(f"mudplot/{module}.py")
    plan = select(start, snapshot())
    assert set(plan["tests"]) == domain(f"{own} {callers} via_plugin")


_ENTRY = "mudplot/__main__.py"
_VIEW = "mudplot/_cli_view.py"
_RESULT = "mudplot/_cli_result.py"
_BASE_PARSER = """\
import argparse
def build_parser():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(required=True)
    sub.add_parser("render")
    return p
def main():
    return build_parser().parse_args()
"""
_REGISTER = """\
    from . import _cli_view
    _cli_view.configure(sub.add_parser("view", help=_cli_view.HELP))
"""
_CONTRACT = "def cli_capabilities(): return {}\ndef exit_code(): return 0\n"


def _with_view(source):
    return source.replace("    return p\n", _REGISTER + "    return p\n")


@pytest.mark.parametrize("discovery", [False, True])
def test_standalone_view_keeps_cli_consumers_but_not_library_users(repo, discovery):
    put(_ENTRY, _BASE_PARSER)
    put(_RESULT, _CONTRACT)
    for path in domain("terminal_view cli_workflow rust_editor_preflight bib"):
        put(path)
    put("mudplot/__init__.py", '"""mudplot guide: python -m mudplot --help."""\n')
    put("dashboard/editor.py", 'BANNER = "mudplot editor running"\nPACKAGE = "mudplot"')
    put("tests/test_banner.py", "from dashboard.editor import BANNER\n")
    put("tests/test_library.py", "import mudplot as mp\n")
    put("tests/test_direct.py", "from mudplot.__main__ import main\n")
    put("tests/test_embedded.py", "probe = 'from mudplot.__main__ import main'\n")
    put("tests/launcher.py", "argv = ('python', '-m', 'mudplot', 'render')\n")
    put("tests/plugin.py", "from launcher import argv\n")
    put("tests/test_plugin_user.py", 'pytest_plugins = ["plugin"]\n')
    put("scripts/probe.py", "argv = ['mudplot', '--help']\n")
    put("tests/test_script_user.py", "from scripts.probe import argv\n")
    put(
        "tests/test_shell.py",
        'import subprocess\nsubprocess.run("mudplot --help", shell=True)\n',
    )
    base = snapshot()
    put(_ENTRY, _with_view(_BASE_PARSER))
    copy_source(_VIEW)
    if discovery:
        put(_RESULT, _CONTRACT.replace("return {}", 'return {"view_modes": []}'))
    head = snapshot()
    put(_ENTRY, "raise RuntimeError('not the committed parser')\n")
    plan = select(base, head)
    expected = domain(
        "terminal_view cli_workflow rust_editor_preflight direct embedded "
        "plugin_user script_user shell"
    )
    assert set(plan["tests"]) == expected
    assert plan["rust"] and plan["package"] and plan["schema"] and plan["browser"]
    assert not plan["floor"] and not plan["audit"]
    # A second, independently mapped change keeps every one of its existing checks.
    put(_ENTRY, _with_view(_BASE_PARSER))
    put("mudplot/bib.py")
    assert set(select(base, snapshot())["tests"]) == expected | domain("bib")


@pytest.mark.parametrize(
    "case",
    [
        "common-parser",
        "dispatch",
        "shared-result",
        "command-alias",
        "extra-option",
        "relocated",
        "delete-entry",
        "entry-not-at-base",
        "existing-view-module",
        "missing-view-module",
        "missing-view-test",
        "unknown-runtime",
    ],
)
def test_unproven_or_mixed_view_registration_keeps_all_tests(repo, case):
    old = _BASE_PARSER
    if case == "command-alias":
        old = old.replace('"render")', '"render", aliases=["view"])')
    if case == "relocated":
        render = '    sub.add_parser("render")'
        old = old.replace(render, _REGISTER + render)
    if case != "entry-not-at-base":
        put(_ENTRY, old)
    if case == "existing-view-module":
        copy_source(_VIEW)
    if case != "missing-view-test":
        put("tests/test_terminal_view.py")
    put("tests/test_cli_workflow.py")
    put(_RESULT, _CONTRACT)
    base = snapshot()
    new = _with_view(old if case != "relocated" else _BASE_PARSER)
    if case == "common-parser":
        new = new.replace("required=True", "required=False")
    if case == "dispatch":
        new = new.replace("parse_args()", "parse_known_args()")
    if case == "extra-option":
        new = new.replace("help=_cli_view.HELP", 'help="preview", aliases=["show"]')
    if case == "shared-result":
        put(_RESULT, _CONTRACT.replace("return 0", "return 1"))
    if case == "unknown-runtime":
        put("mudplot/unknown_backend.py")
    if case == "delete-entry":
        Path(_ENTRY).unlink()
    else:
        put(_ENTRY, new)
    if case != "missing-view-module":
        copy_source(_VIEW)
    plan = select(base, snapshot())
    assert set(plan["tests"]) == {p.as_posix() for p in Path("tests").glob("test_*.py")}
    assert plan["rust"] and plan["schema"] and plan["package"]


@pytest.mark.skipif(os.name == "nt", reason="Git executable bit on POSIX")
def test_view_registration_with_an_entrypoint_mode_change_is_not_scoped(repo):
    put(_ENTRY, _BASE_PARSER)
    put("tests/test_terminal_view.py")
    base = snapshot()
    put(_ENTRY, _with_view(_BASE_PARSER))
    Path(_ENTRY).chmod(0o755)
    copy_source(_VIEW)
    assert set(select(base, snapshot())["tests"]) == domain("unrelated terminal_view")


def test_capability_metadata_and_shared_command_results_are_distinct(repo):
    put(_RESULT, _CONTRACT)
    put("tests/test_cli_workflow.py")
    put("tests/test_terminal_view.py")
    put("tests/helper.py", "from mudplot._cli_result import cli_capabilities\n")
    put("tests/test_contract.py", "from helper import cli_capabilities\n")
    base = snapshot()
    metadata = _CONTRACT.replace("return {}", 'return {"modes": ["text"]}')
    put(_RESULT, metadata)
    head = snapshot()
    scoped = domain("terminal_view cli_workflow contract")
    assert set(select(base, head)["tests"]) == scoped
    put(_RESULT, metadata.replace("return 0", "return 1"))
    assert set(select(head, snapshot())["tests"]) == scoped | domain("unrelated")


def test_removed_test_helper_selects_transitive_importers_and_pytest_plugins(repo):
    old = "tests/test_helpers.py"
    new = "tests/test_renamed_helpers.py"
    put(old, "def data(): return 3\n")
    put("tests/support.py", "from test_helpers import data\n")
    put("tests/test_plugin.py", "from support import data\n")
    put("tests/test_using_browser.py", 'pytest_plugins = ["test_plugin"]\n')
    start = snapshot()
    Path(old).rename(new)
    end = snapshot()
    # A dirty checkout must not erase the committed plugin edge.
    put("tests/test_using_browser.py", "")
    plan = select(start, end)
    assert set(plan["tests"]) == {
        new,
        "tests/test_plugin.py",
        "tests/test_using_browser.py",
    }
    assert plan["lint"] == [new]
    assert plan["browser"] and not plan["rust"]


def test_missing_and_zero_base_run_one_complete_plan_without_untracked_files(repo):
    put("tests/test_editor_browser.py")
    put("tests/test_references.py")
    put("mudplot/color/preview.py")
    head = snapshot()
    put("tests/test_not_committed.py")
    expected = domain("unrelated editor_browser references")
    for base in ("0" * 40, "a" * 40):
        plan = select(base, head)
        assert set(plan.pop("tests")) == expected
        assert plan.pop("nodes") == []
        assert set(plan.pop("lint")) == expected | {"mudplot/color/preview.py"}
        assert plan.pop("floor") is True and plan.pop("editor") is True
        assert plan == dict.fromkeys(
            ("rust", "browser", "tex", "schema", "package", "audit", "workflow"), True
        )


def test_unknown_runtime_and_conftest_broaden_even_when_mixed_with_mapped_edit(repo):
    put("tests/test_bib.py")
    start = snapshot()
    put("mudplot/bib.py")
    put("mudplot/future_backend.py")
    end = snapshot()
    plan = select(start, end)
    assert set(plan["tests"]) == domain("bib unrelated") and not plan["rust"]
    put("tests/conftest.py")
    plan = select(end, snapshot())
    assert set(plan["tests"]) == domain("bib unrelated") and plan["rust"]


def test_policy_and_rust_composite_do_not_request_qualification(repo):
    for p in domain("ci_reuse select_ci affected_execution supply_chain_policy"):
        put(p)
    start = snapshot()
    for p in (
        ".github/workflows/qualify.yml",
        ".github/workflows/ci.yml",
        "scripts/run_affected.py",
        "scripts/ci_reuse.py",
        "scripts/select_ci.py",
    ):
        put(p)
    end = snapshot()
    plan = select(start, end)
    assert set(plan.pop("tests")) == domain(
        "ci_reuse select_ci affected_execution supply_chain_policy"
    )
    assert plan.pop("workflow") and plan.pop("lint")
    assert not any(plan.values())
    put(".github/actions/rust-checks/action.yml")
    composite = select(end, snapshot())
    assert composite["workflow"] and composite["rust"]
    assert "tests/test_unrelated.py" not in composite["tests"]


def test_deleted_cross_language_fixture_and_smoke_example_have_live_consumers(repo):
    for p in domain(
        "review_json_boundary_paths dashboard_editor rust_specialized_controls"
    ):
        put(p)
    put(
        "tests/test_editor_browser.py",
        "from examples.clustered_profiles import build_plot\n",
    )
    fixture = Path("tests/fixtures/review_json_boundaries.json")
    example = Path("examples/clustered_profiles.py")
    put(fixture, "{}")
    put(example, "def build_plot(): pass\n")
    start = snapshot()
    fixture.unlink()
    example.unlink()
    end = snapshot()
    plan = select(start, end)
    assert set(plan["tests"]) == domain(
        "review_json_boundary_paths dashboard_editor editor_browser"
    )
    assert plan["rust"] and plan["package"] and plan["browser"] and not plan["lint"]
    put("mudplot-editor/src/model.rs")
    rust = select(end, snapshot())
    assert "tests/test_rust_specialized_controls.py" in rust["tests"]
    assert "tests/test_unrelated.py" not in rust["tests"]


def test_deleted_packaged_test_or_prose_and_python_script_lock(repo):
    for p in domain("rug property_based supply_chain_policy"):
        put(p)
    put(
        "scripts/check_wheel.py",
        'SDIST_FILES = ("tests/test_rug.py", "docs/GUIDE.md")\n',
    )
    put("scripts/audit_dependencies.py.lock")
    put("docs/GUIDE.md")
    start = snapshot()
    Path("tests/test_rug.py").unlink()
    Path("scripts/audit_dependencies.py.lock").unlink()
    plan = select(start, snapshot())
    assert plan["package"] and plan["audit"] and not plan["rust"]
    assert set(plan["tests"]) == domain("property_based supply_chain_policy")
    start = git("rev-parse", "HEAD")
    Path("docs/GUIDE.md").unlink()
    plan = select(start, snapshot())
    assert plan["package"] and not plan["tests"]


def test_deleting_a_generated_sdist_member_selects_package_but_not_python(repo):
    copy_source("scripts/check_wheel.py")
    asset = "docs/images/regression_residual.svg"
    put(asset)
    base = snapshot()
    put(asset, "<svg/>")
    head = snapshot()
    assert not any(select(base, head).values())
    Path(asset).unlink()
    plan = select(head, snapshot())
    assert plan.pop("package") and not any(plan.values())


def test_shared_js_bytes_affect_both_editors_without_running_all_python(repo):
    for p in domain("dashboard editor_browser review_editor_assets"):
        put(p)
    start = snapshot()
    put("dashboard/static/editor.js", "const revision = 2;")
    plan = select(start, snapshot())
    assert plan["rust"] and plan["package"] and plan["browser"]
    assert set(plan["tests"]) == domain("dashboard editor_browser review_editor_assets")
    assert not plan["audit"] and not plan["tex"] and not plan["schema"]


def test_prose_is_free_but_generated_reference_and_executable_docs_are_not(repo):
    for p in domain("schema_export review_generated_drift review_performance_guidance"):
        copy_source(p)
    head = snapshot()
    put("docs/notes.md")
    put("docs/images/unrelated.svg")
    put("docs/images/nested/unrelated.pdf")
    ordinary = snapshot()
    assert not any(select(head, ordinary).values())
    put("docs/REFERENCE.md")
    put("docs/PERFORMANCE.ko.md")
    plan = select(ordinary, snapshot())
    assert plan["schema"] and not plan["rust"]
    assert plan["tests"] == sorted(domain("review_performance_guidance"))
    assert set(plan["nodes"]) == {
        "tests/test_schema_export.py::test_reference_docs_file_is_in_sync",
        "tests/test_review_generated_drift.py::"
        "test_checker_rejects_drift_then_accepts_restored_copy",
    }


@pytest.mark.parametrize(
    ("path", "modules", "cases"),
    # Module/function pairs are real collected cases, not selector fixtures.
    [
        (
            "docs/VISUAL_QUALITY.md",
            "dashboard editor_browser",
            "test_reading_review_and_criteria_have_no_missing_local_link_targets "
            "test_built_reading_gallery_and_downloaded_spec_open_in_editor",
        ),
        (
            "docs/VISUAL_QUALITY.ko.md",
            "dashboard",
            "test_reading_review_and_criteria_have_no_missing_local_link_targets",
        ),
        (
            "docs/VISUAL_REVIEW.html",
            "dashboard editor_browser editor_browser",
            "test_reading_review_and_criteria_have_no_missing_local_link_targets "
            "test_built_reading_gallery_and_downloaded_spec_open_in_editor "
            "test_visual_review_uses_real_desktop_and_mobile_layouts",
        ),
        (
            "docs/images/visual_quality.json",
            "editor_browser",
            "test_visual_review_uses_real_desktop_and_mobile_layouts",
        ),
        (
            "docs/images/visual_response_mobile.png",
            "editor_browser",
            "test_visual_review_uses_real_desktop_and_mobile_layouts",
        ),
        (
            "docs/images/visual_after.png",
            "dashboard dashboard",
            "test_reading_review_and_criteria_have_no_missing_local_link_targets "
            "test_reading_gallery_has_live_editable_layouts_and_keeps_user_notes",
        ),
        (
            "docs/images/heatmap_controls.mplot.json",
            "schema_export matrix_options_v2",
            "test_demo_specs_are_current "
            "test_legacy_01_document_reopens_with_native_text_and_raw_data",
        ),
        (
            "docs/images/sub/--odd::test_user.mplot.json",
            "schema_export",
            "test_demo_specs_are_current",
        ),
        (
            "docs/images/clustered_profiles.pdf",
            "schema_export",
            "test_demo_pdfs_omit_volatile_timestamps",
        ),
        (
            "README.ko.md",
            "release_preflight review_doc_contracts review_redundant_encoding",
            "test_release_versions_currently_agree "
            "test_readme_builder_example_runs_and_closes_owned_figure "
            "test_public_docs_describe_finite_patterns_and_measured_report_conditions",
        ),
        ("CHANGELOG.md", "release_preflight", "test_release_versions_currently_agree"),
    ],
)
def test_publication_inputs_select_existing_cases(repo, path, modules, cases):
    for test in domain(modules):
        copy_source(test)
    base = snapshot()
    put(path)
    plan = select(base, snapshot())
    assert plan["nodes"] == sorted(
        f"tests/test_{module}.py::{case}"
        for module, case in zip(modules.split(), cases.split(), strict=True)
    )
    assert not plan["tests"] and not plan["editor"] and not plan["floor"]
    assert plan["browser"] == ("editor_browser" in modules)


@pytest.mark.parametrize("change", ["add", "edit", "delete"])
def test_terminal_scatter_selects_only_reopen_and_schema_cases(repo, change):
    asset = "docs/images/terminal-scatter.mplot.json"
    for test in domain("preflight_editor_browser rust_editor_preflight schema_export"):
        copy_source(test)
    if change != "add":
        put(asset)
    base = snapshot()
    if change == "delete":
        Path(asset).unlink()
    else:
        put(asset, "{}")
    plan = select(base, snapshot())
    case = "test_reopen_released_terminal_figure_preserves_observations_and_axes"
    assert plan["nodes"] == [
        f"tests/test_preflight_editor_browser.py::{case}",
        f"tests/test_rust_editor_preflight.py::{case}",
        "tests/test_schema_export.py::test_demo_specs_are_current",
    ]
    assert not any(
        plan[key] for key in ("tests", "lint", "editor", "floor", "rust", "tex")
    )
    assert plan["package"] == (change == "delete")
    checks = flags(plan)
    assert checks["browser"] and checks["bridge"] and not checks["rust_controls"]


def test_full_file_subsumes_nodes_and_a_moved_case_falls_back_to_suite(repo):
    browser = "tests/test_editor_browser.py"
    copy_source(browser)
    base = snapshot()
    put("docs/images/visual_quality.json")
    with Path(browser).open("a") as fp:
        fp.write("\n# A change to the test module.\n")
    head = snapshot()
    plan = select(base, head)
    assert plan["tests"] == [browser] and plan["nodes"] == [] and plan["browser"]

    # The stale owner still exists in HEAD. Its working copy must not be used.
    Path(browser).rename("tests/test_moved.py")
    put(browser, "def test_other_case(): pass\n")
    base = snapshot()
    put("docs/images/visual_endpoint.png")
    head = snapshot()
    copy_source(browser)
    plan = select(base, head)
    assert set(plan["tests"]) == domain("editor_browser moved unrelated")
    assert not plan["nodes"] and plan["browser"]


def test_example_reaches_dashboard_tests_through_runtime_and_docs_generator(repo):
    for src in (
        "dashboard/samples.py",
        "dashboard/site.py",
        "dashboard/editor_server.py",
        "examples/regression_modes.py",
        "scripts/editor_smoke_test.py",
        "scripts/render_docs_demo.py",
        "scripts/rust_editor_smoke_test.py",
        *domain("dashboard editor_browser visual_quality schema_export"),
    ):
        copy_source(src)
    # Only the server, not this test, imports the samples module.
    put("tests/test_server.py", "from dashboard.editor_server import make_server\n")
    base = snapshot()
    copy_source("examples/publication_showcase.py")
    plan = select(base, snapshot())
    assert set(plan["tests"]) == domain(
        "dashboard editor_browser visual_quality server schema_export"
    )
    assert plan["schema"] and plan["rust"] and plan["browser"] and plan["editor"]
    assert not plan["floor"]


@pytest.mark.parametrize(
    ("path", "floor", "editor"),
    [
        ("pyproject.toml", True, True),
        ("uv.lock", True, True),
        ("scripts/check_minimum_versions.py", True, False),
        ("scripts/check_minimum_versions.py.lock", True, False),
        ("scripts/audit_dependencies.py.lock", False, False),
        ("scripts/editor_smoke_test.py", False, True),
        ("dashboard/static/htmx.min.js", False, True),
        ("dashboard/editor_server.py", False, True),
        ("dashboard/site.py", False, False),
    ],
)
def test_floor_and_editor_commands_follow_their_inputs(repo, path, floor, editor):
    put(path)
    plan = select(repo, snapshot())
    assert (plan["floor"], plan["editor"]) == (floor, editor)


def test_neither_revspecs_nor_different_checked_out_heads_are_accepted(repo):
    put("docs/notes.md")
    end = snapshot()
    for base, head in [("HEAD~", end), (repo, end[:8]), (end, repo), (repo, "0" * 40)]:
        with pytest.raises(ValueError):
            select(base, head)
    with pytest.raises(ValueError, match="not a commit"):
        select(git("rev-parse", "HEAD^{tree}"), end)


@pytest.mark.skipif(os.name == "nt", reason="POSIX filenames and symlinks")
def test_cli_emits_single_json_line_and_filenames_remain_data(repo):
    weird = "tests/test_한 ' $(touch injected)\n--help.py"
    put(weird)
    head = snapshot()
    cli = [sys.executable, "-m", "scripts.select_ci", "--base", repo, "--head", head]
    out = subprocess.check_output(cli, env={**os.environ, "PYTHONPATH": str(ROOT)})
    assert len(out.splitlines()) == 1
    plan = json.loads(out)
    assert plan["tests"] == plan["lint"] == [weird]
    assert not Path("injected").exists()
    Path("tests/test_link.py").symlink_to("/dev/null")
    with pytest.raises(ValueError, match="non-regular"):
        select(head, snapshot())


@pytest.mark.skipif(os.name == "nt", reason="colons in filenames")
def test_pytest_node_id_ambiguity_is_rejected_not_reinterpreted(repo):
    put("tests/test_real.py::other.py")
    with pytest.raises(ValueError, match="node IDs"):
        select(repo, snapshot())
