"""Read-only terminal previews of the canonical Matplotlib figure."""

from __future__ import annotations

import os
import shutil
import sys
from base64 import b64encode
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from io import BytesIO
from typing import TYPE_CHECKING, cast

from ._cli_view import HEIGHT, WIDTH
from ._layout_render import native_axes, panel_axes, panel_legend
from ._mpl_context import matplotlib_context
from ._terminal_cells import wide_terminal, wrap_cells
from .validate import assert_valid

if TYPE_CHECKING:
    from matplotlib.figure import Figure
    from PIL.Image import Image

    from .spec import FigureSpec


def _output_mode(mode: str) -> str:
    env = os.environ
    term = env.get("TERM", "")
    terminal = sys.stdout.isatty() and term != "dumb"
    multiplexed = term.startswith(("screen", "tmux")) or any(
        env.get(key) for key in ("TMUX", "STY", "ZELLIJ")
    )
    if mode == "kitty":
        if not terminal or multiplexed:
            raise ValueError("--mode kitty needs a direct terminal; use --mode text")
        return "kitty"
    image_terminal = term in {"xterm-kitty", "xterm-ghostty"}
    allow_colour = terminal and mode != "text" and not env.get("NO_COLOR")
    if mode == "auto" and allow_colour and image_terminal and not multiplexed:
        return "kitty"
    try:
        "⣿○□△◇▽◁▷◦▫▵♢▿│┤└─┬".encode(sys.stdout.encoding or "ascii")
    except UnicodeEncodeError:
        return "ascii"
    truecolour = env.get("COLORTERM", "").lower() in {"truecolor", "24bit"}
    return "ink" if allow_colour and (truecolour or image_terminal) else "mono"


def _plain(text: str) -> str:
    # Data-derived legend labels can contain terminal or bidi control characters.
    return " ".join("".join(c if c.isprintable() else " " for c in text).split())


def _captions(fig, suptitle: str, keys=None) -> list[str]:
    from matplotlib.legend import Legend

    lines = [f"Figure: {_plain(suptitle)}"] if suptitle else []
    seen = set()

    def legend_line(legend):
        if legend is None or legend in seen or not legend.get_visible():
            return
        seen.add(legend)
        labels = [
            keys[t] if keys and t in keys else _plain(t.get_text())
            for t in legend.get_texts()
            if t.get_visible()
        ]
        title = _plain(legend.get_title().get_text())
        heading = f"Legend ({title})" if title else "Legend"
        lines.append(f"{heading}: {', '.join(labels)}")

    for ax in panel_axes(fig):
        heading = f"Panel {ax.__dict__['_mudplot_panel'] + 1}"
        if tag := getattr(ax, "_mudplot_tag", ""):
            heading += f" {_plain(tag)}"
        title = getattr(ax, "_mudplot_title_artist", None)
        title = _plain(title.get_text() if title is not None else ax.get_title())
        parts = [f"{heading}: {title}" if title else heading]
        for role, axes, name in (
            ("x", ax, "x"),
            ("y", ax, "y"),
            ("z", ax, "z"),
            ("y2", getattr(ax, "_mudplot_secondary_axis", None), "y"),
            ("secondary x", getattr(ax, "_mudplot_derived_x", None), "x"),
            ("secondary y", getattr(ax, "_mudplot_derived_y", None), "y"),
        ):
            axis = getattr(axes, name + "axis", None)
            if axis is not None and (label := _plain(axis.get_label_text())):
                parts.append(f"{role}: {label}")
        lines.append(" | ".join(parts))
        legend_line(panel_legend(ax))
        for kind, name in (("direct-label", "Curves"), ("line-label", "Lines")):
            names = [
                _plain(text.get_text())
                for text in ax.texts
                if getattr(text, "_mudplot_generated", None) == kind
            ]
            if names:
                lines.append(f"{name}: {', '.join(names)}")
    for ax in native_axes(fig):
        bar = getattr(ax, "_colorbar", None)
        if bar is not None:
            axis = ax.xaxis if bar.orientation == "horizontal" else ax.yaxis
            if label := _plain(axis.get_label_text()):
                lines.append(f"Colour scale: {label}")
        # Matrix annotation tracks can attach several actual legends to a helper axes.
        for artist in ax.artists:
            if isinstance(artist, Legend):
                legend_line(artist)
    for legend in fig.legends:
        legend_line(legend)
    return lines


def _fit(size: tuple[int, int], columns: int, rows: int) -> tuple[int, int]:
    columns = max(1, min(columns, WIDTH[1]))
    lines = max(1, min(rows, HEIGHT[1]))
    # A text cell is roughly twice as tall as it is wide.
    aspect = 2 * size[0] / size[1]
    columns = min(columns, max(1, round(lines * aspect)))
    return columns, min(lines, max(1, round(columns / aspect)))


