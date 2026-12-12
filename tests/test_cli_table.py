"""Tabular authoring keeps original buffers and reports structure, not cells."""

import json

import pytest
from mudplot._cli_table import TableError, create_spec, describe, read_table
from mudplot.io import load_spec, save_spec


def test_delimited_typing_and_private_inspection(tmp_path):
    path = tmp_path / "samples.tsv"
    path.write_bytes(
        b"\xef\xbb\xbfid\tvalue\tcode\tnote\r\n"
        b'01\t-.25\t+42\t"private\ttext"\r\n'
        b"2\t+2.5e-1\t73\tNA\r\n"
        b"3\tNA\t9\t\r\n"
    )
    columns = read_table(path, text=["code"], missing=["NA"])
    assert columns == {
        "id": ["01", "2", "3"],
        "value": [-0.25, 0.25, None],
        "code": ["+42", "73", "9"],
        "note": ["private\ttext", None, None],
    }
    assert describe(columns) == {
        "rows": 3,
        "columns": [
            {"name": "id", "type": "string", "missing": 0},
            {"name": "value", "type": "number", "missing": 1},
            {"name": "code", "type": "string", "missing": 0},
            {"name": "note", "type": "string", "missing": 2},
        ],
    }


def test_csv_format_override_embedded_newline_and_default_missing(tmp_path):
    path = tmp_path / "export.dat"
    path.write_bytes(b'id,note\r\n9007199254740993,"a\r\nb"\r\n2,NA\r\n3,\r\n')
    assert read_table(path, format="csv") == {
        "id": [2**53 + 1, 2, 3],
        "note": ["a\r\nb", "NA", None],
    }


@pytest.mark.parametrize("records", [True, False])
def test_json_types_are_not_csv_inference(tmp_path, records):
    source = [
        {"id": "01", "var": True, "n": 2**53 + 1, "empty": ""},
        {"n": 1.25, "empty": None, "var": 1, "id": "02"},
    ]
    columns = {key: [row[key] for row in source] for key in source[0]}
    path = tmp_path / "samples.json"
    path.write_text(json.dumps(source if records else columns), encoding="utf-8-sig")
    loaded = read_table(path)
    assert loaded == columns
    assert [type(v) for v in loaded["var"]] == [bool, int]
    assert [c["type"] for c in describe(loaded)["columns"]] == [
        "string",
        "mixed",
        "number",
        "string",
    ]
    with pytest.raises(TableError, match="CSV/TSV"):
        read_table(path, missing=[""])


@pytest.mark.parametrize(
    ("payload", "code"),
    [
        ('[{"x": 1, "y": null}, {"x": 2}]', "row_width"),
        ('{"x": [1], "y": []}', "row_width"),
        ('{"x": {"private cell": 3}}', "invalid_column"),
        ('{"x": [["private cell"]]}', "invalid_cell"),
        ('{"x": [1e9999]}', "invalid_json"),
        ('{"x": [NaN]}', "invalid_json"),
        ('{"x": [1], "x": [2]}', "invalid_json"),
    ],
)
def test_invalid_json_table_refuses_without_dumping_cells(tmp_path, payload, code):
    path = tmp_path / "data.json"
    path.write_text(payload, encoding="utf-8")
    with pytest.raises(TableError) as caught:
        read_table(path)
    assert caught.value.code == code
    assert "private cell" not in str(caught.value)
    assert "private cell" not in str(caught.value.location)


@pytest.mark.parametrize("bad", ["too,few", "too,many,private,fields"])
def test_ragged_csv_reports_data_row_not_contents(tmp_path, bad):
    path = tmp_path / "data.csv"
    path.write_text(f"x,y,z\n1,2,3\n{bad}\n", encoding="utf-8")
    with pytest.raises(TableError) as caught:
        read_table(path)
    assert caught.value.code == "row_width"
    assert caught.value.location == {"row": 2}
    assert bad not in str(caught.value)


def test_named_text_override_must_exist_and_io_errors_propagate(tmp_path):
    path = tmp_path / "data.csv"
    with pytest.raises(FileNotFoundError):
        read_table(path)
    path.write_text("x,y\n1,2\n", encoding="utf-8")
    with pytest.raises(TableError) as caught:
        read_table(path, text=["z"])
    assert caught.value.location["column"] == "z"


