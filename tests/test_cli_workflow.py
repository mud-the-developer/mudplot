"""Agent-facing commands: raw inputs, transaction boundaries and real diagnostics."""

import json
import os
import subprocess
import sys
from pathlib import Path

import mudplot as mp
import pytest
from mudplot.__main__ import main


def call(capsys, *tokens):
    exit_code = main([*map(str, tokens), "--json"])
    captured = capsys.readouterr()
    return exit_code, json.loads(captured.out)


def test_first_figure_and_edits_roundtrip_without_renderer(tmp_path):
    csv = tmp_path / "raw table.csv"
    csv.write_text("step,method,ms\n1,01,32\n2,01,36\n1,02,48\n2,02,41\n")
    draft = tmp_path / "draft.mplot.json"
    printed = tmp_path / "print.mplot.json"
    edits = tmp_path / "edits.json"
    edits.write_text(
        json.dumps(
            [
                {"type": "SetTitle", "text": "Latency"},
                {"type": "SetPalette", "profile": "mono-lightstep"},
                {"type": "SetStyle", "name": "technical"},
            ]
        )
    )

    def cli(*argv):
        result = subprocess.run(
            [sys.executable, "-S", "-m", "mudplot", *map(str, argv), "--json"],
            cwd=Path(__file__).resolve().parents[1],
            capture_output=True,
            text=True,
            timeout=15,
        )
        assert result.returncode == 0, result.stderr
        return json.loads(result.stdout)

    survey = cli("inspect", csv)["table"]
    assert survey["rows"] == 4
    assert [c["name"] for c in survey["columns"]] == ["step", "method", "ms"]
    result = cli(
        "create",
        csv,
        "--kind",
        "line",
        "--style",
        "classic",
        "--stroke",
        "bold",
        "--x",
        "step",
        "--y",
        "ms",
        "--group",
        "method",
        "--ylabel",
        "Latency (ms)",
        "-o",
        draft,
    )
    assert (result["status"], result["outputs"]) == ("ok", [str(draft)])
    original = draft.read_bytes()
    frame = mp.load_spec(draft).theme
    assert frame.axes.spines == "LB" and frame.font.family == "STIXGeneral"
    assert cli("apply", draft, edits, "-o", printed)["actions_applied"] == 3
    assert cli("validate", printed, "--strict-fields")["status"] == "ok"
    spec = mp.load_spec(printed)
    assert spec.theme.axes.spines == "LRTB" and spec.theme.ticks.top
    assert spec.theme.stroke == "bold" and spec.theme.axes.line_width == 0.9
    assert spec.data.columns == {
        "step": [1, 2, 1, 2],
        "method": ["01", "01", "02", "02"],
        "ms": [32, 36, 48, 41],
    }
    assert (
        spec.theme.redundant_encoding
        and spec.theme.palette.colors
        == mp.plot().palette(profile="mono-lightstep").spec.theme.palette.colors
    )
    assert (
        spec.panels[0].title == "Latency" and spec.panels[0].y.label == "Latency (ms)"
    )
    assert draft.read_bytes() == original


@pytest.mark.parametrize(
    ("kind", "roles"),
    [
        ("scatter", ("--x", "step", "--y", "ms")),
        ("line", ("--x", "step", "--y", "ms")),
        ("bar", ("--x", "step", "--y", "ms")),
        ("barh", ("--x", "ms", "--y", "step")),
        ("hist", ("--x", "ms")),
        ("box", ("--x", "step", "--y", "ms")),
    ],
)
def test_unassigned_group_is_not_a_series_or_a_silently_dropped_row(
    tmp_path, capsys, kind, roles
):
    source = tmp_path / "measurements.csv"
    raw = b"step,ms,method\n1,20,None\n2,30,B\n3,40,\n4,50,B\n"
    source.write_bytes(raw)
    output = tmp_path / "chart.mplot.json"
    output.write_bytes(b"prior chart")
    code, report = call(
        capsys,
        "create",
        source,
        "--kind",
        kind,
        *roles,
        "--group",
        "method",
        "-o",
        output,
    )
    assert (code, report["status"]) == (1, "invalid")
    (finding,) = report["findings"]
    assert finding["code"] == "missing_group"
    assert finding["location"] == {"column": "method", "row": 3}
    assert source.read_bytes() == raw and output.read_bytes() == b"prior chart"


