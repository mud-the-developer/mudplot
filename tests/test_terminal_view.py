"""Terminal output must depict the saved plot, not just describe its layers."""

import base64
import io
import json
import os
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import mudplot as mp
import pytest
from mudplot import actions as A
from mudplot.__main__ import main
from mudplot._editor import render_preview
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


def curve(y):
    return (
        mp.plot({"x": [0, 1], "y": y})
        .line("x", "y", color="#19234a", line_width=3)
        .xlim(0, 1)
        .ylim(0, 1)
        .labels(x="Step", y="Time (ms)", title="Run")
    )


def test_piped_preview_draws_the_direction_of_the_observations(
    tmp_path, capsys, monkeypatch
):
    monkeypatch.setenv("TERM", "xterm-kitty")  # a pipe still must not receive escapes
    monkeypatch.setenv("COLORTERM", "truecolor")
    monkeypatch.setenv("COLUMNS", "76")
    monkeypatch.setenv("LINES", "28")
    source = tmp_path / "source.mplot.json"
    old_figures = plt.get_fignums()
    samples = []
    for y in ([0, 1], [1, 0]):
        mp.save_spec(curve(y).spec, source)
        original = source.read_bytes()
        assert main(["view", str(source)]) == 0
        out = capsys.readouterr().out
        header, *rows = out.splitlines()
        assert "Run" in header and "x: Step" in header and "y: Time (ms)" in header
        assert "\x1b" not in out and all(len(row) < 76 for row in rows)
        samples.append(
            [
                line.split(part, 1)[1]
                for line in rows
                for part in ("│", "┤")
                if part in line
            ]
        )
        assert source.read_bytes() == original
    assert list(tmp_path.iterdir()) == [source] and plt.get_fignums() == old_figures
    # Fixed limits and labels: the changing ink in the plot interior must move
    # from top-right/bottom-left to top-left/bottom-right, not just change a title.
    a, b = samples
    width = max(map(len, a + b))
    height = len(a)
    assert height == len(b)
    left = range(width // 4, width // 2)
    right = range(width // 2, width * 3 // 4)

    def ink(rows, xs, ys):
        return sum(
            (ord(c) - 0x2800).bit_count()
            for y in ys
            for x in xs
            if "\u2800" <= (c := rows[y].ljust(width)[x]) <= "\u28ff"
        )

    top = range(height // 5, height // 2)
    bottom = range(height // 2, height * 4 // 5)
    assert ink(a, right, top) > ink(b, right, top)
    assert ink(a, left, bottom) > ink(b, left, bottom)


class Terminal(io.TextIOWrapper):
    def isatty(self):
        return True


def terminal_run(monkeypatch, source, mode, *, encoding="utf-8"):
    buf = io.BytesIO()
    tty = Terminal(buf, encoding=encoding)
    with monkeypatch.context() as patch:
        patch.setattr(sys, "stdout", tty)
        code = main(["view", str(source), "--mode", mode])
        tty.flush()
        return code, buf.getvalue()


@pytest.fixture
def direct(monkeypatch):
    for key in ("TMUX", "STY", "ZELLIJ", "NO_COLOR", "VTE_CJK_WIDTH"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("TERM", "xterm-kitty")
    monkeypatch.setenv("COLORTERM", "truecolor")
    monkeypatch.setenv("COLUMNS", "80")
    monkeypatch.setenv("LINES", "24")


def test_kitty_chunks_reconstruct_the_bounded_native_preview(
    tmp_path, monkeypatch, direct
):
    plot = curve([0, 1]).size(8, 4).dispatch(A.SetDpi(400))
    source = tmp_path / "figure.json"
    mp.save_spec(plot.spec, source)
    original = source.read_bytes()
    code, data = terminal_run(monkeypatch, source, "auto")
    assert code == 0
    header, packets = data.split(b"\x1b_G", 1)
    assert b"Time (ms)" in header
    chunks = packets.removesuffix(b"\n").split(b"\x1b_G")
    assert all(chunk.endswith(b"\x1b\\") for chunk in chunks)
    parts = [chunk[:-2].split(b";", 1) for chunk in chunks]
    assert len(parts) > 1 and b"a=T,f=100,q=2" in parts[0][0]
    assert all(len(payload) <= 4096 for _, payload in parts)
    assert all(header.endswith(b"m=1") for header, _ in parts[:-1])
    assert parts[-1][0].endswith(b"m=0")
    png = base64.b64decode(b"".join(payload for _, payload in parts), validate=True)
    reference, _ = render_preview(plot.spec)
    with Image.open(io.BytesIO(png)) as shown, Image.open(io.BytesIO(reference)) as ref:
        assert shown.size == ref.size == (2000, 1000)
        assert shown.convert("RGB").tobytes() == ref.convert("RGB").tobytes()
    assert source.read_bytes() == original


def test_multiplexer_uses_foreground_text_not_an_image_and_plain_is_opt_in(
    tmp_path, direct, monkeypatch, capsys
):
    source = tmp_path / "figure.json"
    mp.save_spec(curve([0, 1]).spec, source)
    monkeypatch.setenv("TMUX", "active")
    code, data = terminal_run(monkeypatch, source, "auto")
    assert code == 0 and b"\x1b_G" not in data and b"\x1b[38;2;25;35;74m" in data
    assert b"48;" not in data and any("\u2800" < c <= "\u28ff" for c in data.decode())
    assert terminal_run(monkeypatch, source, "kitty") == (1, b"")
    assert "direct terminal" in capsys.readouterr().err
    for selector, no_colour in [("text", ""), ("auto", "1"), ("braille", "1")]:
        monkeypatch.setenv("NO_COLOR", no_colour)
        code, data = terminal_run(monkeypatch, source, selector)
        assert code == 0 and b"\x1b" not in data


def test_gallery_curve_colours_shapes_end_labels_and_plain_geometry(
    direct, monkeypatch
):
    source = ROOT / "docs/images/plots/line.mplot.json"
    before = source.read_bytes()
    code, data = terminal_run(monkeypatch, source, "braille")
    assert code == 0
    coloured = data.decode()
    # Reject *every* terminal control other than a source foreground or its reset.
    inks = json.loads(before)["theme"]["palette"]["colors"][:2]
    colours = [";".join(map(str, bytes.fromhex(ink[1:]))) for ink in inks]
    allowed = "|".join(colours)
    plain = re.sub(rf"\x1b\[(?:38;2;(?:{allowed})|39)m", "", coloured)
    assert "\x1b" not in plain
    legend = next(line for line in coloured.splitlines() if line.startswith("Legend"))
    for key, name, rgb in zip("○□", ("sin", "cos"), colours, strict=True):
        assert f"\x1b[38;2;{rgb}m{key} {name}\x1b[39m" in legend
        marks = [
            (x, y)
            for y, row in enumerate(plain.splitlines())
            if "│" in row or "┤" in row
            for x, char in enumerate(row)
            if char == key
        ]
        assert 2 <= len(marks) <= 5
        assert min(marks)[1] == max(marks)[1]  # first and last after a full period
        if name == "sin":
            tick = plain.splitlines()[min(marks)[1]].split("┤", 1)[0]
            assert float(tick) == 0
        assert any(
            line.endswith(f"\x1b[38;2;{rgb}m{name}\x1b[39m")
            for line in coloured.splitlines()
        )
    assert terminal_run(monkeypatch, source, "text") == (0, plain.encode())
    monkeypatch.setenv("NO_COLOR", "1")
    assert terminal_run(monkeypatch, source, "auto") == (0, plain.encode())
    monkeypatch.setenv("VTE_CJK_WIDTH", "2")
    code, wide = terminal_run(monkeypatch, source, "text")
    assert code == 0 and "◦ sin, ▫ cos" in wide.decode()
    assert wide.decode().count("◦") == plain.count("○")
    assert wide.decode().count("▫") == plain.count("□")
    assert source.read_bytes() == before


def test_same_legend_text_keeps_both_series_keys_and_never_labels_a_crossing(
    tmp_path, direct, monkeypatch
):
    plot = (
        mp.plot({"x": [0, 1, 2], "a": [0, 2, 1], "b": [2, 0, 1]})
        .line("x", "a", color="red", label="Run")
        .line("x", "b", color="blue", label="Run")
    )
    source = tmp_path / "duplicates.json"
    mp.save_spec(plot.spec, source)
    code, data = terminal_run(monkeypatch, source, "braille")
    assert code == 0
    out = data.decode()
    assert "\x1b[38;2;255;0;0m○ Run\x1b[39m" in out
    assert "\x1b[38;2;0;0;255m□ Run\x1b[39m" in out
    assert out.count("Run") == 2


def test_steps_put_markers_on_observations_not_corners_and_leave_gaps(
    tmp_path, direct, monkeypatch
):
    plot = (
        mp.plot({"x": [0, 1, 2, 3, 4], "y": [1, 4, None, 2, 3]})
        .line("x", "y", marker="s", drawstyle="steps-post")
        .xlim(0, 4)
        .ylim(0, 5)
    )
    source = tmp_path / "steps.json"
    mp.save_spec(plot.spec, source)
    code, data = terminal_run(monkeypatch, source, "text")
    assert code == 0
    rows = data.decode().splitlines()
    width = len(next(row.split("└", 1)[1] for row in rows if "└" in row))
    plot_rows = [
        re.split("[│┤]", row, maxsplit=1)[1].ljust(width)
        for row in rows
        if "│" in row or "┤" in row
    ]
    points = [
        (x, y) for y, row in enumerate(plot_rows) for x, c in enumerate(row) if c == "□"
    ]
    assert len(points) == 4
    for xv, yv in ((0, 1), (1, 4), (3, 2), (4, 3)):
        assert any(
            abs(x - xv / 4 * (width - 1)) < 1
            and abs(y - (1 - yv / 5) * (len(plot_rows) - 1)) < 1
            for x, y in points
        )
    assert all(not row[width // 2 - 1 : width // 2 + 2].strip() for row in plot_rows)


def test_log_ticks_and_axis_offsets_are_not_misrepresented(
    tmp_path, direct, monkeypatch
):
    spec = (
        mp.plot({"x": [1_000_000, 1_000_001, 1_000_002], "y": [1, 10, 100]})
        .line("x", "y")
        .spec.to_dict()
    )
    spec["panels"][0]["y"]["scale"] = "log"
    source = tmp_path / "log-offset.json"
    source.write_text(json.dumps(spec), encoding="utf-8")
    code, data = terminal_run(monkeypatch, source, "text")
    assert code == 0
    out = data.decode()
    assert "10^2" in out and "x offset: +1e6" in out
    assert "$" not in out and "\\" not in out


@pytest.mark.parametrize(
    ("x", "power", "mathtext", "ticks", "note", "mode"),
    [
        ([0, 2e6, 4e6], 6, False, "0 2 4", "ticks: label * 1e6", "text"),
        ([0, 2e-6, 4e-6], -6, False, "0 2 4", "ticks: label * 1e-6", "text"),
        ([0, 2e-6, 4e-6], -6, True, "0 2 4", "ticks: label * 10^-6", "braille"),
        (
            [1e9, 1e9 + 2e3, 1e9 + 4e3],
            3,
            False,
            "0 2 4",
            "ticks: label * 1e3 + 1e9",
            "text",
        ),
        (
            [-1e9 - 4e3, -1e9 - 2e3, -1e9],
            3,
            True,
            "-4 -2 0",
            "ticks: label * 10^3 - 10^9",
            "braille",
        ),
        (
            [-1e6 - 4, -1e6 - 2, -1e6],
            None,
            False,
            "-4 -2 0",
            "offset: -1e6",
            "text",
        ),
    ],
)
def test_terminal_tick_labels_show_how_to_recover_coordinates(
    tmp_path, direct, monkeypatch, x, power, mathtext, ticks, note, mode
):
    plot = (
        mp.plot({"x": x, "y": [0, 1, 0]})
        .line("x", "y")
        .xlim(x[0], x[-1])
        .ticks(
            "x",
            {
                "locator": {"kind": "fixed", "values": x},
                "formatter": {
                    "kind": "scalar",
                    "scientific": power is not None,
                    "powerlimits": [power, power] if power is not None else [-5, 6],
                    "mathtext": mathtext,
                },
            },
        )
    )
    source = tmp_path / "scaled.json"
    mp.save_spec(plot.spec, source)
    code, data = terminal_run(monkeypatch, source, mode)
    assert code == 0
    rows = data.decode().replace("\u2212", "-").splitlines()
    assert rows[-1].replace(" - 1 x 10^", " - 10^") == f"x {note}"
    assert " ".join(rows[-2].split()) == ticks


def test_engineering_prefixes_are_already_applied_to_terminal_ticks(
    tmp_path, direct, monkeypatch
):
    x = [0, 1500, 3000]
    plot = (
        mp.plot({"x": x, "y": [0, 1, 0]})
        .line("x", "y")
        .xlim(0, 3000)
        .ticks(
            "x",
            {
                "locator": {"kind": "fixed", "values": x},
                "formatter": {"kind": "engineering", "unit": "V", "precision": 1},
            },
        )
    )
    source = tmp_path / "engineering.json"
    mp.save_spec(plot.spec, source)
    code, data = terminal_run(monkeypatch, source, "text")
    assert code == 0
    assert " ".join(data.decode().splitlines()[-1].split()) == "0.0 V 1.5 kV 3.0 kV"


def test_concise_date_context_stays_with_terminal_ticks(tmp_path, direct, monkeypatch):
    raw = ["2025-02-03T10:00:00Z", "2025-02-03T11:00:00Z", "2025-02-03T12:00:00Z"]
    values = mp.temporal_coordinates(raw, timezone="UTC")
    plot = (
        mp.plot({"t": raw, "y": [0, 1, 0]})
        .line("t", "y")
        .date_axis("x", timezone="UTC")
        .xlim(values[0], values[-1])
        .ticks(
            "x",
            {
                "locator": {"kind": "fixed", "values": values},
                "formatter": {"kind": "concise_date"},
            },
        )
    )
    source = tmp_path / "date.json"
    mp.save_spec(plot.spec, source)
    code, data = terminal_run(monkeypatch, source, "text")
    assert code == 0
    rows = data.decode().splitlines()
    assert date(2025, 2, 3).strftime("%Y-%b-%d") in rows[-1]
    assert " ".join(rows[-2].split()) == "10:00 11:00 12:00"


def test_custom_formatter_context_is_not_interpreted_as_a_multiplier(direct):
    from matplotlib.ticker import FixedFormatter
    from mudplot._terminal_view import _reader

    plot = curve([0, 1])
    fig = plot.render()
    try:
        ax = fig.axes[0]
        ax.set_xticks([0, 1])
        formatter = FixedFormatter(["Start", "End"])
        formatter.set_offset_string("1e6")
        ax.xaxis.set_major_formatter(formatter)
        rows = _reader(fig, plot.spec, "text", ())(72, 20)
        assert "1e6" in rows[-1] and "label *" not in rows[-1]
        assert " ".join(rows[-2].split()) == "Start End"
    finally:
        plt.close(fig)


def test_captions_keep_group_identity_units_and_an_ascii_terminal_safe(
    tmp_path, monkeypatch, direct
):
    p = (
        mp.plot({"x": [0, 1, 0, 1], "y": [2, 3, 4, 5], "g": ["01"] * 2 + ["02"] * 2})
        .line("x", "y", group="g")
        .labels(title="Run\nA", y="Time (µs)")
        .suptitle("Dose\u202eresponse")
        .legend(title="Method")
    )
    source = tmp_path / "labels.json"
    mp.save_spec(p.spec, source)
    code, data = terminal_run(monkeypatch, source, "text", encoding="ascii")
    assert code == 0 and b"Figure: Dose response" in data
    assert b"Run A" in data and b"Time (\\xb5s)" in data
    assert b"Legend (Method): 01, 02" in data
    assert all(c == 10 or 32 <= c < 127 for c in data)


def test_each_panel_has_its_own_captions_and_only_visible_legend_entries(
    tmp_path, capsys
):
    plot = (
        mp.plot({"x": [0, 1], "y": [3, 5]})
        .layout(1, 2)
        .line("x", "y", label="Measured", panel=0)
        .line("x", "y", label="Hidden label", panel=1)
        .labels(title="Forward", y="Speed (m/s)", panel=0)
        .labels(title="Reverse", y="Time (s)", panel=1)
        .title_position([0.5, 0.9], panel=1)
        .legend(show=False, panel=1)
    )
    source = tmp_path / "panels.json"
    mp.save_spec(plot.spec, source)
    assert main(["view", str(source), "--mode", "text"]) == 0
    display = capsys.readouterr().out
    first, second = display.split("Panel 2:")
    assert "Panel 1: Forward" in first and "Speed (m/s)" in first
    assert "Legend: Measured" in first
    assert "Reverse" in second and "Time (s)" in second
    assert "Hidden label" not in display
    assert any("\u2800" < c <= "\u28ff" for c in display)


def test_pipe_refuses_forced_graphics_and_invalid_spec_has_no_partial_output(
    tmp_path, capsys
):
    source = tmp_path / "invalid.json"
    source.write_text('{"size":[0,0]}', encoding="utf-8")
    for mode, hint in (("kitty", "direct terminal"), ("text", "size")):
        assert main(["view", str(source), "--mode", mode]) == 1
        capture = capsys.readouterr()
        assert capture.out == "" and hint in capture.err
    assert source.read_text(encoding="utf-8") == '{"size":[0,0]}'


@pytest.mark.parametrize(
    "limits",
    [["--width", "34"], ["--height", "11"], ["--width", "34", "--height", "11"]],
)
def test_fixed_snapshot_does_not_depend_on_the_originating_terminal(
    tmp_path, capsys, monkeypatch, limits
):
    source = tmp_path / "fixed.mplot.json"
    mp.save_spec(curve([0, 1]).spec, source)
    original = source.read_bytes()
    results = []
    for cols, rows, wide in [("22", "6", "2"), ("210", "80", "1")]:
        monkeypatch.setenv("COLUMNS", cols)
        monkeypatch.setenv("LINES", rows)
        monkeypatch.setenv("VTE_CJK_WIDTH", wide)
        assert main(["view", str(source), *limits]) == 0
        results.append(capsys.readouterr().out)
    assert results[0] == results[1] and "\x1b" not in results[0]
    lines = results[0].splitlines()
    if "--width" in limits:
        assert all(len(line) <= 34 for line in lines)
        assert "Time (ms)" in "".join(lines)
    if "--height" in limits:
        start = next(i for i, line in enumerate(lines) if "│" in line or "┤" in line)
        assert 4 <= len(lines) - start <= 11
    assert source.read_bytes() == original


def test_long_coloured_legend_wraps_without_losing_its_ink_or_text(
    tmp_path, monkeypatch, direct
):
    label = "Reference-" * 7
    plot = (
        mp.plot({"x": [0, 1], "y": [1, 2]})
        .line("x", "y", label=label, color="red")
        .size(10, 5)
    )
    source = tmp_path / "long-label.json"
    mp.save_spec(plot.spec, source)
    buf = io.BytesIO()
    tty = Terminal(buf, encoding="utf-8")
    with monkeypatch.context() as patch:
        patch.setattr(sys, "stdout", tty)
        assert main(["view", str(source), "--mode", "braille", "--width", "36"]) == 0
        tty.flush()
    lines = buf.getvalue().decode().splitlines()
    plain = [re.sub(r"\x1b\[[0-9;]*m", "", line) for line in lines]
    assert label in "".join(plain) and all(len(line) <= 36 for line in plain)
    colour, reset = "\x1b[38;2;255;0;0m", "\x1b[39m"
    legend = next(i for i, line in enumerate(plain) if "Legend:" in line)
    assert lines[legend].endswith(reset) and lines[legend + 1].startswith(colour)


@pytest.mark.parametrize(
    "args,hint",
    [
        (["a", "b"], "--browse"),
        (["a", "--width", "19"], "20..240"),
        (["a", "--height", "101"], "5..100"),
        (["--browse", "a", "--height", "10"], "--browse uses"),
        (["--browse", "a", "--mode", "kitty"], "--browse uses"),
    ],
)
def test_invalid_view_options_fail_before_opening_a_file(capsys, args, hint):
    with pytest.raises(SystemExit) as exc:
        main(["view", *args])
    captured = capsys.readouterr()
    assert exc.value.code == 2 and captured.out == "" and hint in captured.err


def test_help_and_discovery_work_without_render_extras(tmp_path):
    env = {**os.environ, "PYTHONPATH": str(ROOT)}
    for args, expected in [
        (
            ["view", "--help"],
            ["--browse", "--width", "--height", "--mode", "braille", "kitty"],
        ),
        (
            ["capabilities", "--section", "cli", "--name", "view_options"],
            ['"browse"', '"posix"', '"width"', '"height"', '"plot rows"'],
        ),
        (
            ["capabilities", "--section", "cli", "--name", "view_modes"],
            ['"text"', '"braille"', '"kitty"'],
        ),
    ]:
        proc = subprocess.run(
            [sys.executable, "-S", "-m", "mudplot", *args],
            cwd=tmp_path,
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
        )
        assert proc.returncode == 0, proc.stderr
        assert all(token in proc.stdout for token in expected)


def test_unrelated_commands_still_start_without_importing_view_effects(tmp_path):
    probe = """\
import sys
from mudplot.__main__ import main
assert main(["validate", "figure.json"]) == 0
assert main(["validate", "figure.json", "--json"]) == 0
assert not {"mudplot._terminal_view", "numpy", "matplotlib", "PIL"} & sys.modules.keys()
"""
    (tmp_path / "figure.json").write_text("{}", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "-S", "-c", probe],
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": str(ROOT)},
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 0, result.stderr
    message, report = result.stdout.splitlines()
    assert message == "OK: no issues found" and json.loads(report)["status"] == "ok"
