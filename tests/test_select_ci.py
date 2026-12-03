"""Exercise CI selection at real Git endpoints; never modify the project index."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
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
        "review_numeric_geometry raw_group_order histogram_statistics weighted_counts"
    )
    assert required <= set(plan["tests"])
    assert "tests/test_unrelated.py" not in plan["tests"]
    assert plan["tex"] and not plan["rust"] and not plan["browser"]
    assert plan["lint"] == sorted(
        ["mudplot/bib.py", "mudplot/color/cvd.py", "mudplot/_native_bars.py"]
    )


@pytest.mark.parametrize(
    ("module", "own", "callers"),
    [
        ("_swarm", "swarm", "categorical_scales"),
        ("_quality", "lint", "panel_layout"),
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
        assert set(plan.pop("lint")) == expected | {"mudplot/color/preview.py"}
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
    for p in domain("schema_export review_performance_guidance"):
        put(p)
    head = snapshot()
    put("docs/notes.md")
    ordinary = snapshot()
    assert not any(select(head, ordinary).values())
    put("docs/REFERENCE.md")
    put("docs/PERFORMANCE.ko.md")
    plan = select(ordinary, snapshot())
    assert plan["schema"] and not plan["rust"]
    assert set(plan["tests"]) == domain("schema_export review_performance_guidance")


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
