"""One command from a table to a finished paper figure."""

import json
import os
import subprocess
import sys
from pathlib import Path

import mudplot as mp
import pytest

BARS = """method,snr,gain,lo,hi,secret
Base,0,2.0,1.7,2.4,s1
Base,5,2.6,2.3,3.0,s2
Ours,0,4.4,4.1,4.8,s3
Ours,5,5.7,5.4,6.1,s4
"""
DAYS = "day,v,g\n2024-03-09,3,A\n2024-01-03,4,A\n\n2024-02-01,6,A\n"


@pytest.fixture
def create(tmp_path):
    (tmp_path / "bars.csv").write_text(BARS)
    (tmp_path / "days.csv").write_text(DAYS)

    def run(table, *options, status="ok"):
        (tmp_path / "out.mplot.json").unlink(missing_ok=True)
        done = subprocess.run(
            [
                sys.executable,
                "-m",
                "mudplot",
                "create",
                table,
                *options,
                "--json",
                "-o",
                "out.mplot.json",
            ],
            cwd=tmp_path,
            env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1])},
            capture_output=True,
            text=True,
        )
        result = json.loads(done.stdout)
        assert result["status"] == status, done.stdout + done.stderr
        if status != "ok":
            assert not (tmp_path / "out.mplot.json").exists()
            return result
        spec = mp.load_spec(tmp_path / "out.mplot.json")
        assert mp.validate(spec) == []
        return spec, result

    run.folder = tmp_path
    return run


ROLES = ["--x", "snr", "--y", "gain", "--group", "method"]
BOUNDS = ["--lower", "lo", "--upper", "hi"]


def test_grouped_bars_with_bounds_labels_and_highlight(create):
    options = ["--value-labels", ".1f dB", "--highlight", "Ours", "--legend"]
    spec, _ = create(
        "bars.csv", "--kind", "bar", *ROLES, *BOUNDS, *options, "outside top"
    )
    bars, ranges = spec.panels[0].layers
    assert (bars.value_labels, bars.label_format) == (True, ".1f dB")
    assert ranges.interval is not None and ranges.group == "method"
    assert spec.panels[0].legend.location == "outside top"
    assert set(spec.theme.series_styles) == {"Base", "Ours"}
    assert set(spec.data.columns) == {"snr", "gain", "method", "lo", "hi"}


def test_interval_direction_follows_the_category_column(create):
    spec, _ = create(
        "bars.csv", "--kind", "interval", "--x", "gain", "--y", "method", *BOUNDS
    )
    (layer,) = spec.panels[0].layers
    assert (layer.x, layer.y, layer.interval.orient) == ("method", "gain", "h")


def test_horizontal_bars_start_with_the_first_row(create):
    (create.folder / "rank.csv").write_text("m,v\nfirst,3\nsecond,\nthird,1\n")
    spec, _ = create("rank.csv", "--kind", "barh", "--x", "v", "--y", "m")
    assert spec.panels[0].y.limits == [2.5, -0.5]
    spec, _ = create("bars.csv", "--kind", "barh", "--x", "gain", "--y", "gain")
    assert spec.panels[0].y.limits is None  # numbers keep their direction


def test_facets_store_their_column_and_share_one_legend(create):
    spec, _ = create(
        *("bars.csv", "--kind", "line", "--x", "snr", "--y", "gain"),
        *("--group", "method", "--facet", "method", "--title", "All", *BOUNDS),
        *("--ylabel", "Gain (dB)"),
    )
    assert len(spec.panels) == 2 and spec.suptitle == "All"
    assert [panel.title for panel in spec.panels] == ["Base", "Ours"]
    assert [panel.y.label for panel in spec.panels] == ["Gain (dB)", ""]
    numbers, _ = create(
        *("bars.csv", "--kind", "line", "--x", "gain", "--y", "gain"),
        *("--facet", "snr"),
    )
    assert numbers.panels[0].title.startswith("snr = ")
    assert spec.shared_legend.location == "outside top"
    assert spec.size[0] > 3.5
    refused = create(
        *("bars.csv", "--kind", "barh", "--x", "gain", "--y", "method"),
        *("--facet", "snr"),
        status="invalid",
    )
    assert "--facet does not take barh" in refused["findings"][0]["message"]