def _cell_size(size, captions, width, height) -> tuple[int, int]:
    if width is not None or height is not None:
        # Explicit bounds are reproducible even in a pipe with no terminal.
        return _fit(size, width or WIDTH[1], height or HEIGHT[1])
    columns, rows = shutil.get_terminal_size((80, 24))
    return _fit(size, columns - 1, max(rows // 2, rows - captions - 1))


def _kitty(data: memoryview, columns: int, rows: int) -> None:
    write = sys.stdout.buffer.write
    sys.stdout.flush()
    header = f"a=T,f=100,q=2,c={columns},r={rows},".encode("ascii")
    # 3072 raw bytes give 4096 base64 characters, Kitty's per-packet limit.
    for start in range(0, len(data), 3072):
        end = start + 3072
        more = b"m=1;" if end < len(data) else b"m=0;"
        write(b"\x1b_G" + header + more + b64encode(data[start:end]) + b"\x1b\\")
        header = b""
    write(b"\n")
    sys.stdout.buffer.flush()


def _ascii(image: Image, columns: int, rows: int) -> str:
    from PIL import Image as PilImage

    size = columns, rows
    small = image.resize(size, PilImage.Resampling.BOX)
    paper = PilImage.new("RGB", size, "white")
    paper.paste(small, mask=small.getchannel("A"))
    # Emphasise faint, sub-cell strokes without turning white margins into ink.
    ramp = " .:-=+*#%@"
    table = [
        ord(ramp[round((1 - n / 255) ** 0.5 * (len(ramp) - 1))]) for n in range(256)
    ]
    cells = paper.convert("L").point(table).tobytes().decode("ascii")
    return "\n".join(
        cells[i : i + columns].rstrip() for i in range(0, len(cells), columns)
    )


@contextmanager
def _native_preview(spec: FigureSpec) -> Iterator[tuple[FigureSpec, Figure]]:
    assert_valid(spec)  # Validate original dimensions before capping preview DPI.
    with matplotlib_context():
        try:
            import matplotlib

            matplotlib.use("Agg")
            import matplotlib.pyplot as plt

            from ._render import _preview_dpi, render
        except ModuleNotFoundError as exc:
            if exc.name not in {"numpy", "matplotlib", "PIL"}:
                raise
            raise ImportError("terminal viewing requires 'mudplot[render]'") from exc
        preview = replace(spec, dpi=_preview_dpi(spec))
        if min(preview.size) * preview.dpi < 1:
            raise ValueError(
                "terminal preview is smaller than one pixel on its short side"
            )
        fig = render(preview, fmt="png")
    try:
        yield preview, fig  # Never hold the Matplotlib lock while waiting for a key.
    finally:
        with matplotlib_context():
            plt.close(fig)


def _printable(text: str) -> str:
    encoding = sys.stdout.encoding or "utf-8"
    return text.encode(encoding, "backslashreplace").decode(encoding)


def _reader(fig, spec, mode, captions) -> Callable[[int, int], list[str]]:
    """Draw the native canvas once. Resizing only resamples this figure."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg

    canvas = cast(FigureCanvasAgg, fig.canvas)
    with matplotlib_context():
        if spec.theme.stroke is None:
            canvas.draw()
        else:
            from matplotlib import rc_context

            from .theme import STROKE_PROFILES

            hatch = STROKE_PROFILES[spec.theme.stroke].hatch
            with rc_context({"hatch.linewidth": hatch}):
                canvas.draw()
    if mode == "ascii":
        import numpy as np
        from PIL import Image as PilImage

        image = PilImage.fromarray(np.asarray(canvas.buffer_rgba()))

        def ascii_page(cols, rows):
            return [*captions, *_ascii(image, cols, rows).split("\n")]

        return ascii_page
    from ._terminal_ink import figure_ink

    @matplotlib_context()
    def ink_page(cols, rows):
        art, keys = figure_ink(
            fig,
            spec,
            cols,
            rows,
            colour=mode == "ink",
            clean=lambda s: _printable(_plain(s)),
        )
        headings = (
            [_printable(s) for s in _captions(fig, spec.suptitle, keys)]
            if keys
            else captions
        )
        return [*headings, *art.split("\n")]

    return ink_page


@contextmanager
def character_page(
    spec: FigureSpec, mode: str
) -> Iterator[Callable[[int, int], list[str]]]:
    """Open one character page for browsing; captions that overflow stay scrollable."""
    output = _output_mode("braille" if mode == "auto" else mode)
    with _native_preview(spec) as (_, fig):
        size = fig.canvas.get_width_height()
        captions = [_printable(s) for s in _captions(fig, spec.suptitle)]
        reader = _reader(fig, spec, output, captions)

        def draw(cols, rows):
            return reader(*_fit(size, cols, max(rows // 2, rows - len(captions))))

        yield draw


def _print_lines(lines, width):
    if width is None:
        print("\n".join(lines))
    else:
        wide = wide_terminal()
        print(
            "\n".join(
                part for line in lines for part in wrap_cells(line, width, wide=wide)
            )
        )


def show(
    spec: FigureSpec, mode: str, *, width: int | None = None, height: int | None = None
) -> None:
    output = _output_mode(mode)
    with _native_preview(spec) as (preview, fig):
        captions = [_printable(s) for s in _captions(fig, spec.suptitle)]
        cols, rows = _cell_size(
            fig.canvas.get_width_height(), len(captions), width, height
        )
        if output == "kitty":
            from ._render import _save_figure

            png = BytesIO()
            with matplotlib_context():
                _save_figure(fig, preview, png, "png")
            _print_lines(captions, width)
            _kitty(png.getbuffer(), cols, rows)
        else:
            _print_lines(_reader(fig, spec, output, captions)(cols, rows), width)
