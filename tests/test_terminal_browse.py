"""Exercise the source CLI against real terminal input, output and window sizes."""

import json
import os
import re
import select
import signal
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from time import monotonic

import mudplot as mp
import pytest

termios = pytest.importorskip("termios")
pty = pytest.importorskip("pty")

ROOT = Path(__file__).resolve().parents[1]
TIMEOUT = 6
ENTER = b"\x1b[?1049h"
LEAVE = b"\x1b[?1049l"


def _figure(path, title):
    plot = (
        mp.plot({"x": [0, 1], "y": [1, 0]})
        .line("x", "y", color="#942d8a")
        .labels(x="Elapsed (ms)", y="Count", title=title)
    )
    mp.save_spec(plot.spec, path)
    return path


def _argv(paths, mode):
    mode_args = ["--mode", mode] if mode else []
    return [sys.executable, "-m", "mudplot", "view", "--browse", *mode_args, *paths]


def _env(*, term="xterm-kitty", no_color=False):
    env = {
        **os.environ,
        "TERM": term,
        "COLORTERM": "truecolor",
        "KITTY_WINDOW_ID": "1",
        "MPLBACKEND": "Agg",
        "PYTHONIOENCODING": "utf-8",
        # Neither of these describes the real PTY.
        "LINES": "91",
        "COLUMNS": "123",
    }
    for name in ("TMUX", "STY", "ZELLIJ", "NO_COLOR"):
        env.pop(name, None)
    if no_color:
        env["NO_COLOR"] = "1"
    return env


def _drain(fd):
    output = bytearray()
    while select.select([fd], [], [], 0)[0]:
        data = os.read(fd, 65536)
        if not data:
            break
        output.extend(data)
    return bytes(output)


class _Browser:
    def __init__(self, process, master, slave, original, rows, cols):
        self.process = process
        self.master = master
        self.slave = slave
        self.original = original
        self.rows = rows
        self.cols = cols
        self.pending = bytearray()

    def send(self, keys):
        os.write(self.master, keys)

    def resize(self, rows, cols):
        termios.tcsetwinsize(self.slave, (rows, cols))
        self.rows, self.cols = rows, cols

    def frame(self, *needles):
        end = f"\x1b[{self.rows};{self.cols}H".encode()
        deadline = monotonic() + TIMEOUT
        while monotonic() < deadline:
            pos = self.pending.find(end)
            if pos >= 0:
                cut = pos + len(end)
                frame = bytes(self.pending[:cut])
                del self.pending[:cut]
                if all(needle in frame for needle in needles):
                    return frame
            else:
                self._read(deadline)
        pytest.fail(f"No frame with {needles!r}; remaining output: {self.pending!r}")

    def _read(self, deadline):
        timeout = min(0.05, max(0, deadline - monotonic()))
        if select.select([self.master], [], [], timeout)[0]:
            self.pending.extend(os.read(self.master, 65536))

    def finish(self):
        deadline = monotonic() + TIMEOUT
        while self.process.poll() is None and monotonic() < deadline:
            self._read(deadline)
        assert self.process.returncode is not None, (
            f"Browser did not exit: {self.pending!r}"
        )
        self.pending.extend(_drain(self.master))
        assert termios.tcgetattr(self.slave) == self.original
        return self.process.returncode, bytes(self.pending)


@contextmanager
def _browse(paths, *, mode="text", rows=14, cols=70, no_color=False, controlling=False):
    argv = _argv(paths, mode)
    if controlling:
        # Acquire the slave after setsid(), then exec the same source CLI.
        attach = (
            "import fcntl, os, sys, termios;"
            "fcntl.ioctl(0, termios.TIOCSCTTY, 0);"
            "os.tcsetpgrp(0, os.getpgrp());"
            "os.execv(sys.argv[1], sys.argv[1:])"
        )
        argv = [sys.executable, "-c", attach, *argv]
    master, slave = pty.openpty()
    try:
        termios.tcsetwinsize(slave, (rows, cols))
        original = termios.tcgetattr(slave)
        with subprocess.Popen(
            argv,
            cwd=ROOT,
            env=_env(no_color=no_color),
            stdin=slave,
            stdout=slave,
            stderr=slave,
            start_new_session=True,
        ) as process:
            try:
                yield _Browser(process, master, slave, original, rows, cols)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait(timeout=TIMEOUT)
    finally:
        os.close(master)
        os.close(slave)


def _assert_no_colour_or_images(screen):
    assert not re.search(rb"\x1b\[[0-9;:]*m", screen)
    assert b"\x1b_G" not in screen


def test_browse_navigates_split_arrows_without_executing_control_payloads(tmp_path):
    first = _figure(tmp_path / "first.mplot.json", "First run")
    second = _figure(tmp_path / "second-\x1b[2J.mplot.json", "Second run")
    original = [path.read_bytes() for path in (first, second)]
    with _browse([first, second]) as browser:
        frame = browser.frame(b"[1/2] first.mplot.json", b"First run")
        assert ENTER in frame and b"q Quit" in frame
        assert b"x: Elapsed (ms)" in frame and b"y: Count" in frame
        _assert_no_colour_or_images(frame)
        assert not termios.tcgetattr(browser.slave)[3] & (termios.ECHO | termios.ICANON)

        # A q that is a CSI/OSC final or inside a control payload is not Quit.
        browser.send(b"\x1b[12q\x1b]title with q\x07\x1bPq payload\x1b\\")
        browser.send(b"\x1b[200~qn\x1b[201~\x1b[")
        browser.resize(12, 65)
        browser.frame(b"[1/2] first.mplot.json")
        browser.send(b"C")
        frame = browser.frame(b"[2/2] second-", b"Second run")
        assert b"second-\x1b" not in frame
        assert frame.count(b"\x1b[2J") == 1

        browser.send(b"\x1bO")
        browser.resize(13, 64)
        browser.frame(b"[2/2] second-")
        browser.send(b"D")
        browser.frame(b"[1/2] first.mplot.json")
        browser.send(b"n")
        browser.frame(b"[2/2] second-")
        browser.send(b"p")
        browser.frame(b"[1/2] first.mplot.json")
        browser.send(b"q")
        code, tail = browser.finish()
        assert code == 0 and LEAVE in tail

    assert [path.read_bytes() for path in (first, second)] == original
    assert set(tmp_path.iterdir()) == {first, second}