def test_dates_are_pointed_out_and_become_an_axis_on_request(create):
    roles = ["--kind", "line", "--x", "day", "--y", "v"]
    spec, result = create("days.csv", *roles)
    assert result["notices"][0]["code"] == "iso-dates"
    assert spec.panels[0].x.temporal is None
    assert len(spec.data.columns["day"]) == 3  # the blank line is no row
    spec, result = create("days.csv", *roles, "--date")
    assert "notices" not in result
    assert spec.panels[0].x.temporal.timezone == "UTC"


def test_series_styles_come_from_a_file_that_is_checked(create):
    styles = create.folder / "looks.json"
    styles.write_text('{"Ours": {"color": "#D02020", "marker": "*"}}')
    roles = ["--kind", "line", *ROLES, "--series-styles", "looks.json"]
    spec, _ = create("bars.csv", *roles, "--layout-policy", "balanced")
    assert spec.theme.series_styles["Ours"].marker == "*"
    assert spec.layout_policy == "balanced"
    for text in ('{"Ours": {"colour": "red"}}', '{"Ours": {"color": "bleu"}}', "[1]"):
        styles.write_text(text)
        result = create("bars.csv", *roles, status="invalid")
        assert result["findings"][0]["code"] == "invalid-styles"


@pytest.mark.parametrize(
    "options, message",
    [
        (["--kind", "line", *ROLES, "--lower", "lo"], "--upper"),
        (["--kind", "scatter", *ROLES, *BOUNDS], "--lower/--upper apply to"),
        (["--kind", "bar", *ROLES, "--date"], "--date does not apply"),
        (["--kind", "bar", *ROLES, "--value-labels", "{}"], "--value-labels must be"),
        (["--kind", "bar", *ROLES, "--highlight", "Mine"], "--highlight must name"),
        (["--kind", "hist", "--x", "method"], "finite number"),
    ],
)
def test_refusals_say_what_to_change(create, options, message):
    result = create("bars.csv", *options, status="invalid")
    assert message in result["findings"][0]["message"]


def test_a_refusal_never_repeats_a_cell(create):
    rows = "".join(f"secret-{i},{i},{i}\n" for i in range(70))
    (create.folder / "many.csv").write_text("name,v,w\n" + rows)
    result = create(
        "many.csv", "--kind", "bar", "--x", "name", "--y", "v", status="invalid"
    )
    message = result["findings"][0]["message"]
    assert "64" in message and "secret" not in message


def test_the_output_may_not_replace_an_input(create):
    (create.folder / "looks.json").write_text("{}")
    done = subprocess.run(
        [
            sys.executable,
            "-m",
            "mudplot",
            "create",
            "bars.csv",
            "--kind",
            "line",
            *ROLES,
            "--series-styles",
            "looks.json",
            "-o",
            "looks.json",
            "--json",
        ],
        cwd=create.folder,
        env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1])},
        capture_output=True,
        text=True,
    )
    assert json.loads(done.stdout)["error"]["code"] == "output-is-input"
    assert (create.folder / "looks.json").read_text() == "{}"


def _table(tmp_path, columns):
    rows = [list(columns), *map(list, zip(*columns.values(), strict=True))]
    (tmp_path / "t.csv").write_text("\n".join(",".join(map(str, r)) for r in rows))
    return "t.csv"


