import hashlib
import io
import json
import os
import tempfile
from pathlib import Path
from zipfile import ZipFile

import pytest
from matplotlib import pyplot as plt
from matplotlib.font_manager import FontProperties, findfont
from PIL import Image

import mudplot as mp
from mudplot._bundle_build import _strip_pgf_preamble, build_bundle
from mudplot._bundle_format import PLAN_SCHEMA, verify_archive
from mudplot._cli_result import CliProblem

_BIB = b"@article{study, title={An example study}}\r\n"
_SPEC_MEMBER = "figures/chart/chart.mplot.json"


def _spec(directory, name="chart", *, oversized=False, cited=False):
    plot = mp.plot({"x": [1, 2, 3], "y": [1, 3, 2], "g": ["A"] * 3})
    if cited:
        plot = plot.line(
            "x", "y", group="g", references={"A": mp.Reference(citation="study")}
        )
    else:
        plot = plot.line("x", "y")
    size = (10_000, 10_000) if oversized else (2.5, 2)
    spec = plot.size(*size).font(family="DejaVu Sans").spec
    spec.dpi = 80
    path = directory / f"{name}.mplot.json"
    raw = (mp.to_json(spec).replace("\n", "\r\n") + "\r\n").encode()
    path.write_bytes(raw)
    return path


def _entry(path, ident="chart", formats=("png",)):
    return {"id": ident, "spec": path.name, "formats": list(formats)}


def _plan(directory, *figures, **values):
    path = directory / "plan.json"
    path.write_text(json.dumps({"schema": PLAN_SCHEMA, "figures": figures, **values}))
    return path


def _symlink(path, target, *, directory=False):
    try:
        path.symlink_to(target, target_is_directory=directory)
    except (NotImplementedError, OSError) as exc:
        pytest.skip(f"cannot create test symlink: {exc}")


@pytest.mark.parametrize(
    ("include_specs", "include_bib"),
    [(False, False), (True, False), (False, True), (True, True)],
)
def test_independent_spec_and_bib_opt_ins(tmp_path, include_specs, include_bib):
    source = _spec(tmp_path, cited=True)
    raw = source.read_bytes()
    bib = tmp_path / "sources.bib"
    bib.write_bytes(_BIB)
    plan = _plan(tmp_path, _entry(source), bibliography=bib.name)
    output = tmp_path / "handoff.zip"

    manifest = build_bundle(
        plan, output, include_specs=include_specs, include_bib=include_bib
    )

    assert manifest == verify_archive(output)
    assert manifest["bibliography"] == {
        "sha256": hashlib.sha256(_BIB).hexdigest(),
        "included": include_bib,
    }
    assert manifest["figures"][0]["source_sha256"] == hashlib.sha256(raw).hexdigest()
    with ZipFile(output) as archive:
        names = {"manifest.json", "figures/chart/chart.png"}
        if include_specs:
            names.add(_SPEC_MEMBER)
            assert archive.read(_SPEC_MEMBER) == raw
        if include_bib:
            names.add("references.bib")
            assert archive.read("references.bib") == _BIB
        assert set(archive.namelist()) == names
        assert str(tmp_path).encode() not in archive.read("manifest.json")


def test_include_bib_requires_plan_bibliography(tmp_path):
    plan = _plan(tmp_path, _entry(_spec(tmp_path)))
    output = tmp_path / "handoff.zip"
    with pytest.raises(
        CliProblem, match="--include-bib requires a bibliography"
    ) as error:
        build_bundle(plan, output, include_bib=True)
    assert error.value.invalid
    assert not output.exists()


def test_missing_bibliography_file_is_an_io_failure(tmp_path):
    plan = _plan(tmp_path, _entry(_spec(tmp_path)), bibliography="not-there.bib")
    with pytest.raises(CliProblem, match="bibliography") as error:
        build_bundle(plan, tmp_path / "handoff.zip")
    assert (error.value.code, error.value.invalid) == ("file-not-found", False)


@pytest.mark.parametrize(
    ("contents", "code"),
    [(b"@article{other,title={Other}}", "bib-missing"), (_BIB * 2, "bib-duplicate")],
)
def test_later_figure_bibliography_error_precedes_render_and_has_location(
    tmp_path, contents, code
):
    first = _entry(_spec(tmp_path, oversized=True))
    second = _entry(_spec(tmp_path, "later", cited=True), "later")
    bib = tmp_path / "sources.bib"
    bib.write_bytes(contents)
    plan = _plan(tmp_path, first, second, bibliography=bib.name)
    output = tmp_path / "handoff.zip"

    # Rendering the first figure would fail the renderer's canvas budget.
    with pytest.raises(
        CliProblem, match=r"later.*panel 0 layer 0 reference\['A'\].*study"
    ) as error:
        build_bundle(plan, output)
    assert error.value.invalid and error.value.code == code
    assert error.value.location == {
        "figure_id": "later",
        "panel": 0,
        "layer": 0,
        "group": "A",
    }
    assert not output.exists()


