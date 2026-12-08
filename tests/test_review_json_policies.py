"""JSON-08/09/10/12: explicit structural policies and bounded corrupt-input checks."""

from __future__ import annotations

import copy
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import jsonschema
import mudplot as mp
import pytest
from mudplot.spec import LayerSpec

TOKEN_CASES = json.loads(
    (Path(__file__).parent / "fixtures/review_render_tokens.json").read_text(
        encoding="utf-8"
    )
)["cases"]


@pytest.mark.parametrize("case", TOKEN_CASES, ids=lambda case: case["id"])
def test_render_token_fixture_schema_python_and_cli_migrate_agree(case, tmp_path):
    from mudplot.__main__ import main

    payload = case["spec"]
    jsonschema.Draft202012Validator(mp.json_schema()).validate(payload)
    expected = mp.from_json(json.dumps(payload))
    assert mp.validate(expected) == []
    assert getattr(expected.panels[0].layers[0], case["field"]) == case["value"]
    source, output = tmp_path / "input.json", tmp_path / "output.json"
    source.write_text(json.dumps(payload), encoding="utf-8")
    assert main(["migrate", str(source), "-o", str(output)]) == 0
    assert mp.load_spec(output) == expected


@pytest.mark.parametrize(
    "case",
    [c for c in TOKEN_CASES if c["variant"] == "empty"],
    ids=lambda case: case["id"],
)
def test_fresh_cli_empty_render_token_matches_python_png(case, tmp_path):
    import matplotlib.pyplot as plt

    source, expected, actual = (
        tmp_path / name for name in ("input.json", "expected.png", "actual.png")
    )
    source.write_text(json.dumps(case["spec"]), encoding="utf-8")
    plt.close(mp.save(mp.load_spec(source), str(expected)))
    result = subprocess.run(
        [sys.executable, "-m", "mudplot", "render", str(source), str(actual)],
        capture_output=True,
        text=True,
        timeout=30,
        env={**os.environ, "MPLBACKEND": "Agg"},
    )
    assert result.returncode == 0, result.stderr
    assert actual.read_bytes() == expected.read_bytes()


def test_legacy_inspection_drops_unknown_model_fields_but_keeps_data_metadata():
    original = (
        mp.plot({"x": [1, 2], "y": [2, 3], "metadata": [{"future": True}, None]})
        .line("x", "y")
        .spec
    )
    value = original.to_dict()
    value["future_figure"] = {"literal": 1}
    value["theme"]["future_theme"] = 2
    value["panels"][0]["future_panel"] = 3
    value["panels"][0]["layers"][0]["future_layer"] = 4
    with pytest.raises(ValueError, match=r"unknown field: future_figure$"):
        mp.from_json(json.dumps(value))
    restored = mp.from_json(json.dumps(value), strict_fields=False)
    assert restored == original
    invalid = copy.deepcopy(value)
    invalid["version"] = "999.future"
    with pytest.raises(ValueError, match="version"):
        mp.from_json(json.dumps(invalid), strict_fields=False)
    assert restored.data.columns["metadata"] == [{"future": True}, None]


@pytest.mark.parametrize(
    "value", [{}, {"marker_size": None}, {"marker_size": 0}, {"marker_size": 7.5}]
)
def test_optional_marker_omission_null_zero_and_explicit_value(value):
    plot = mp.plot({"x": [1], "y": [2]}).scatter("x", "y", **value)
    expected = value.get("marker_size")
    assert plot.spec.panels[0].layers[0].marker_size == expected
    jsonschema.Draft202012Validator(mp.json_schema()).validate(plot.spec.to_dict())
    restored = mp.Plot.from_json(plot.to_json())
    assert restored.spec.panels[0].layers[0].marker_size == expected
    assert restored.spec == plot.spec
    layer = LayerSpec.from_dict({"type": "scatter", "x": "x", "y": "y", **value})
    assert isinstance(layer, LayerSpec)
    assert layer.marker_size == expected