def test_bounds_of_a_line_stand_at_their_estimates(create, tmp_path):
    table = _table(
        tmp_path, {"id": ["01", "03"], "v": [2, 4], "lo": [1, 3], "hi": [3, 5]}
    )
    options = ["--kind", "line", "--x", "id", "--y", "v"]
    spec, _ = create(table, *options, "--lower", "lo", "--upper", "hi")
    ax = mp.render(spec).axes[0]
    (container,) = ax.containers
    assert container.lines[0].get_linestyle() == "-"
    ranges = [s.tolist() for s in container.lines[2][0].get_segments()]
    assert ranges == [[[0, 1], [0, 3]], [[1, 3], [1, 5]]]
    assert [t.get_text() for t in ax.get_xticklabels()] == ["01", "03"]


def test_numbers_on_a_line_over_categories_are_written(create, tmp_path):
    table = _table(tmp_path, {"x": ["A", "B"], "y": [1, 2]})
    spec, _ = create(
        table, "--kind", "line", "--x", "x", "--y", "y", "--value-labels", ".1f"
    )
    assert [t.get_text() for t in mp.render(spec).axes[0].texts] == ["1.0", "2.0"]


def test_one_column_in_both_roles_keeps_vertical_bounds(create, tmp_path):
    table = _table(tmp_path, {"v": [1, 3], "lo": [0.5, 2], "hi": [2, 4]})
    options = ["--kind", "bar", "--x", "v", "--y", "v", "--lower", "lo"]
    spec, _ = create(table, *options, "--upper", "hi")
    assert spec.panels[0].layers[1].interval.orient == "v"


def test_facets_of_plain_observations_share_their_bins(create, tmp_path):
    table = _table(tmp_path, {"value": [1, 2, 2, 5, 6, 9], "site": list("aaabbb")})
    spec, _ = create(table, "--kind", "hist", "--x", "value", "--facet", "site")
    figure = mp.render(spec)
    edges = [{round(p.get_x(), 6) for p in ax.patches} for ax in figure.axes[:2]]
    assert edges[0] == edges[1] and len(edges[0]) > 1


def test_a_highlight_of_an_ambiguous_name_writes_nothing(create, tmp_path):
    (tmp_path / "t.json").write_text(
        json.dumps({"x": [1, 2], "y": [1, 2], "g": [1, "1"]})
    )
    options = ["--kind", "line", "--x", "x", "--y", "y", "--group", "g"]
    result = create("t.json", *options, "--highlight", "1", status="invalid")
    (finding,) = result["findings"]
    assert "text group" in finding["message"]


def test_bounds_do_not_reorder_a_line_that_comes_back(create, tmp_path):
    columns = {"id": ["A", "B", "A"], "v": [1, 2, 3], "lo": [0, 1, 2], "hi": [2, 3, 4]}
    options = ["--kind", "line", "--x", "id", "--y", "v"]
    spec, _ = create(
        _table(tmp_path, columns), *options, "--lower", "lo", "--upper", "hi"
    )
    ax = mp.render(spec).axes[0]
    assert ax.lines[-1].get_xydata().tolist() == [[0, 1], [1, 2], [0, 3]]
    (ranges,) = ax.containers[0].lines[2]
    assert sorted(s.tolist() for s in ranges.get_segments()) == [
        [[0, 0], [0, 2]],
        [[0, 2], [0, 4]],
        [[1, 1], [1, 3]],
    ]


def test_bounds_do_not_admit_two_categories_that_read_the_same(create, tmp_path):
    table = {"x": [1, "1"], "y": [2, 4], "lo": [1, 3], "hi": [3, 5]}
    (tmp_path / "t.json").write_text(json.dumps(table))
    options = ["--kind", "line", "--x", "x", "--y", "y"]
    for bounds in ([], ["--lower", "lo", "--upper", "hi"]):
        create("t.json", *options, *bounds, status="invalid")


def test_highlight_works_beside_a_group_without_a_readable_name(create, tmp_path):
    table = {"x": [1, 2] * 2, "y": [3, 4, 5, 6], "g": [" ", " ", "B", "B"]}
    (tmp_path / "t.json").write_text(json.dumps(table))
    options = ["--kind", "line", "--x", "x", "--y", "y", "--group", "g"]
    spec, _ = create("t.json", *options, "--highlight", "B")
    assert set(spec.theme.series_styles) == {" ", "B"}


