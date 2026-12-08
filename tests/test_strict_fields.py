"""Raw model field checks at the saved-spec boundary."""

import json
import subprocess
import sys

import mudplot as mp
import pytest
from mudplot.__main__ import main
from mudplot.spec import LayerSpec


def with_layer(layer):
    return {"panels": [{}, {"layers": [{}, layer]}]}


@pytest.mark.parametrize(
    ("raw", "path"),
    [
        ({"": 1}, '[""]'),
        ({"panels[0].layers": []}, '["panels[0].layers"]'),
        ({"theme": {"font": {"szie": 7}}}, "theme.font.szie"),
        (
            {"facet_template": {"template": {"titel": 1}}},
            "facet_template.template.titel",
        ),
        (with_layer({"lable": 1}), "panels[1].layers[1].lable"),
        (
            with_layer({"bins": {"x": 3, "y": 4, "zz": 5}}),
            "panels[1].layers[1].bins.zz",
        ),
        (
            with_layer({"bar_geometry": {"styles": [None, {"colro": "blue"}]}}),
            "panels[1].layers[1].bar_geometry.styles[1].colro",
        ),
        (
            with_layer({"references": {'a/b~.\n"한': {"0": "not a field"}}}),
            r'panels[1].layers[1].references["a/b~.\n\"\ud55c"]["0"]',
        ),
    ],
)
def test_unknown_field_names_the_exact_raw_location(raw, path):
    with pytest.raises(ValueError) as error:
        mp.FigureSpec.from_dict(raw)
    assert str(error.value) == f"unknown field: {path}"


def test_loaders_reject_before_discarding_values_and_do_not_change_source(tmp_path):
    path = tmp_path / "old.mplot.json"
    raw = with_layer({"lable": {"private": "Ω" * 32000}})
    text = json.dumps(raw, ensure_ascii=False)
    original = text.encode("utf-8")
    path.write_bytes(original)
    loaders = [(mp.from_json, text), (mp.Plot.from_json, text), (mp.load_spec, path)]
    for load, source in loaders:
        with pytest.raises(ValueError) as error:
            load(source)
        assert str(error.value) == "unknown field: panels[1].layers[1].lable"
        recovered = load(source, strict_fields=False)
        if isinstance(recovered, mp.Plot):
            recovered = recovered.spec
        assert recovered == mp.FigureSpec.from_dict(with_layer({}))
    assert path.read_bytes() == original


def test_submodel_rejects_unknown_fields_by_default_and_supports_legacy_recovery():
    raw = {"layer_type": "line", "label": "Observed"}
    with pytest.raises(ValueError, match=r"unknown field: layer_type$"):
        LayerSpec.from_dict(raw)
    assert LayerSpec.from_dict(raw, strict_fields=False) == LayerSpec(label="Observed")


def test_only_explicit_false_requests_the_legacy_reader():
    raw = {"typo": "not a supported field"}
    with pytest.raises(ValueError, match=r"unknown field: typo$"):
        mp.FigureSpec.from_dict(raw, strict_fields=None)


@pytest.mark.parametrize(
    "bins", [4, "auto", [1, 2], ["a", 2], {"x": [0, 1], "y": "auto"}]
)
def test_strict_reopen_keeps_union_choices_null_and_arbitrary_keys(bins):
    key = "g[1].field/~"
    columns = {key: [{"lable": {"secret": 2}}, None]}
    matrices = {key: [[1, None]]}
    raw = with_layer({"references": {key: {"href": None}}, "bins": bins, "color": None})
    raw["panels"][0]["filters"] = {key: {"unknown": False}}
    raw["data"] = {"columns": columns, "matrices": matrices}
    text = json.dumps(raw)
    spec = mp.Plot.from_json(text).spec
    assert spec == mp.from_json(text) and spec.version == "0.1"
    assert spec.data.columns == columns and spec.data.matrices == matrices
    assert spec.panels[0].filters == {key: {"unknown": False}}
    references = spec.panels[1].layers[1].references
    assert references is not None and references[key].href is None
    assert mp.from_json(mp.to_json(spec)) == spec


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('{"typo":0,"version":"99.0"}', "spec version"),
        ('{"typo":0,"version":["private"]}', "spec version must be a string"),
        ('{"panels":null}', "got null"),
        ('{"typo":1,"typo":2}', "duplicate JSON object key"),
        ('{"typo":NaN}', "non-standard JSON constant"),
        (r'{"typo":"\ud800"}', "lone surrogates"),
        (json.dumps({"panels": [{"typo": 0}] * 257}), "at most 256 panels"),
    ],
)
def test_normal_admission_boundaries_still_apply(text, expected):
    with pytest.raises(ValueError, match=expected):
        mp.from_json(text)


