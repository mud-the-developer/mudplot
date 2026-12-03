"""Ordinary CI must execute the selected files, not unrelated canaries or globs."""

import subprocess
import xml.etree.ElementTree as ET

import pytest
from scripts import run_affected


def plan(*tests, nodes=(), browser=False, tex=False):
    return {
        "tests": tests,
        "nodes": list(nodes),
        "rust": False,
        "workflow": False,
        "audit": False,
        "floor": False,
        "editor": False,
        "lint": [],
        "browser": browser,
        "tex": tex,
        "schema": False,
        "package": False,
    }


@pytest.mark.parametrize("passes", [True, False])
def test_only_selected_file_runs_and_its_failure_propagates(
    tmp_path, monkeypatch, passes
):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
    monkeypatch.delenv("PYTEST_ADDOPTS", raising=False)
    directory = tmp_path / "tests"
    directory.mkdir()
    selected = directory / "test_한 example.py"
    selected.write_text(
        f"def test_selected():\n    assert {passes}\n", encoding="utf-8"
    )
    (directory / "test_other.py").write_text("def test_unrelated(): assert False\n")
    report = tmp_path / "results.xml"
    choice = plan(str(selected.relative_to(tmp_path)), browser=True, tex=True)
    if passes:
        run_affected.check(choice, report)
    else:
        with pytest.raises(subprocess.CalledProcessError):
            run_affected.check(choice, report)
    names = [n.get("name") for n in ET.parse(report).iter("testcase")]
    assert names == ["test_selected"]


def test_skip_in_selected_browser_contract_is_not_success(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
    monkeypatch.delenv("PYTEST_ADDOPTS", raising=False)
    (tmp_path / "tests").mkdir()
    name = "tests/test_editor_browser.py"
    (tmp_path / name).write_text(
        "import pytest\n\ndef test_dragging_the_legend_moves_it_and_persists():\n"
        '    pytest.skip("no browser")\n\ndef test_other(): assert True\n'
    )
    with pytest.raises(SystemExit, match="Failed browser check"):
        run_affected.check(plan(name, browser=True), tmp_path / "results.xml")


@pytest.mark.parametrize("skip_second", [False, True])
def test_exact_function_executes_its_parameters_but_not_its_neighbors(
    tmp_path, monkeypatch, skip_second
):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
    monkeypatch.delenv("PYTEST_ADDOPTS", raising=False)
    (tmp_path / "tests").mkdir()
    source = "tests/test_guide.py"
    (tmp_path / source).write_text(
        "import pytest\n@pytest.mark.parametrize('n',[1,2])\ndef test_guide(n):\n"
        f"    if n == 2 and {skip_second}: pytest.skip('tool missing')\n"
        "def test_neighbor(): assert False\n"
    )
    choice = plan(nodes=[f"{source}::test_guide"])
    report = tmp_path / "results.xml"
    if skip_second:
        with pytest.raises(ValueError, match="unsuccessful selected case"):
            run_affected.check(choice, report)
    else:
        run_affected.check(choice, report)
    assert len(list(ET.parse(report).iter("testcase"))) == 2


@pytest.mark.parametrize("module", ["review_missing_data", "review_temporal_precision"])
def test_independently_selected_optional_data_tests_require_real_adapters(module):
    choice = plan(f"tests/test_{module}.py")
    assert run_affected.flags(choice)["adapters"]
