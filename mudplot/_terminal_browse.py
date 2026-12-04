"""Browse saved figures in a POSIX terminal without writing any preview files."""

from __future__ import annotations

import errno
import os
import select
import signal
import stat
import sys
from contextlib import ExitStack, contextmanager
from itertools import chain
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable, Generator, Iterator

_ESC = 0x1B
_ARROWS = {ord("A"): "k", ord("B"): "j", ord("C"): "n", ord("D"): "p"}
_PASTE_END = b"\x1b[201~"
_HELP = "q Quit  n/p or Right/Left Page  j/k or Down/Up Scroll  Ctrl-Z Exit"
_SHORT_HELP = "q Quit  n/p Page  j/k Scroll"


def _input(fd: int) -> Iterator[int | None]:
    while True:
        if not select.select([fd], [], [], 0.1)[0]:
            yield None  # Poll the actual TTY size even when no keys are pressed.
            continue
        data = os.read(fd, 128)
        if not data:
            return
        yield from data


def _keys(fd: int) -> Iterator[str]:
    state = ""
    params = bytearray()
    past_end = 0
    mouse_bytes = 0
    string_escape = osc = False
    for code in _input(fd):
        if code is None:
            yield ""
        elif code == 3:  # Detached PTYs cannot deliver a terminal-generated SIGINT.
            raise SystemExit(128 + signal.SIGINT)
        elif code == 0x1A and not state:  # Ctrl-Z exits rather than suspends.
            raise SystemExit(128 + signal.SIGTSTP)
        elif state == "paste":
            if code == _PASTE_END[past_end]:
                past_end += 1
                if past_end == len(_PASTE_END):
                    state = ""
            else:
                past_end = int(code == _ESC)
        elif state == "mouse":
            mouse_bytes -= 1
            if not mouse_bytes:
                state = ""
        elif code in (0x18, 0x1A):  # ANSI cancel and substitute
            state = ""
        elif state == "string":
            if (string_escape and code == ord("\\")) or (osc and code == 7):
                state = ""
            string_escape = code == _ESC
        elif code == _ESC:
            state = "escape"
        elif state == "escape":
            if code in b"[O":  # CSI and application-mode (SS3) arrows
                state = "csi" if code == ord("[") else "ss3"
                params.clear()
            elif code in b"]PX^_":  # OSC, DCS, SOS, PM and APC control strings
                state = "string"
                string_escape = False
                osc = code == ord("]")
            elif code == ord("N"):  # SS2 shifts the next character.
                state = "shift"
            elif not 0x20 <= code <= 0x2F:
                state = ""
            else:
                state = "intermediate"
        elif state in ("csi", "ss3"):
            if 0x20 <= code <= 0x3F:
                if len(params) < 4:
                    params.append(code)
            elif 0x40 <= code <= 0x7E:
                csi = state == "csi"
                state = ""
                if csi and code == ord("~") and params == b"200":
                    state, past_end = "paste", 0
                elif csi and code == ord("M") and not params:
                    state, mouse_bytes = "mouse", 3  # Classic X10 mouse report
                elif code in _ARROWS and all(p in b"0123456789;" for p in params):
                    yield _ARROWS[code]
        elif state == "intermediate":
            if 0x30 <= code <= 0x7E:
                state = ""
        elif state == "shift":
            state = ""
        elif code in b"npjkq":
            yield chr(code)


def _write(text: str) -> None:
    sys.stdout.write(text)
    sys.stdout.flush()


def _exit_on_signal(signum: int, _frame) -> None:
    raise SystemExit(128 + signum)


