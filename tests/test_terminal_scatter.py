"""A terminal scatter preview shows observations, never inferred connections."""

import io
import re
import sys
from contextlib import contextmanager

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import mudplot as mp
import numpy as np
import pytest
from mudplot.__main__ import main
from mudplot._terminal_ink import figure_ink
from mudplot.spec import ComponentStyleSpec

_SGR = re.compile(r"\x1b\[(?:38;2;\d+;\d+;\d+|39)m")
_BRAILLE = re.compile(r"[\u2801-\u28ff]")


class _Terminal(io.StringIO):
    encoding = "utf-8"

    def isatty(self):
        return True


@pytest.fixture(autouse=True)
def narrow_terminal(monkeypatch):
    monkeypatch.setenv("VTE_CJK_WIDTH", "1")


def _body(art):
    return [
        re.split("[│┤]", row, maxsplit=1)[1]
        for row in art.splitlines()
        if "│" in row or "┤" in row
    ]


@contextmanager
def _native(plot):
    fig = plot.render()
    try:
        yield fig
    finally:
        plt.close(fig)


def _preview(fig, plot, *, colour=False):
    fig.canvas.draw()
    return figure_ink(fig, plot.spec, 48, 15, colour=colour, clean=str)


def test_saved_groups_use_exact_foreground_inks_and_distinct_keys_without_joins(
    tmp_path, monkeypatch
):
    plot = (
        mp.plot(
            {
                "t": [1, 1.001, 2, 3, 4, 5, 6, 7, 5, 8, 9, 5, 4],
                "v": [2, 2.001, 2, 2, 2, 2, 2, 2, 5, 8, 8, 5, None],
                "group": ["A"] * 9 + ["B"] * 4,
            }
        )
        .palette(colors=["#1256a0", "#cd6b35"])
        .scatter("t", "v", group="group", marker="s")
        .labels("Time (s)", "Voltage (V)")
        .xlim(0, 10)
        .ylim(0, 10)
    )
    source = tmp_path / "scatter.mplot.json"
    mp.save_spec(plot.spec, source)
    out = _Terminal()
    monkeypatch.setattr(sys, "stdout", out)
    monkeypatch.setenv("TERM", "xterm-256color")
    monkeypatch.setenv("COLORTERM", "truecolor")
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setenv("COLUMNS", "80")
    monkeypatch.setenv("LINES", "24")
    assert main(["view", str(source), "--mode", "braille"]) == 0

    art = out.getvalue()
    plain = _SGR.sub("", art)
    assert "\x1b" not in plain
    assert "x: Time (s) | y: Voltage (V)" in plain
    assert "Legend: \x1b[38;2;18;86;160m□ A\x1b[39m, " in art
    assert "\x1b[38;2;205;107;53m○ B\x1b[39m" in art
    body = _body(art)
    neutral = [row for row in body if _BRAILLE.search(row)]
    assert len(neutral) == 1 and "\x1b" not in neutral[0]
    assert ord(neutral[0].strip()) - 0x2800 in (1, 2, 4, 8, 16, 32, 64, 128)
    assert sum(row.count("□") for row in body) == 7
    assert sum(row.count("○") for row in body) == 2
    assert "\x1b[38;2;18;86;160m□" in "\n".join(body)
    assert "\x1b[38;2;205;107;53m○" in "\n".join(body)


def test_native_mask_and_overlap_use_only_actual_subcell_dots():
    plot = (
        mp.plot(
            {
                "x": [0, 3, 1, 0, 0.1, 8],
                "y": [10, 4, 2, 10, 9.9, 8],
                "group": ["A", "A", "A", "B", "B", "B"],
            }
        )
        .scatter("x", "y", group="group")
        .xlim(0, 10)
        .ylim(0, 10)
    )
    with _native(plot) as fig:
        # Unlike a NaN, a masked native point can have finite backing coordinates.
        fig.axes[0].collections[0].get_offsets()[1] = np.ma.masked
        art, _ = _preview(fig, plot)
    body = _body(art)
    assert body[0] == "⠑"  # upper-left and next-row right dots, not a marker shape
    assert "".join(body).replace(" ", "") == "⠑□○"


def test_mixed_scene_keeps_the_native_line_and_scatter_keys():
    plot = (
        mp.plot({"x": [0, 5, 10], "trend": [4.2] * 3, "points": [7, 4.2, 8]})
        .line("x", "trend", line_style="--", color="#aa3322", label="Trend")
        .scatter(
            "x",
            "points",
            color="#1122bb",
            label="Samples",
            native_style=ComponentStyleSpec(marker="^"),
        )
        .xlim(0, 10)
        .ylim(0, 10)
    )
    with _native(plot) as fig:
        fig.axes[0].lines[0].set_dashes([7, 7])
        art, keys = _preview(fig, plot, colour=True)
    assert set(keys.values()) == {
        "\x1b[38;2;170;51;34m○ Trend\x1b[39m",
        "\x1b[38;2;17;34;187m△ Samples\x1b[39m",
    }
    body = _body(art)
    assert sum(row.count("△") for row in body) >= 2
    strokes = [_SGR.sub("", row).rstrip() for row in body if _BRAILLE.search(row)]
    assert any(
        re.search(r"[\u2801-\u28ff] +[\u2801-\u28ff]", row) for row in strokes
    )  # retain the resolved native dash pattern


def test_log_scatter_clips_nonpositive_and_out_of_view_centres():
    plot = (
        mp.plot({"x": [-1, 0, 1, 10, 100, 1000], "y": [5] * 6})
        .scatter("x", "y", marker="s")
        .xlim(1, 100)
        .ylim(0, 10)
    )
    with _native(plot) as fig:
        fig.axes[0].set_xscale("log")
        art, _ = _preview(fig, plot)
    assert art.count("□") == 3
    assert "10^1" in art
    occupied = next(row for row in _body(art) if "□" in row)
    width = len(next(row.split("└")[1] for row in art.splitlines() if "└" in row))
    assert occupied[0] == occupied[width // 2] == occupied[-1] == "□"


@pytest.mark.parametrize(
    ("scatter", "fallback"),
    [
        ({"c": "value"}, None),
        ({"size": "value"}, None),
        ({"hue": "group"}, None),
        ({"alpha": 0.4}, None),
        ({"native_style": ComponentStyleSpec(face_color="none")}, None),
        ({"marker": "h"}, None),
        ({}, "grid"),
        ({}, "varying-size"),
        ({}, "zero-size"),
        ({}, "hidden-in-collision"),
    ],
)
def test_unrepresentable_scatter_uses_the_whole_native_scene(scatter, fallback):
    plot = mp.plot(
        {
            "x": [0, 2, 4],
            "y": [0, 3, 1],
            "value": [1, 5, 2],
            "group": ["A", "B", "B"],
            "subset": [None, 3, None],
        }
    )
    plot.scatter("x", "y", label="Samples", **scatter)
    if fallback == "hidden-in-collision":
        plot.scatter("x", "subset", label="Subset", marker="s", color="#4455aa")
    if fallback == "grid":
        plot.grid_style(show=True)
    with _native(plot) as fig:
        collection = fig.axes[0].collections[0]
        if fallback == "varying-size":
            collection.set_sizes([36, 16, 36])
        if fallback == "zero-size":
            collection.set_sizes([0])
        art, keys = _preview(fig, plot)
    assert keys == {}
    assert "└" not in art
    assert _BRAILLE.search(art)