@pytest.mark.parametrize(
    ("kind", "x", "y", "group", "mapped_x", "mapped_y"),
    [
        ("barh", "value", "label", "batch", "label", "value"),
        ("bar", "label", "value", "batch", "label", "value"),
        ("box", "label", "value", "batch", "label", "value"),
        ("box", "value", None, None, "value", ""),
        ("hist", "value", None, "batch", "value", ""),
        ("line", "time", "value", "batch", "time", "value"),
        ("scatter", "time", "value", "batch", "time", "value"),
    ],
)
def test_saved_editable_mapping(tmp_path, kind, x, y, group, mapped_x, mapped_y):
    columns = {
        "label": ["01", "01", "02", "02"],
        "time": [3, 1, 2, 0],
        "batch": ["A", "B", "B", "A"],
        "value": [-2, 1, 5, 3],
        "unused": [None, "", "001", "NA"],
    }
    spec = create_spec(
        columns,
        kind=kind,
        x=x,
        y=y,
        group=group,
        xlabel="Horizontal",
        ylabel="Vertical",
        title="Supplied measurements",
    )
    path = tmp_path / "candidate.mplot.json"
    save_spec(spec, path)
    saved = load_spec(path, strict_fields=True)
    assert saved.data.columns == {n: columns[n] for n in (x, y, group) if n is not None}
    panel = saved.panels[0]
    assert (panel.x.label, panel.y.label, panel.title) == (
        "Horizontal",
        "Vertical",
        "Supplied measurements",
    )
    (layer,) = panel.layers
    assert (layer.type, layer.x, layer.y, layer.group) == (
        kind,
        mapped_x,
        mapped_y,
        group,
    )


@pytest.mark.parametrize(("kind", "x", "y"), [("bar", "id", "n"), ("barh", "n", "id")])
def test_raw_bars_refuse_ambiguous_repeated_position(kind, x, y):
    columns = {"id": ["private", "private"], "n": [4, 7], "g": ["a", "a"]}
    with pytest.raises(TableError) as caught:
        create_spec(columns, kind=kind, x=x, y=y, group="g")
    assert caught.value.code == "repeated_bar"
    assert caught.value.location == {"column": "id", "row": 2}
    assert "private" not in str(caught.value)


@pytest.mark.parametrize(
    ("ext", "contents"), [("csv", "n\n1e-500\n"), ("json", '{"n":[1e-500]}')]
)
def test_tiny_nonzero_input_is_not_silently_stored_as_zero(tmp_path, ext, contents):
    path = tmp_path / f"numbers.{ext}"
    path.write_text(contents)
    with pytest.raises(TableError):
        read_table(path)


def test_unknown_mapping_names_the_visual_role():
    with pytest.raises(TableError) as caught:
        create_spec({"n": [1]}, kind="barh", x="n", y="unknown")
    assert caught.value.code == "unknown_column"
    assert caught.value.location == {"column": "unknown", "option": "y"}


def test_scatter_never_collapses_numeric_text_ids_onto_one_coordinate():
    columns = {"id": ["01", "1"], "value": [1, 2]}
    with pytest.raises(TableError) as caught:
        create_spec(columns, kind="scatter", x="id", y="value")
    assert caught.value.code == "ambiguous_axis"
    spec = create_spec(columns, kind="line", x="id", y="value")
    assert spec.panels[0].layers[0].line.predictor == "categorical"
    assert spec.data.columns["id"] == ["01", "1"]


@pytest.mark.parametrize(
    ("ids", "positions"),
    [
        ([1, "01", "A", 1], [0, 1, 2, 0]),
        ([True, 1, "A", True], [0, 1, 2, 0]),
        ([1, 1.0, 2.5], [1, 1, 2.5]),
    ],
)
def test_scatter_keeps_noncolliding_coordinates_and_repeated_observations(
    ids, positions
):
    from matplotlib import pyplot as plt
    from mudplot import render

    spec = create_spec(
        {"id": ids, "y": list(range(len(ids)))}, kind="scatter", x="id", y="y"
    )
    fig = render(spec)
    try:
        offsets = fig.axes[0].collections[0].get_offsets()
        assert list(offsets[:, 0]) == positions
        assert list(offsets[:, 1]) == list(range(len(ids)))
    finally:
        plt.close(fig)


@pytest.mark.parametrize("kind", ["line", "scatter", "hist"])
def test_native_groups_never_pool_boolean_and_numeric_identities(kind):
    columns = {"time": [1, 2], "n": [3, 4], "cohort": [True, 1]}
    with pytest.raises(TableError) as caught:
        create_spec(
            columns,
            kind=kind,
            x="time",
            y=None if kind == "hist" else "n",
            group="cohort",
        )
    assert caught.value.code == "ambiguous_group"
    assert caught.value.location == {"column": "cohort", "row": 2}