@pytest.mark.parametrize("size", [None, 0, 4])
@pytest.mark.parametrize(
    "kind,colored",
    [
        ("line", False),
        ("scatter", False),
        ("scatter", True),
        ("regplot", False),
        ("stripplot", False),
        ("errorbar", False),
        ("scatter3d", False),
        ("scatter3d", True),
        ("line3d", False),
    ],
)
def test_optional_marker_zero_is_not_an_automatic_size_in_artists(kind, colored, size):
    import numpy as np
    from matplotlib.collections import PathCollection

    plot = mp.plot(
        {
            "x": [0, 1, 2, 3],
            "y": [0.2, 1.1, 2.3, 2.9],
            "z": [1, 2, 1, 2],
            "c": [0, 1, 2, 3],
            "err": [0.1] * 4,
        }
    )
    if kind.endswith("3d"):
        plot.projection3d()
    options = {"marker_size": size, "marker": "o"}
    if colored:
        options["c"] = "c"
    if kind == "regplot":
        options["confidence"] = None
    if kind == "errorbar":
        options["yerr"] = "err"
    getattr(plot, kind)("x", "y", *(["z"] if kind.endswith("3d") else []), **options)
    assert mp.validate(plot.spec) == []
    restored = mp.Plot.from_json(plot.to_json())
    assert restored.spec == plot.spec
    axes = restored.render().axes[0]
    expected = (4 if kind == "errorbar" else 6) if size is None else size
    if kind in ("line", "line3d", "errorbar"):
        assert axes.lines[0].get_markersize() == expected
    else:
        points = axes.collections[0]
        assert isinstance(points, PathCollection)
        assert np.allclose(points.get_sizes(), expected**2)


@pytest.mark.parametrize(
    "kind",
    [
        "line",
        "line3d",
        "scatter",
        "scatter3d",
        "regplot",
        "errorbar",
        "stripplot",
        "pointplot",
    ],
)
def test_explicit_empty_marker_is_not_automatic(kind):
    plot = mp.plot(
        {
            "x": [0, 1, 2, 3],
            "y": [0.2, 1.1, 2.3, 2.9],
            "z": [1, 2, 1, 2],
            "err": [0.1] * 4,
        }
    )
    if kind.endswith("3d"):
        plot.projection3d()
    options: dict[str, str | None] = {"marker": ""}
    if kind == "regplot":
        options["confidence"] = None
    if kind == "errorbar":
        options["yerr"] = "err"
    getattr(plot, kind)("x", "y", *(["z"] if kind.endswith("3d") else []), **options)
    jsonschema.Draft202012Validator(mp.json_schema()).validate(plot.spec.to_dict())
    assert mp.validate(plot.spec) == []
    restored = mp.Plot.from_json(plot.to_json())
    assert restored.spec.panels[0].layers[0].marker == ""
    axes = restored.render().axes[0]
    if kind in ("line", "line3d", "errorbar", "pointplot"):
        assert axes.lines[0].get_marker() in ("", "None", "none", " ")
    else:
        assert len(axes.collections[0].get_paths()[0]) == 0


@pytest.mark.parametrize("kind", ["line", "line3d", "pointplot", "hline", "vline"])
def test_explicit_empty_line_style_is_not_automatic(kind):
    plot = mp.plot({"x": [1, 2], "y": [2, 3], "z": [0, 1]})
    if kind.endswith("3d"):
        plot.projection3d()
    if kind in ("hline", "vline"):
        getattr(plot, kind)(1, line_style="")
    else:
        getattr(plot, kind)(
            "x", "y", *(["z"] if kind.endswith("3d") else []), line_style=""
        )
    assert mp.validate(plot.spec) == []
    restored = mp.Plot.from_json(plot.to_json())
    assert restored.spec.panels[0].layers[0].line_style == ""
    assert restored.render().axes[0].lines[0].get_linestyle() in (
        "None",
        "none",
        "",
        " ",
    )