@pytest.mark.parametrize(
    ("ids", "row"),
    [
        ([1, "1", "대조군"], 2),
        (["대조군", "1", None, 1], 4),
        (["True", True, "private"], 2),
        ([True, 1, 2.5], 2),
        ([0.0, None, False], 3),
    ],
)
def test_scatter_refuses_collapsed_json_coordinates_without_writing(
    tmp_path, capsys, ids, row
):
    source = tmp_path / "measurements.json"
    raw = json.dumps({"id": ids, "height": list(range(len(ids)))}).encode()
    source.write_bytes(raw)
    output = tmp_path / "scatter.mplot.json"
    output.write_bytes(b"previous figure")
    code, report = call(
        capsys,
        "create",
        source,
        "--kind",
        "scatter",
        "--x",
        "id",
        "--y",
        "height",
        "-o",
        output,
    )
    assert (code, report["status"]) == (1, "invalid")
    (finding,) = report["findings"]
    assert (finding["code"], finding["location"]) == (
        "ambiguous_axis",
        {"column": "id", "row": row},
    )
    assert "private" not in finding["message"] and "대조군" not in finding["message"]
    assert source.read_bytes() == raw and output.read_bytes() == b"previous figure"


def test_failed_second_action_preserves_both_files_and_names_the_operation(
    tmp_path, capsys
):
    src, actions, dst = [
        tmp_path / name for name in ("in.json", "actions.json", "out.json")
    ]
    mp.save_spec(mp.plot().spec, src)
    orig = src.read_bytes()
    actions.write_text(
        json.dumps(
            [
                {"type": "SetTitle", "text": "Never persisted"},
                {"type": "SetSize", "width": -3, "height": 4},
            ]
        )
    )
    dst.write_bytes(b"previous result")
    code, data = call(capsys, "apply", src, actions, "-o", dst)
    assert (code, data["status"]) == (1, "invalid")
    assert data["findings"][0]["location"] == {
        "action_index": 1,
        "action_type": "SetSize",
    }
    assert src.read_bytes() == orig and dst.read_bytes() == b"previous result"


@pytest.mark.parametrize(
    ("raw", "path"),
    [
        ({"type": "SetTitle", "text": "title", "colour": "file-canary"}, "colour"),
        (
            {
                "type": "AddLayer",
                "layer": {"references": {"g.1": {"htref": "file-canary"}}},
            },
            'layer.references["g.1"].htref',
        ),
    ],
)
def test_cli_rejects_unknown_action_fields_with_index_type_and_raw_path(
    tmp_path, capsys, raw, path
):
    src, actions, dst = [
        tmp_path / name for name in ("in.json", "actions.json", "out.json")
    ]
    orig = b"{}"
    src.write_bytes(orig)
    batch = json.dumps([{"type": "SetTitle", "text": "Never persisted"}, raw]).encode()
    actions.write_bytes(batch)
    dst.write_bytes(b"previous result")
    code, data = call(capsys, "apply", src, actions, "-o", dst)
    assert (code, data["status"]) == (1, "invalid")
    (finding,) = data["findings"]
    assert finding["code"] == "unknown-field"
    assert finding["location"] == {
        "action_index": 1,
        "action_type": raw["type"],
        "field": path,
    }
    assert "file-canary" not in json.dumps(data)
    assert src.read_bytes() == orig and actions.read_bytes() == batch
    assert dst.read_bytes() == b"previous result"


@pytest.mark.parametrize("source", ["action", "spec"])
def test_operational_output_cannot_alias_an_input(tmp_path, capsys, source):
    spec = tmp_path / "figure.json"
    action = tmp_path / "action.json"
    alias = tmp_path / "linked.json"
    spec.write_text("{}")
    action.write_text('{"type":"SetTitle", "text":"New"}')
    protected = action if source == "action" else spec
    os.link(protected, alias)
    original = protected.read_bytes()
    code, data = call(capsys, "apply", spec, action, "-o", alias)
    assert code == 2 and data["error"]["code"] == "output-is-input"
    assert (protected.read_bytes(), alias.read_bytes()) == (original, original)