def test_facets_of_a_line_with_bounds_are_read_one_by_one(create, tmp_path):
    columns = {"id": list("ABAB"), "s": list("uuvv"), "v": [1, 2, 3, 4]}
    table = _table(tmp_path, {**columns, "lo": [0, 1, 2, 3], "hi": [2, 3, 4, 5]})
    options = ["--kind", "line", "--x", "id", "--y", "v", "--facet", "s"]
    spec, _ = create(table, *options, "--lower", "lo", "--upper", "hi")
    for panel in spec.panels:
        (layer,) = panel.layers
        assert layer.interval.connect


def _drawn(spec):
    """Names and values along each line, and those of the error bars, per panel."""
    for ax in mp.render(spec).axes:
        names = [t.get_text() for t in ax.get_xticklabels()]
        lines = [line for line in ax.lines if len(line.get_xdata()) > 1]
        paths = [
            [(names[int(x)], y) for x, y in line.get_xydata() if y == y]
            for line in lines
            if line.get_linestyle() not in ("None", "")
        ]
        ends = [
            (names[int(low[0])], (low[1] + high[1]) / 2)
            for box in ax.containers
            for low, high in box.lines[2][0].get_segments()
        ]
        yield paths, sorted(ends)


def test_bounds_change_neither_the_path_nor_the_names_of_a_line(create, tmp_path):
    def figure(columns, *options):
        y = columns["v"]
        bounds = {"lo": [v - 0.5 for v in y], "hi": [v + 0.5 for v in y]}
        table = _table(tmp_path, {**columns, **bounds})
        options = ["--kind", "line", "--x", "x", "--y", "v", *options]
        return create(table, *options, "--lower", "lo", "--upper", "hi")[0]

    # A group without the middle category keeps its line across it.
    columns = {"x": list("ABCAC"), "g": list("uuuvv"), "v": [1, 2, 3, 4, 5]}
    ((paths, ends),) = _drawn(figure(columns, "--group", "g"))
    assert paths == [[("A", 1), ("B", 2), ("C", 3)], [("A", 4), ("C", 5)]]
    assert len(ends) == 5
    # Every panel lists the categories in the order of the table.
    columns = {"x": list("ABCB"), "s": list("uvuv"), "v": [1, 2, 3, 4]}
    panels = list(_drawn(figure(columns, "--facet", "s")))
    assert [ends for _, ends in panels] == [
        [("A", 1), ("C", 3)],
        [("B", 2), ("B", 4)],
    ]
    for (path,), ends in panels:
        assert sorted(path) == ends


def test_boolean_and_number_facets_keep_separate_category_walks(create, tmp_path):
    columns = {"x": list("ABCABC"), "s": [True, 1, True] + ["control"] * 3}
    columns.update(y=list(range(1, 7)), lo=list(range(6)), hi=list(range(2, 8)))
    (tmp_path / "t.json").write_text(json.dumps(columns))
    spec, _ = create(
        "t.json",
        "--kind",
        "line",
        "--x",
        "x",
        "--y",
        "y",
        "--facet",
        "s",
        "--lower",
        "lo",
        "--upper",
        "hi",
    )
    paths, _ = list(_drawn(spec))[-1]
    assert paths == [[("A", 4), ("B", 5), ("C", 6)]]


def test_equal_numbers_are_one_category_of_a_line(create, tmp_path):
    table = {"x": [1, "control", 1.0], "y": [1, 2, 3], "lo": [0, 1, 2], "hi": [2, 3, 4]}
    (tmp_path / "t.json").write_text(json.dumps(table))
    options = ["--kind", "line", "--x", "x", "--y", "y", "--lower", "lo"]
    spec, _ = create("t.json", *options, "--upper", "hi")
    ((path,), _) = next(_drawn(spec))
    assert [y for _, y in path] == [1, 2, 3]
