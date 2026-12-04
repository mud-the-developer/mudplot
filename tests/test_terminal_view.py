"""Terminal output must depict the saved plot, not just describe its layers."""

import base64
import io
import json
import os
import subprocess
import sys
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
        samples.append(rows)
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
        return sum(" .:-=+*#%@".index(rows[y].ljust(width)[x]) for y in ys for x in xs)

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
    for key in ("TMUX", "STY", "ZELLIJ", "NO_COLOR"):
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


def test_multiplexer_uses_colour_blocks_not_an_image_and_plain_is_opt_in(
    tmp_path, direct, monkeypatch, capsys
):
    source = tmp_path / "figure.json"
    mp.save_spec(curve([0, 1]).spec, source)
    monkeypatch.setenv("TMUX", "active")
    code, data = terminal_run(monkeypatch, source, "auto")
    assert code == 0 and b"\x1b_G" not in data and b"\x1b[38;2;" in data
    assert "▀".encode() in data and data.endswith(b"\x1b[0m\n")
    assert terminal_run(monkeypatch, source, "kitty") == (1, b"")
    assert "direct terminal" in capsys.readouterr().err
    for selector, no_colour in [("text", ""), ("auto", "1")]:
        monkeypatch.setenv("NO_COLOR", no_colour)
        code, data = terminal_run(monkeypatch, source, selector)
        assert code == 0 and b"\x1b" not in data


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


def test_help_and_discovery_work_without_render_extras(tmp_path):
    env = {**os.environ, "PYTHONPATH": str(ROOT)}
    for args, expected in [
        (["view", "--help"], ["--mode", "kitty"]),
        (
            ["capabilities", "--section", "cli", "--name", "view_modes"],
            ['"text"', '"kitty"'],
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
