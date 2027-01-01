"""Whatever validates can be drawn, and failures name the field."""

import json
import os
import subprocess
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import mudplot as mp
import numpy as np
import pytest

XY = {"x": [1, 2, 3], "y": [1, 3, 2], "g": ["a", "b", "a"]}


def _issues(plot):
    return "\n".join(mp.validate(plot.spec))


@pytest.mark.parametrize(
    "style, message",
    [
        ({"color": "bleu"}, "color 'bleu' is not a colour name"),
        ({"marker": "zz"}, "marker 'zz' is not a marker"),
        ({"line_style": "zz"}, "line_style 'zz' is not a line style"),
    ],
)
def test_names_that_cannot_be_drawn_are_invalid(style, message):
    assert message in _issues(mp.plot(XY).line("x", "y", **style))


@pytest.mark.parametrize(
    "style",
    [
        {"color": "C3"},
        {"color": "tab:blue"},
        {"color": "rebeccapurple"},
        {"color": "#0af"},
        {"color": "0.5"},
        {"marker": "$\\alpha$"},
        {"line_style": "dashdot"},
        {"line_style": ""},
    ],
)
def test_every_name_that_matplotlib_accepts_stays_valid(style):
    plot = mp.plot(XY).line("x", "y", **style)
    assert mp.validate(plot.spec) == []
    plot.render()


def test_journal_palette_and_text_in_a_number_column():
    assert "unknown journal 'natrue'" in _issues(
        mp.plot(XY).line("x", "y").journal("natrue")
    )
    bad = {**XY, "y": ["bad", 2, 3]}
    assert "column 'y' must hold numbers" in _issues(mp.plot(bad).scatter("x", "y"))
    dates = {"x": [1, 2], "y": ["2024-01-01", "2024-02-01"]}
    plot = mp.plot(dates).line("x", "y").date_axis("y", timezone="UTC")
    assert mp.validate(plot.spec) == []


def test_columns_of_unequal_length_are_reported_not_raised():
    plot = mp.plot(XY).bar("x", "y", geometry={})
    spec = mp.Plot.from_json(plot.to_json()).spec
    spec.data.columns["y"] = [1]
    assert any("mismatched lengths" in issue for issue in mp.validate(spec))


@pytest.mark.parametrize("levels", [-1, [3, 1], [1]])
def test_contour_levels_are_checked(levels):
    plot = mp.plot({}).matrix("z", [[1, 2], [3, 4]]).contour("z", levels=levels)
    valid = levels == [1]  # one named line is a contour plot
    assert ("levels must be" in _issues(plot)) is not valid


def test_the_smallest_documented_hexbin_grid_draws():
    mp.plot({"x": [1, 2, 3], "y": [1, 2, 3]}).hexbin("x", "y", gridsize=1).render()


def test_numpy_scalars_and_arrays_in_arguments_are_saved_as_numbers(tmp_path):
    x = np.arange(4)
    plot = (
        mp.plot({"x": x, "y": x**2})
        .line("x", "y", line_width=np.float32(1.5))
        .xlim(x.min(), x.max())
        .hline(np.int64(4))
        .size(np.int64(4), np.float64(3))
        .barplot("x", "y", order=list(np.unique(x)), panel=1)
    )
    mp.save_spec(plot.spec, tmp_path / "np.mplot.json")
    assert mp.load_spec(tmp_path / "np.mplot.json") == plot.spec
    assert mp.apply(json.loads(json.dumps(plot.action_log))) == plot.spec


def _cli(*args, cwd):
    return subprocess.run(
        [sys.executable, "-m", "mudplot", *args],
        cwd=cwd,
        env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1])},
        capture_output=True,
        text=True,
    )


def test_every_command_reports_an_invalid_figure_the_same_way(tmp_path):
    plot = mp.plot(XY).line("x", "y")
    text = plot.to_json().replace('"x": "x"', '"x": "gone"')
    (tmp_path / "bad.json").write_text(text)
    checked = _cli("validate", "bad.json", "--json", cwd=tmp_path)
    drawn = _cli("render", "bad.json", "out.png", "--json", cwd=tmp_path)
    assert checked.returncode == drawn.returncode == 1
    first, second = json.loads(checked.stdout), json.loads(drawn.stdout)
    assert second["status"] == "invalid" and not drawn.stderr
    assert first["findings"] == second["findings"]
    assert not (tmp_path / "out.png").exists()


@pytest.mark.parametrize(
    "action",
    [
        {"type": "SetAxisLabel", "axis": "y2", "text": "T"},
        {"type": "SetAxisLabel", "axis": "legend", "text": "T"},
        {"type": "SetAxisLabel", "text": "T"},
        {"type": "SetData", "columns": [1]},
        {"type": "SetEncoding", "params": {"redundant_encoding": "no"}},
        {"type": "UpdateLayer", "layer_index": 4, "params": {"color": "red"}},
        {"type": "UpdateLayer", "layer_index": 0, "params": {"type": "bar"}},
        {"type": "UpdateLayer", "layer_index": 0, "params": {"colour": "red"}},
    ],
)
def test_wrong_actions_name_their_position_and_write_nothing(action, tmp_path):
    mp.save_spec(mp.plot(XY).line("x", "y").spec, tmp_path / "ok.mplot.json")
    good = {"type": "SetTitle", "text": "T"}
    (tmp_path / "edits.json").write_text(json.dumps([good, action]))
    done = _cli(
        "apply", "ok.mplot.json", "edits.json", "-o", "new.json", "--json", cwd=tmp_path
    )
    (finding,) = json.loads(done.stdout)["findings"]
    assert done.returncode == 1 and finding["location"]["action_index"] == 1
    assert not (tmp_path / "new.json").exists()


def test_horizontal_bands_may_span_dates():
    days = ["2024-01-01T00:00:00Z", "2024-01-03T00:00:00Z"]
    data = {"row": [0, 1], "start": days, "end": ["2024-02-01T00:00:00Z"] * 2}
    plot = mp.plot(data).date_axis("x", timezone="UTC")
    plot.band("row", "start", "end", orient="h")
    assert mp.validate(plot.spec) == []
    plot.render()


def test_a_matrix_contour_may_have_many_levels():
    grid = [[float(i * j) for i in range(4)] for j in range(4)]
    plot = mp.plot().matrix("z", grid).contourf("z", levels=600, colorbar=False)
    assert mp.validate(plot.spec) == []