def test_canonical_keys_whitespace_and_unicode_do_not_reorder_or_coerce_data():
    plot = mp.plot({"x": [2, 1], "y": [4, 3], "label": ["한글 Ω 😀", "<&>"]}).line(
        "x", "y"
    )
    expected = mp.to_json(plot.spec, indent=None, sort_keys=True)
    value = plot.spec.to_dict()
    variants = [
        json.dumps(value, ensure_ascii=False),
        json.dumps(value, ensure_ascii=True, indent=4),
        json.dumps(dict(reversed(list(value.items()))), ensure_ascii=False),
    ]
    hashes = [
        hashlib.sha256(
            mp.to_json(mp.from_json(text), indent=None, sort_keys=True).encode()
        ).hexdigest()
        for text in variants
    ]
    assert hashes == [hashlib.sha256(expected.encode()).hexdigest()] * len(variants)
    changed = copy.deepcopy(value)
    changed["data"]["columns"]["x"].reverse()
    assert (
        mp.to_json(mp.FigureSpec.from_dict(changed), indent=None, sort_keys=True)
        != expected
    )
    changed = copy.deepcopy(value)
    changed["data"]["columns"]["x"] = [2.0, 1.0]
    assert (
        mp.to_json(mp.FigureSpec.from_dict(changed), indent=None, sort_keys=True)
        != expected
    )


@pytest.mark.parametrize("kind", ["truncated", "bad_utf8", "deep", "large_valid"])
def test_cli_damage_does_not_replace_output_and_next_migrate_can_recover(
    tmp_path, kind
):
    source, target = tmp_path / "input.json", tmp_path / "output.json"
    if kind == "truncated":
        payload = b'{"data":{"columns":{"x":[1,2]}'
    elif kind == "bad_utf8":
        payload = b'{"suptitle":"' + bytes([255]) + b'"}'
    elif kind == "deep":
        payload = (
            '{"data":{"columns":{"x":' + "[" * 3000 + "0" + "]" * 3000 + "}}}"
        ).encode()
    else:
        payload = json.dumps(
            {"data": {"columns": {"unused": list(range(20000))}}}
        ).encode()
    source.write_bytes(payload)
    target.write_bytes(b"previous output")
    argv = [sys.executable, "-m", "mudplot", "migrate", str(source), "-o", str(target)]
    result = subprocess.run(argv, capture_output=True, text=True, timeout=20)
    assert source.read_bytes() == payload
    assert "Traceback" not in result.stderr
    if kind == "large_valid":
        assert result.returncode == 0, result.stderr
        assert mp.load_spec(target).data.columns["unused"] == list(range(20000))
    else:
        assert result.returncode == 1 and "error:" in result.stderr
        assert target.read_bytes() == b"previous output"
    source.write_text('{"suptitle":"recovered"}', encoding="utf-8")
    recovered = subprocess.run(argv, capture_output=True, text=True, timeout=20)
    assert recovered.returncode == 0, recovered.stderr
    assert mp.load_spec(target).suptitle == "recovered"


@pytest.mark.parametrize("kind", ["truncated", "bad_utf8", "deep", "large_valid"])
def test_bounded_child_json_checks_are_errors_or_lossless_and_can_recover(kind):
    code = """import sys
import mudplot as m
kind=sys.argv[1]
if kind=='truncated': payload='{"data":{"columns":{"x":[1,2]}'
elif kind=='bad_utf8': payload=b'{"suptitle":"'+bytes([255])+b'"}'
elif kind=='deep': payload='{"data":{"columns":{"x":'+ '['*3000+'0'+']'*3000+'}}}'
else: payload='{"data":{"columns":{"unused":['+','.join(map(str,range(20000)))+']}}}'
try:
    spec=m.from_json(payload)
except ValueError:
    assert kind!='large_valid'
else:
    assert kind=='large_valid'
    assert m.from_json(m.to_json(spec)).data.columns['unused']==list(range(20000))
assert m.from_json('{"suptitle":"recovered"}').suptitle=='recovered'
"""
    subprocess.run(
        [sys.executable, "-c", code, kind],
        env={**os.environ, "PYTHONUTF8": "1"},
        check=True,
        timeout=20,
    )