def test_cli_distinguishes_missing_citation_from_missing_bibliography(tmp_path, capsys):
    p = mp.plot({"x": [0, 1], "y": [2, 4]}).line(
        "x", "y", label="A", citation="notThere"
    )
    spec, bib = tmp_path / "fig.json", tmp_path / "refs.bib"
    mp.save_spec(p.spec, spec)
    code, data = call(capsys, "lint", spec, "--bib", bib)
    assert (
        code == 2
        and data["status"] == "error"
        and data["error"]["code"] == "file-not-found"
    )
    assert "issues" not in data
    bib.write_text("@misc{other, title={Example}}")
    code, data = call(capsys, "lint", spec, "--bib", bib)
    assert code == 1 and data["ok"] is False
    (missing,) = [i for i in data["issues"] if i["code"] == "bib-missing"]
    assert (missing["panel"], missing["layer"]) == (0, 0)
    bib.write_text("@misc{notThere, title={Example}}")
    code, data = call(capsys, "lint", spec, "--bib", bib)
    assert code == 0 and data["ok"] is True


def test_scoped_capabilities_discover_the_exact_action_and_print_profile(capsys):
    code, result = call(
        capsys, "capabilities", "--section", "actions", "--name", "SetPalette"
    )
    assert code == 0 and result == {
        "actions": {"SetPalette": mp.capabilities()["actions"]["SetPalette"]}
    }
    code, result = call(
        capsys,
        "capabilities",
        "--section",
        "custom_categorical_palette",
        "--name",
        "mono-lightstep",
    )
    profile = result["custom_categorical_palette"]["mono-lightstep"]
    assert (
        code == 0
        and profile["colors"]
        == mp.plot().palette(profile="mono-lightstep").spec.theme.palette.colors
    )
    code, result = call(
        capsys, "capabilities", "--section", "styles", "--name", "editorial"
    )
    assert code == 0
    recipe = result["styles"]["editorial"]
    assert recipe["axes"]["spines"] == "TB" and recipe["grid"]["axis"] == "y"
    code, result = call(
        capsys, "capabilities", "--section", "layers", "--name", "missing"
    )
    assert code == 2 and result["error"]["code"] == "unknown-name"


def test_invalid_cli_arguments_and_strict_fields_have_different_statuses(
    tmp_path, capsys
):
    code, result = call(capsys, "create", "--kind", "does-not-exist")
    assert code == 2 and result["error"]["code"] == "usage"
    spec = tmp_path / "fig.json"
    spec.write_text('{"panels":[{"titel":"credential-canary"}]}')
    code, result = call(capsys, "validate", spec)
    assert code == 1 and result["status"] == "invalid"
    (finding,) = result["findings"]
    assert (
        finding["code"] == "unknown-field"
        and finding["location"]["field"] == "panels[0].titel"
    )
    assert "credential-canary" not in json.dumps(result)


@pytest.mark.parametrize(
    ("original", "error_code", "location"),
    [
        (
            b'{"panels":[{"titel":{"confidential":"file-canary"}}]}',
            "unknown-field",
            {"field": "panels[0].titel"},
        ),
        (b'{"typo":0,"version":["file-canary"]}', "invalid-spec", {}),
    ],
)
@pytest.mark.parametrize("command", ["render", "apply", "migrate"])
def test_cli_refuses_to_write_outputs_for_invalid_source(
    tmp_path, capsys, command, original, error_code, location
):
    src, actions, dst = [
        tmp_path / name for name in ("in.json", "actions.json", "out.png")
    ]
    src.write_bytes(original)
    actions.write_text('{"type":"SetTitle","text":"Never persisted"}')
    dst.write_bytes(b"previous result")
    tail = {
        "render": (dst,),
        "apply": (actions, "-o", dst),
        "migrate": ("-o", dst),
    }
    code, data = call(capsys, command, src, *tail[command])
    assert (code, data["status"]) == (1, "invalid")
    (finding,) = data["findings"]
    assert finding["code"] == error_code
    assert finding["location"] == location
    assert "file-canary" not in json.dumps(data)
    assert src.read_bytes() == original and dst.read_bytes() == b"previous result"