def test_failed_union_does_not_dump_submitted_data():
    with pytest.raises(ValueError) as error:
        mp.from_json(json.dumps(with_layer({"whis": {"private": [22]}})))
    assert "LayerSpec.whis" in str(error.value) and "private" not in str(error.value)


@pytest.mark.parametrize("strict_flag", [[], ["--strict-fields"]])
def test_strict_cli_unknowns_stop_before_bib_or_visual_work(
    tmp_path, capsys, strict_flag
):
    path = tmp_path / "figure.mplot.json"
    original = b'{"panels":[{"layers":[{"lable":"private"}]}]}'
    path.write_bytes(original)
    assert main(["validate", str(path)]) == 1
    captured = capsys.readouterr()
    message = "unknown field: panels[0].layers[0].lable"
    assert captured.out == "" and captured.err == f"error: {message}\n"
    flags = ["--visual", "--bib", str(tmp_path / "absent.bib"), "--json"]
    assert main(["lint", str(path), *strict_flag, *flags]) == 1
    captured = capsys.readouterr()
    report = json.loads(captured.out)
    assert captured.err == "" and report["ok"] is False and report["measurements"] == {}
    (issue,) = report["issues"]
    assert issue["level"] == "error" and issue["code"] == "unknown-field"
    assert issue["message"] == message
    assert issue["location"] == {"field": "panels[0].layers[0].lable"}
    assert issue["suggestion"] and path.read_bytes() == original


@pytest.mark.parametrize(
    ("contents", "code", "detail"),
    [
        (b"{", "invalid-spec", "invalid JSON"),
        (b'{"suptitle":"\xff"}', "invalid-spec", "expected UTF-8"),
        (b"null", "invalid-spec", "must be a JSON object"),
        (b'{"typo":true,"version":"99.0"}', "invalid-spec", "spec version"),
        (None, "file-not-found", None),
    ],
    ids=["malformed-json", "non-utf8", "null", "unsupported-version", "missing"],
)
def test_lint_decode_failure_is_an_operational_error(
    tmp_path, capsys, contents, code, detail
):
    path = tmp_path / "figure.mplot.json"
    if contents is not None:
        path.write_bytes(contents)

    assert main(["lint", str(path), "--json"]) == 2
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "error"
    assert result["error"]["code"] == code
    if detail is not None:
        assert detail in result["error"]["message"]
    if contents is None:
        assert not path.exists()
    else:
        assert path.read_bytes() == contents


def test_render_reports_unknown_fields_without_optional_packages(tmp_path):
    source, output = (tmp_path / name for name in ("in.json", "out.png"))
    source.write_text('{"panels":[{"y":{"lable":"private"}}]}', encoding="utf-8")
    result = subprocess.run(
        [
            sys.executable,
            "-S",
            "-m",
            "mudplot",
            "render",
            str(source),
            str(output),
            "--json",
        ],
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert result.returncode == 1 and not result.stderr
    (finding,) = json.loads(result.stdout)["findings"]
    assert finding["code"] == "unknown-field"
    assert finding["location"] == {"field": "panels[0].y.lable"}
    assert not output.exists()


def test_strict_validate_reopens_old_file_without_optional_packages(tmp_path):
    path = tmp_path / "figure.mplot.json"
    original = (
        b'{"data":{"columns":{"x":[1,2],"y":[3,4]}},'
        b'"panels":[{"layers":[{"x":"x","y":"y"}]}]}'
    )
    path.write_bytes(original)
    cli = [sys.executable, "-S", "-m", "mudplot"]
    result = subprocess.run(
        [*cli, "validate", str(path), "--strict-fields"],
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "OK: no issues found"
    assert path.read_bytes() == original
