"""Four paper figures whose text follows the data. All numbers are synthetic.

python -m examples.paper_figure OUT
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

import matplotlib.pyplot as plt
import mudplot as mp

# One look per method for every figure of the paper.
LOOKS = {
    "Proposed": {"color": "#1975FB", "marker": "o", "line_style": "-"},
    "Neural": {"color": "#22705C", "marker": "s", "line_style": "--"},
    "Classic": {"color": "#5B6470", "marker": "^", "line_style": ":"},
}
CHANNELS = ("Walking", "Driving", "Train")


def styled(data: dict, width: float, height: float) -> mp.Plot:
    plot = mp.plot(data).size(width, height).style("technical").stroke("bold")
    return plot.font(size=8, label_size=8, title_size=8, tick_size=7.5)


def throughput() -> mp.Plot:
    """Grouped bars with supplied intervals and their own numbers."""
    rates = {"Proposed": (92, 78, 61), "Neural": (85, 66, 47), "Classic": (71, 48, 30)}
    rows = [
        (channel, method, rate, rate - 2.5, rate + 3)
        for method, values in rates.items()
        for channel, rate in zip(CHANNELS, values, strict=True)
    ]
    names = ("channel", "method", "rate", "low", "high")
    plot = styled(dict(zip(names, zip(*rows, strict=True), strict=True)), 3.5, 2.3)
    plot.bar("channel", "rate", group="method", value_labels=".0f")
    plot.interval("channel", "rate", lower="low", upper="high", group="method")
    plot.encoding(redundant_encoding=False).series_styles(LOOKS)
    plot.labels(y="Throughput (Mbit/s)").ylim(0, 112)
    return plot.legend(location="outside top")


def _error_rates(channels) -> dict:
    """Block error rates that fall faster for the better receiver."""
    rows = []
    for channel, shift in channels:
        for method, offset in (("Proposed", 0), ("Neural", 2), ("Classic", 4.5)):
            for snr in range(0, 17, 2):
                rate = 1 / (1 + math.exp(0.75 * (snr - shift - offset)))
                rows.append((channel, method, snr, rate))
    names = ("channel", "method", "snr", "bler")
    return dict(zip(names, map(list, zip(*rows, strict=True)), strict=True))


def error_curve() -> mp.Plot:
    """Curves named at their ends, and a reference line that carries its name."""
    plot = styled(_error_rates([("Driving", 5)]), 3.5, 2.3)
    plot.line("snr", "bler", group="method").series_styles(LOOKS)
    plot.hline(0.1, label="10% target", label_at="left")
    plot.labels(x="SNR (dB)", y="Block error rate").yscale("log")
    return plot.legend(location="direct")


def error_panels() -> mp.Plot:
    """One panel per channel, one legend and a caption under each panel."""
    data = _error_rates(zip(CHANNELS, (2, 5, 8), strict=True))
    plot = styled(data, 7.16, 2.4).series_styles(LOOKS)
    plot.line("snr", "bler", group="method")
    plot.labels(x="SNR (dB)", y="Block error rate").yscale("log").ylim(1e-4, 1.5)
    plot.facet(col="channel")
    for panel, channel in enumerate(CHANNELS):
        plot.labels(y=None if panel == 0 else "", title=channel, panel=panel)
    return plot.shared_legend("outside top").panel_tags("(a)", position="below")


def effects() -> mp.Plot:
    """Estimates with intervals, listed down the page in the given order."""
    data = {
        "part": ["Channel tracking", "Power control", "Joint decoding", "Pilot reuse"],
        "change": [-14.2, -7.5, -5.1, 0.8],
        "low": [-16.0, -9.4, -7.3, -1.1],
        "high": [-12.1, -5.8, -3.0, 2.6],
    }
    plot = styled(data, 3.5, 1.7)
    plot.interval("part", "change", lower="low", upper="high", orient="h")
    return plot.vline(0).labels(x="Change in throughput without it (%)")


FIGURES = {
    "throughput": throughput,
    "error-curve": error_curve,
    "error-panels": error_panels,
    "effects": effects,
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, help="output directory")
    out = parser.parse_args().out
    out.mkdir(parents=True, exist_ok=True)
    for name, build in FIGURES.items():
        plot = build()
        mp.save_spec(plot.spec, out / f"{name}.mplot.json")
        plt.close(plot.save(str(out / f"{name}.png")))


if __name__ == "__main__":
    main()