@contextmanager
def _screen(fd: int) -> Generator[None]:
    import termios

    try:
        foreground_group = os.tcgetpgrp(fd)
    except OSError as exc:
        if exc.errno != errno.ENOTTY:
            raise
        controlling = False
    else:
        if foreground_group != os.getpgrp():
            raise RuntimeError("--browse must run in the terminal's foreground")
        controlling = True

    original = termios.tcgetattr(fd)
    active = original.copy()
    active[0] &= ~termios.IXON
    active[3] &= ~(termios.ECHO | termios.ICANON | termios.IEXTEN | termios.ISIG)
    controls = active[6] = original[6].copy()
    controls[termios.VMIN] = 1
    controls[termios.VTIME] = 0
    if controlling:
        # Kernel-delivered interrupts must also work during load and render.
        active[3] |= termios.ISIG
        controls[termios.VINTR] = b"\x03"
        controls[termios.VSUSP] = b"\x1a"

    with ExitStack() as restore:
        for signum in (
            signal.SIGINT,
            signal.SIGTERM,
            signal.SIGHUP,
            signal.SIGQUIT,
            signal.SIGTSTP,
        ):
            restore.callback(signal.signal, signum, signal.getsignal(signum))
            signal.signal(signum, _exit_on_signal)
        restore.callback(termios.tcsetattr, fd, termios.TCSAFLUSH, original)
        termios.tcsetattr(fd, termios.TCSAFLUSH, active)
        restore.callback(_write, "\x1b[?1049l")
        _write("\x1b[?1049h")
        yield


def _frame(
    size: os.terminal_size, header: str, content: list[str], footer: str
) -> None:
    columns, rows = size
    if not columns or not rows:
        return
    screen = ["\x1b[2J\x1b[1;1H", header]
    for row, line in enumerate(content, 2):
        screen.extend((f"\x1b[{row};1H", line))
    if rows > 1:
        screen.extend((f"\x1b[{rows};1H", footer))
    # Leave cursor visibility and autowrap unchanged; park in the reserved blank cell.
    screen.append(f"\x1b[{rows};{columns}H")
    _write("".join(screen))


@contextmanager
def _open_page(
    path: Path, mode: str, heading: str
) -> Generator[Callable[[int, int], list[str]]]:
    from ._terminal_view import character_page
    from .io import load_spec

    try:
        if not stat.S_ISREG(path.stat().st_mode):
            raise ValueError("expected a regular saved figure file")
        with character_page(load_spec(path), mode) as draw:
            yield draw
    except (
        ImportError,
        OSError,
        OverflowError,
        RuntimeError,
        TypeError,
        ValueError,
    ) as exc:
        exc.add_note(heading)
        raise


def _page(
    path: str, index: int, total: int, mode: str, output_fd: int, keys: Iterator[str]
) -> int | None:
    from ._terminal_cells import wide_terminal, wrap_cells
    from ._terminal_view import _plain

    source = Path(path)
    name = _plain(source.name)
    if encoding := sys.stdout.encoding:
        name = name.encode(encoding, errors="backslashreplace").decode(encoding)
    heading = f"[{index + 1}/{total}] {name}"

    wide = wide_terminal()
    size = None
    offset = 0
    with _open_page(source, mode, heading) as draw:
        for key in chain(("",), keys):
            if key == "q":
                return None
            if key == "n" and index + 1 < total:
                return index + 1
            if key == "p" and index > 0:
                return index - 1

            new_size = os.get_terminal_size(output_fd)
            resized = new_size != size
            if resized:
                columns, rows = new_size
                width, height = max(0, columns - 1), max(0, rows - 2)
                header = (
                    next(wrap_cells(heading, width, wide=wide), "") if width else ""
                )
                footer = (_HELP if width >= len(_HELP) else _SHORT_HELP)[:width]
                lines = (
                    [
                        part
                        for line in draw(width, height)
                        for part in wrap_cells(line, width, wide=wide)
                    ]
                    if width and height
                    else []
                )
                size = new_size

            position = offset + (key == "j") - (key == "k")
            position = min(max(0, len(lines) - height), max(0, position))
            if resized or position != offset:
                offset = position
                _frame(new_size, header, lines[offset : offset + height], footer)
    return None


def browse(paths: list[str], mode: str) -> None:
    """Open an interactive, read-only character viewer for the given specs."""
    if mode == "kitty":
        raise ValueError("--browse does not support --mode kitty; use braille or text")
    if (
        os.name != "posix"
        or os.environ.get("TERM", "").lower() in ("", "dumb")
        or not sys.stdin.isatty()
        or not sys.stdout.isatty()
    ):
        raise RuntimeError(
            "--browse requires POSIX input and output terminals with ANSI support"
        )

    input_fd, output_fd = sys.stdin.fileno(), sys.stdout.fileno()
    resolved = "braille" if mode == "auto" else mode
    keys = _keys(input_fd)
    index = 0
    with _screen(input_fd):
        while index is not None:
            index = _page(paths[index], index, len(paths), resolved, output_fd, keys)