def test_browse_scrolls_wrapped_caption_and_reflows_at_pty_size(tmp_path):
    title = "CAPTION-START " + "word " * 47 + "CAPTION-TAIL"
    source = _figure(tmp_path / "long.mplot.json", title)
    with _browse([source], mode=None, rows=7, cols=35, no_color=True) as browser:
        frame = browser.frame(b"CAPTION-START")
        assert b"CAPTION-TAIL" not in frame
        assert not select.select([browser.master], [], [], 0.25)[0]
        _assert_no_colour_or_images(frame)
        browser.send(b"j" * 20)
        frame = browser.frame(b"CAPTION-TAIL")
        assert b"CAPTION-START" not in frame
        browser.send(b"\x1b[A" * 20)
        browser.frame(b"CAPTION-START")

        browser.resize(18, 76)
        frame = browser.frame(b"CAPTION-START", b"CAPTION-TAIL", b"q Quit")
        assert b"\x1b[18;1H" in frame
        assert b"\x1b[91;" not in frame
        _assert_no_colour_or_images(frame)
        browser.send(b"q")
        code, tail = browser.finish()
        assert code == 0 and LEAVE in tail


@pytest.mark.parametrize(
    "signum", [signal.SIGINT, signal.SIGTERM], ids=["ctrl-c", "term"]
)
def test_browse_restores_the_terminal_on_interrupt(tmp_path, signum):
    source = _figure(tmp_path / "only.mplot.json", "One figure")
    with _browse([source]) as browser:
        browser.frame(b"One figure")
        if signum == signal.SIGINT:
            browser.send(b"\x03")
        else:
            browser.process.send_signal(signum)
        code, tail = browser.finish()
        assert code != 0 and LEAVE in tail


@pytest.mark.skipif(not hasattr(termios, "TIOCSCTTY"), reason="needs a controlling PTY")
@pytest.mark.parametrize(
    ("key", "signum"), [(b"\x03", signal.SIGINT), (b"\x1a", signal.SIGTSTP)]
)
def test_browse_signals_from_foreground_terminal(tmp_path, key, signum):
    source = _figure(tmp_path / "only.mplot.json", "One figure")
    with _browse([source], controlling=True) as browser:
        browser.frame(b"One figure")
        # These keys must generate signals even while load or render is active.
        assert termios.tcgetattr(browser.slave)[3] & termios.ISIG
        browser.send(key)
        code, tail = browser.finish()
        assert code == 128 + signum and LEAVE in tail


@pytest.mark.parametrize(
    ("problem", "later", "message"),
    [
        ("json", False, b"invalid FigureSpec JSON"),
        ("json", True, b"invalid FigureSpec JSON"),
        ("size", True, b"size must contain two positive finite numbers"),
        ("fifo", True, b"expected a regular saved figure file"),
    ],
    ids=["first", "later", "invalid-size", "fifo"],
)
def test_browse_bad_figure_exits_with_diagnostic_on_restored_terminal(
    tmp_path, problem, later, message
):
    bad = tmp_path / "bad-\x1b[2J.mplot.json"
    if problem == "size":
        _figure(bad, "Bad size")
        data = json.loads(bad.read_text(encoding="utf-8"))
        data["size"] = [0, 3]
        bad.write_text(json.dumps(data), encoding="utf-8")
    elif problem == "fifo":
        os.mkfifo(bad)
    else:
        bad.write_text("not JSON", encoding="utf-8")
    paths = (
        [_figure(tmp_path / "good.mplot.json", "Good figure"), bad] if later else [bad]
    )
    with _browse(paths) as browser:
        if later:
            browser.frame(b"Good figure")
            browser.send(b"n")
        code, tail = browser.finish()
        assert code != 0
        note = b"note: [2/2] bad- " if later else b"note: [1/1] bad- "
        assert message in tail and note + b"[2J.mplot.json" in tail
        diagnostic = tail.split(LEAVE, 1)[-1]
        assert b"\x1b" not in diagnostic
        if later or ENTER in tail:
            assert LEAVE in tail and message in diagnostic


@pytest.mark.parametrize("reason", ["stdin", "stdout", "dumb", "kitty"])
def test_browse_refusal_does_not_write_terminal_controls(tmp_path, reason):
    source = _figure(tmp_path / "source.mplot.json", "Not opened")
    master, slave = pty.openpty()
    try:
        original = termios.tcgetattr(slave)
        result = subprocess.run(
            _argv([source], "kitty" if reason == "kitty" else "text"),
            cwd=ROOT,
            env=_env(term="dumb" if reason == "dumb" else "xterm-kitty"),
            stdin=subprocess.DEVNULL if reason == "stdin" else slave,
            stdout=subprocess.PIPE if reason == "stdout" else slave,
            stderr=subprocess.STDOUT,
            timeout=TIMEOUT,
            check=False,
        )
        output = result.stdout if reason == "stdout" else _drain(master)
        assert result.returncode != 0
        assert b"--browse" in output and b"\x1b" not in output
        assert termios.tcgetattr(slave) == original
    finally:
        os.close(master)
        os.close(slave)
