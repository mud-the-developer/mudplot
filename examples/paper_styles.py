"""Compare paper frames on a synthetic figure or a saved spec in a new directory.

python examples/paper_styles.py out [--spec figure.mplot.json]

The two panels are separate synthetic examples. A and B are path delays; the
clock offsets and their supplied ranges are not differences between the paths.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import mudplot as mp
from mudplot import actions as A


def sample() -> mp.FigureSpec:
    load = [10, 30, 50, 70, 90]
    data = {
        "load_pct": load,
        "delay_a_ms": [4, 6, 11, 16, 24],
        "delay_b_ms": [3, 4, 6, 9, 14],
        "offset_ms": [-2, -1, 0.5, 1.5, 3],
        "low_ms": [-3.25, -2, -0.5, 0.5, 2],
        "high_ms": [-0.75, 0.25, 1.5, 2.25, 4.25],
    }
    plot = mp.plot(data).layout(1, 2).size(7, 4).auto_label()
    plot.palette(profile="contrast")
    for path, marker, dash in (("A", "o", "-"), ("B", "s", "--")):
        plot.line(
            "load_pct",
            f"delay_{path.lower()}_ms",
            label=path,
            marker=marker,
            line_style=dash,
            native_style=mp.ComponentStyleSpec(
                face_color="#FFFFFF" if path == "A" else None,
                marker_edge_width=1.35 if path == "A" else 0.65,
            ),
        )
    plot.legend(location="upper left", ncols=2).ylim(0, 28)
    plot.hline(0, color="#59626C", line_width=1.0, line_style="--", panel=1)
    plot.errorbar(
        "load_pct",
        "offset_ms",
        y_lower="low_ms",
        y_upper="high_ms",
        color="#5E2E72",
        marker="o",
        panel=1,
    ).ylim(-4, 5, panel=1)
    for index, (label, ticks) in enumerate(
        [("Delay (ms)", [0, 6, 12, 18, 24]), ("Offset (ms)", [-4, -2, 0, 2, 4])]
    ):
        plot.labels(x="Load (%)", y=label, panel=index).xlim(3, 97, panel=index)
        for axis, values in (("x", load), ("y", ticks)):
            locator = {"kind": "fixed", "values": values}
            plot.ticks(axis, {"locator": locator}, panel=index)
    return plot.spec


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, help="new output directory")
    parser.add_argument("--spec", type=Path, help="use your saved figure instead")
    args = parser.parse_args()
    source = mp.load_spec(args.spec) if args.spec else sample()
    mp.assert_valid(source)
    try:
        args.out.mkdir(parents=True)
    except FileExistsError:
        parser.error("choose a new output directory; existing files are never replaced")
    # A user's spec is a frame-only comparison, not a request to resize ink.
    policy = "balanced" if args.spec is None else None
    for name in mp.AVAILABLE_STYLES:
        styled = mp.reduce(source, A.SetStyle(name))
        mp.save_spec(styled, args.out / f"{name}.mplot.json")
        figure = mp.save(styled, str(args.out / f"{name}.png"), layout_policy=policy)
        plt.close(figure)


if __name__ == "__main__":
    main()