def test_duplicate_bibliography_key_is_rejected_even_when_unused(tmp_path):
    bib = tmp_path / "sources.bib"
    bib.write_bytes(_BIB * 2)
    plan = _plan(tmp_path, _entry(_spec(tmp_path)), bibliography=bib.name)
    with pytest.raises(
        CliProblem, match=r"bibliography: duplicate BibTeX key 'study'.*unused"
    ):
        build_bundle(plan, tmp_path / "handoff.zip")


@pytest.mark.parametrize("invalid", ["duplicate id", "unknown field", "invalid layer"])
def test_rejects_invalid_later_figure_before_first_render(tmp_path, invalid):
    first = _spec(tmp_path, oversized=True)
    later = _spec(tmp_path, "later")
    ident = "chart" if invalid == "duplicate id" else "later"
    if invalid == "duplicate id":
        expected = "duplicate figure ID 'chart'"
    else:
        payload = json.loads(later.read_bytes())
        layer = payload["panels"][0]["layers"][0]
        if invalid == "unknown field":
            layer["mystery"] = True
            expected = r"later.*panels\[0\]\.layers\[0\]\.mystery"
        else:
            layer["x"] = "not-a-column"
            expected = "not-a-column"
        later.write_text(json.dumps(payload))
    plan = _plan(tmp_path, _entry(first), _entry(later, ident))
    output = tmp_path / "handoff.zip"

    with pytest.raises(CliProblem, match=expected) as error:
        build_bundle(plan, output)
    assert error.value.invalid and error.value.location["figure_id"] == ident
    assert not output.exists()


@pytest.mark.parametrize(
    "bad_plan",
    [
        lambda value: value.replace('"schema":', '"schema":null,"schema":', 1),
        lambda value: value.replace('"figures":', '"unexpected":true,"figures":', 1),
        lambda value: value.replace('["png"]', '"png"', 1),
        lambda value: value.replace('["png"]', '["png", "png"]', 1),
    ],
)
def test_plan_does_not_accept_duplicate_unknown_or_mistyped_fields(tmp_path, bad_plan):
    plan = _plan(tmp_path, _entry(_spec(tmp_path, oversized=True)))
    plan.write_text(bad_plan(plan.read_text()))
    with pytest.raises(CliProblem) as error:
        build_bundle(plan, tmp_path / "handoff.zip")
    assert error.value.invalid and error.value.code == "invalid-plan"


@pytest.mark.parametrize("escape", ["absolute", "parent", "symlink", "excursion"])
def test_plan_sources_cannot_traverse_outside_plan_directory(tmp_path, escape):
    root = tmp_path / "paper"
    root.mkdir()
    source = _spec(tmp_path)
    if escape == "absolute":
        relative = str(source)
    elif escape == "parent":
        relative = "../" + source.name
    elif escape == "symlink":
        link = root / "external"
        _symlink(link, source)
        relative = link.name
    else:
        # An outside symlink that points back inside still traverses outside.
        inside = _spec(root)
        back_inside = tmp_path / "back-inside"
        _symlink(back_inside, inside)
        link = root / "excursion"
        _symlink(link, back_inside)
        relative = link.name
    plan = _plan(root, {**_entry(source), "spec": relative})
    with pytest.raises(CliProblem, match="inside the plan directory") as error:
        build_bundle(plan, tmp_path / "handoff.zip")
    assert error.value.invalid


def test_inside_symlink_is_a_valid_source_relative_to_plan_not_cwd(tmp_path):
    sub = tmp_path / "specs"
    sub.mkdir()
    source = _spec(sub)
    link = tmp_path / "local"
    _symlink(link, sub.name, directory=True)
    plan = _plan(tmp_path, {**_entry(source), "spec": f"{link.name}/{source.name}"})
    output = tmp_path / "handoff.zip"
    build_bundle(plan, output, include_specs=True)
    with ZipFile(output) as archive:
        assert archive.read(_SPEC_MEMBER) == source.read_bytes()


def test_plan_rejects_nonregular_source(tmp_path):
    directory = tmp_path / "not-a-spec"
    directory.mkdir()
    plan = _plan(tmp_path, _entry(directory))
    with pytest.raises(CliProblem, match="must be a regular file") as error:
        build_bundle(plan, tmp_path / "handoff.zip")
    assert error.value.invalid


@pytest.mark.parametrize("target", ["plan", "spec", "bib"])
def test_output_cannot_alias_any_input(tmp_path, target):
    source = _spec(tmp_path)
    bib = tmp_path / "sources.bib"
    bib.write_bytes(_BIB)
    plan = _plan(tmp_path, _entry(source), bibliography=bib.name)
    original = {"plan": plan, "spec": source, "bib": bib}[target]
    before = original.read_bytes()
    output = tmp_path / "handoff.zip"
    os.link(original, output)

    with pytest.raises(CliProblem, match="different file from every input") as error:
        build_bundle(plan, output)
    assert error.value.code == "output-is-input"
    assert output.read_bytes() == original.read_bytes() == before


