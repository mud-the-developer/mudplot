"""A recipient can check, reopen and typeset the example without the author's tree."""

import json
import os
import re
import shutil
import struct
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZipFile

import mudplot as mp
import pytest
from mudplot.__main__ import main

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "paper_handoff"


def _machine(capsys, *args):
    status = main(["bundle", *map(str, args), "--json"])
    streams = capsys.readouterr()
    assert status == 0, streams
    return json.loads(streams.out)


def test_recipient_can_verify_and_reopen_at_print_size(tmp_path, capsys):
    author = tmp_path / "author"
    shutil.copytree(EXAMPLE, author)
    plan_path = author / "paper.json"
    plan = json.loads(plan_path.read_text())
    for figure in plan["figures"]:
        figure["formats"].remove("pgf")
    plan_path.write_text(json.dumps(plan))
    archive = tmp_path / "submission.zip"
    result = _machine(capsys, "build", plan_path, "-o", archive, "--include-specs")
    assert result["figures"] == ["curves", "field"]
    received = tmp_path / "received"
    received.mkdir()
    # The reader has neither the author directory nor optional rendering packages.
    archive = archive.rename(received / "received.zip")
    with ZipFile(archive) as z:
        assert "references.bib" not in z.namelist()
        for fig_id, filename, tex_width in (
            ("curves", "measurements", 252),
            ("field", "field", 516),
        ):
            name = f"figures/{fig_id}/{fig_id}"
            source = z.read(name + ".mplot.json")
            assert source == (author / f"{filename}.mplot.json").read_bytes()
            spec = mp.from_json(source.decode())
            inches = tex_width / 72.27
            png_dimensions = struct.unpack(">II", z.read(name + ".png")[16:24])
            assert png_dimensions == pytest.approx(
                (inches * spec.dpi, spec.size[1] * spec.dpi), abs=1
            )
            svg = ET.fromstring(z.read(name + ".svg"))
            assert float(svg.attrib["width"].removesuffix("pt")) / 72 == pytest.approx(
                inches, abs=0.01
            )
            box = re.search(
                rb"/MediaBox\s*\[\s*0\s+0\s+([\d.]+)\s+([\d.]+)\s*\]",
                z.read(name + ".pdf"),
            )
            assert box and float(box[1]) / 72 == pytest.approx(inches, abs=0.01)
            if fig_id == "curves":
                assert [layer.label for layer in spec.panels[0].layers] == [
                    "Model",
                    "Model",
                ]
                links = [
                    a.attrib["{http://www.w3.org/1999/xlink}href"]
                    for a in svg.iter("{http://www.w3.org/2000/svg}a")
                ]
                assert links == [
                    "https://example.org/method-a",
                    "https://example.org/method-b",
                ]
    shutil.rmtree(author)
    core = Path(mp.__file__).resolve().parent.parent
    run = subprocess.run(
        [
            sys.executable,
            "-S",
            "-m",
            "mudplot",
            "bundle",
            "verify",
            archive.name,
            "--json",
        ],
        cwd=received,
        env={**os.environ, "PYTHONPATH": str(core)},
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(run.stdout)["files"] == result["files"]
    assert sorted(received.iterdir()) == [archive]


@pytest.mark.skipif(shutil.which("xelatex") is None, reason="needs XeLaTeX")
def test_failed_tex_build_names_the_figure_and_preserves_the_archive(tmp_path, capsys):
    import matplotlib as mpl

    figure = "field.mplot.json"
    shutil.copyfile(EXAMPLE / figure, tmp_path / figure)
    plan = tmp_path / "plan.json"
    plan.write_text(
        json.dumps(
            {
                "schema": "mudplot.bundle-plan/1",
                "figures": [{"id": "field", "spec": figure, "formats": ["pgf"]}],
            }
        )
    )
    archive = tmp_path / "submission.zip"
    archive.write_bytes(b"previous submission")
    with mpl.rc_context({"pgf.preamble": r"\usepackage{mudplot-absent-test-package}"}):
        code = main(["bundle", "build", str(plan), "-o", str(archive), "--json"])
    assert code == 2
    problem = json.loads(capsys.readouterr().out)["error"]
    assert problem["code"] == "render-failed"
    assert problem["location"] == {"figure_id": "field", "format": "pgf"}
    assert "mudplot-absent-test-package" in problem["message"]
    assert archive.read_bytes() == b"previous submission"


@pytest.mark.skipif(
    any(shutil.which(name) is None for name in ("pdflatex", "bibtex", "xelatex")),
    reason="real PGF handoff needs XeLaTeX, pdfLaTeX and BibTeX",
)
def test_relocated_pgf_handoff_compiles_with_citation_and_bitmap(tmp_path, capsys):
    archive = tmp_path / "submission.zip"
    _machine(
        capsys,
        "build",
        EXAMPLE / "paper.json",
        "-o",
        archive,
        "--include-bib",
        "--include-specs",
    )
    _machine(capsys, "verify", archive)
    recipient = tmp_path / "other researcher"
    with ZipFile(archive) as z:
        z.extractall(recipient)
    curves = (recipient / "figures/curves/curves.pgf").read_text()
    assert re.findall(r"\\figcite\{([^}]+)\}", curves) == ["methodA", "methodB"]
    shutil.copyfile(EXAMPLE / "paper.tex", recipient / "paper.tex")
    latex = [
        "pdflatex",
        "-interaction=nonstopmode",
        "-no-shell-escape",
        "-halt-on-error",
        "paper.tex",
    ]
    for command in (latex, ["bibtex", "paper"], latex, latex):
        run = subprocess.run(command, cwd=recipient, capture_output=True, timeout=60)
        assert run.returncode == 0, (run.stdout + run.stderr).decode(errors="replace")
    expected = {"methodA", "methodB", "field2026"}
    citations = re.findall(
        r"\\citation\{([^}]+)\}", (recipient / "paper.aux").read_text()
    )
    assert {key for group in citations for key in group.split(",")} == expected
    items = re.findall(r"\\bibitem\{([^}]+)\}", (recipient / "paper.bbl").read_text())
    assert set(items) == expected
    assert (
        "undefined" not in (recipient / "paper.log").read_text(errors="replace").lower()
    )
    assert (recipient / "paper.pdf").read_bytes().startswith(b"%PDF-")
    (bitmap,) = (recipient / "figures/field").glob("field-img*.png")
    bitmap.unlink()
    broken = subprocess.run(latex, cwd=recipient, capture_output=True, timeout=60)
    assert broken.returncode != 0 and bitmap.name.encode() in broken.stdout