def test_plan_cannot_reuse_source_alias(tmp_path):
    source = _spec(tmp_path)
    second = tmp_path / "alias.mplot.json"
    os.link(source, second)
    plan = _plan(tmp_path, _entry(source), _entry(second, "later"))
    with pytest.raises(CliProblem, match=r"later.*aliases.*chart") as error:
        build_bundle(plan, tmp_path / "handoff.zip")
    assert error.value.invalid


def test_build_reuses_snapshots_when_inputs_change_during_render(tmp_path, monkeypatch):
    from mudplot import _render

    first = _spec(tmp_path)
    second = _spec(tmp_path, "later", cited=True)
    original = second.read_bytes()
    bib = tmp_path / "sources.bib"
    bib.write_bytes(_BIB)
    plan = _plan(
        tmp_path, _entry(first), _entry(second, "later"), bibliography=bib.name
    )
    output = tmp_path / "handoff.zip"
    save = _render.save

    def mutate_inputs_and_save(spec, filename):
        if Path(filename).name == "chart.png":
            second.write_bytes(b"not a spec any more")
            bib.write_bytes(b"@article{wrong,title={No}}")
        return save(spec, filename)

    monkeypatch.setattr(_render, "save", mutate_inputs_and_save)
    manifest = build_bundle(plan, output, include_specs=True, include_bib=True)
    with ZipFile(output) as archive:
        assert archive.read("figures/later/later.mplot.json") == original
        assert archive.read("references.bib") == _BIB
    expected = hashlib.sha256(original).hexdigest()
    assert manifest["figures"][1]["source_sha256"] == expected
    assert manifest["bibliography"]["sha256"] == hashlib.sha256(_BIB).hexdigest()


def test_render_failure_preserves_archive_and_cleans_stage(tmp_path, monkeypatch):
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(scratch))
    first = _spec(tmp_path)
    plan = _plan(tmp_path, _entry(first))
    destination = tmp_path / "handoff.zip"
    build_bundle(plan, destination)
    prior = destination.read_bytes()
    late_failure = _spec(tmp_path, "too-big", oversized=True)
    _plan(tmp_path, _entry(first), _entry(late_failure, "too-big"))
    entries = set(tmp_path.iterdir())
    figures = set(plt.get_fignums())

    with pytest.raises(CliProblem, match=r"too-big.*canvas exceeds"):
        build_bundle(plan, destination)

    assert destination.read_bytes() == prior
    assert verify_archive(destination)["figures"][0]["id"] == "chart"
    assert set(tmp_path.iterdir()) == entries and not list(scratch.iterdir())
    assert set(plt.get_fignums()) == figures


def test_archive_determinism_and_exact_native_render(tmp_path):
    plan = _plan(tmp_path, _entry(_spec(tmp_path), formats=("png", "pdf", "svg")))
    first = tmp_path / "one.zip"
    second = tmp_path / "two.zip"
    figures = set(plt.get_fignums())
    manifest = build_bundle(plan, first)
    build_bundle(plan, second)

    assert first.read_bytes() == second.read_bytes()
    assert verify_archive(first) == manifest
    font = Path(findfont(FontProperties(family=["DejaVu Sans"]))).read_bytes()
    font_digest = hashlib.sha256(font).hexdigest()
    assert manifest["figures"][0]["primary_font_sha256"] == font_digest
    assert manifest["bibliography"] is None
    with ZipFile(first) as archive:
        with Image.open(io.BytesIO(archive.read("figures/chart/chart.png"))) as image:
            assert image.format == "PNG" and image.size == (200, 160)
            colors = image.getcolors(200 * 160)
            assert colors is not None and len(colors) > 10
        assert archive.read("figures/chart/chart.pdf").startswith(b"%PDF-")
        svg = archive.read("figures/chart/chart.svg")
        assert b'width="180pt" height="144pt"' in svg
    assert set(plt.get_fignums()) == figures


@pytest.mark.parametrize(
    "font_path", [b"/usr/share/fonts/", b"C:/Private/Font/", b"relative/"]
)
def test_pgf_only_removes_generated_comment_block_with_local_paths(tmp_path, font_path):
    path = tmp_path / "chart.pgf"
    header = b"%% Creator: Matplotlib, PGF backend\r\n%% \\usepackage{import}\r\n%%\r\n"
    preamble = (
        b"%% Matplotlib used the following preamble\r\n"
        b"%%   \\setmainfont{example.ttf}[Path=\\detokenize{" + font_path + b"}]\r\n"
        b"%%\r\n"
    )
    body = (
        b"\\begingroup%\r\n"
        b"%% keep this drawing comment: /tmp/example\r\n"
        b"\\endgroup%\r\n"
    )
    path.write_bytes(header + preamble + body)
    _strip_pgf_preamble(path)
    expected_comment = preamble if font_path == b"relative/" else b""
    assert path.read_bytes() == header + expected_comment + body
