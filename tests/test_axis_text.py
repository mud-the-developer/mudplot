"""Axis names, category names and automatic dates stay readable at print size."""

import re
import warnings
from datetime import datetime, timedelta
from itertools import combinations, pairwise
from typing import Any, cast

import matplotlib.pyplot as plt
import mudplot as mp
import numpy as np
import pytest
from matplotlib.transforms import Affine2D, Bbox
from mudplot import _axis_text
from mudplot._quality import drawn_texts

METHODS = [
    "Convolutional baseline",
    "Recurrent baseline",
    "Transformer (small)",
    "Transformer (large)",
    "Proposed method",
    "Oracle selection",
]
LONG_Y = "Normalised fluorescence response amplitude (arbitrary units)"
LONG_X = "Signal-to-noise ratio of the received uplink sounding reference signal (dB)"


@pytest.fixture(autouse=True)
def _close():
    yield
    plt.close("all")


def corners(text):
    """Corners of a label as drawn, rotation included."""
    angle = text.get_rotation()
    text.set_rotation(0)
    flat = text.get_window_extent()
    text.set_rotation(angle)
    size = Bbox.from_bounds(0, 0, flat.width, flat.height).corners()
    turned = Affine2D().rotate_deg(angle).transform(size)
    drawn = text.get_window_extent()
    return turned - turned.min(axis=0) + [drawn.x0, drawn.y0]


def apart(a, b):
    """Gap in pixels between two rotated labels; negative when they overlap."""
    gaps = []
    for shape in (a, b):
        for start, end in ((0, 1), (0, 2)):
            edge = shape[end] - shape[start]
            edge = edge / np.hypot(*edge)
            p, q = a @ edge, b @ edge
            gaps.append(max(q.min() - p.max(), p.min() - q.max()))
    return max(gaps)


def assert_readable(figure, size):
    figure.canvas.draw()
    assert tuple(figure.get_size_inches()) == pytest.approx(size)
    texts = drawn_texts(figure)
    shapes = [corners(text) for text in texts]
    for text, shape in zip(texts, shapes, strict=True):
        assert shape.min() > -1, text.get_text()
        assert shape[:, 0].max() < figure.bbox.x1 + 1, text.get_text()
        assert shape[:, 1].max() < figure.bbox.y1 + 1, text.get_text()
    for (a, first), (b, second) in combinations(zip(texts, shapes, strict=True), 2):
        assert apart(first, second) > -1, (a.get_text(), b.get_text())


def drawn_ticks(axis):
    low, high = sorted(axis.get_view_interval())
    return [t.label1 for t in axis.get_major_ticks() if low <= t.get_loc() <= high]


def line(**labels):
    return mp.plot({"x": [1, 2, 3], "y": [1, 2, 4]}).line("x", "y").labels(**labels)


def bars(names, width=3.5):
    table = {"c": names, "v": list(range(1, len(names) + 1))}
    return mp.plot(table).bar("c", "v").labels(x="Model", y="Score").size(width, 2.6)


@pytest.mark.parametrize("policy", [None, "smart"])
def test_long_axis_names_wrap_inside_a_column_figure(policy):
    plot = line(x=LONG_X, y=LONG_Y).size(3.5, 2.6)
    figure = plot.render(layout_policy=policy)
    assert_readable(figure, (3.5, 2.6))
    ax = figure.axes[0]
    for label, original in ((ax.xaxis.label, LONG_X), (ax.yaxis.label, LONG_Y)):
        assert label.get_text().replace("\n", " ") == original
        assert "\n" in label.get_text()
    assert "(arbitrary units)" in ax.get_ylabel()
    assert ax.xaxis.label.get_window_extent().width <= ax.bbox.width + 1
    assert ax.yaxis.label.get_window_extent().height <= ax.bbox.height + 1


def test_long_names_of_neighbouring_panels_stay_apart():
    plot = mp.plot({"x": [1, 2, 3], "y": [1, 2, 4]}).layout(1, 2).size(3.5, 3.2)
    for panel, x in enumerate(
        ("Received signal-to-noise ratio (dB)", "Scheduled users per slot")
    ):
        plot.line("x", "y", panel=panel).labels(
            x=x, y="Normalised amplitude (arbitrary units)", panel=panel
        )
    figure = plot.render()
    assert_readable(figure, (3.5, 3.2))
    assert figure.axes[0].get_ylabel().endswith("\n(arbitrary units)")


def test_a_name_that_only_overhangs_its_axes_in_free_space_is_left_alone():
    name = "Goodput of all users (Mbit/s)"
    figure = line(x="t", y=name, title="First line\nSecond line").size(3, 2.1).render()
    label = figure.axes[0].yaxis.label
    assert label.get_window_extent().height > figure.axes[0].bbox.height
    assert label.get_text() == name


def test_wrapping_keeps_math_units_and_author_breaks_whole():
    def width(text):
        return len(text)

    assert _axis_text.wrap("Delay $p_{95} = F(x)$ of users", 12, width) == (
        "Delay\n$p_{95} = F(x)$\nof users"
    )
    assert _axis_text.wrap("Rate (10$^3$ pkt / s)", 17, width) == (
        "Rate\n(10$^3$ pkt / s)"
    )
    assert _axis_text.wrap("one two\nthree", 9, width) == "one two\nthree"
    assert _axis_text.wrap("Packet/frame loss-rate", 7, width) == (
        "Packet/\nframe\nloss-\nrate"
    )
    assert _axis_text.wrap("Indivisible", 4, width) == "Indivisible"
    assert _axis_text.wrap("Tokens  |  per user", 11, width) == "Tokens  |\nper user"


def test_secondary_and_colour_bar_names_wrap():
    name = "Share of the transmission slots that carry a retransmission (%)"
    plot = line(x="Load", y="Rate").secondary_yaxis(name).size(3.5, 2.4)
    plot.line("x", "y", axis="y2")
    figure = plot.render()
    assert_readable(figure, (3.5, 2.4))
    assert figure.axes[1].get_ylabel().replace("\n", " ") == name

    plot = mp.plot().matrix("m", [[1, 2], [3, 4]])
    figure = plot.heatmap("m", clabel=name).size(3.5, 2.4).render()
    assert_readable(figure, (3.5, 2.4))
    assert figure.axes[-1].get_ylabel().replace("\n", " ") == name


def test_neighbouring_long_titles_wrap_instead_of_overlapping():
    plot = mp.plot({"x": [1, 2, 3], "y": [1, 2, 4]}).layout(1, 2).size(5, 2.6)
    titles = "Uplink throughput with one user", "Downlink throughput with four users"
    for panel, title in enumerate(titles):
        plot.line("x", "y", panel=panel).labels(x="t", y="v", title=title, panel=panel)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        warnings.simplefilter("ignore", DeprecationWarning)
        figure = plot.render()
    assert_readable(figure, (5, 2.6))
    shown = [ax.get_title().replace("\n", " ") for ax in figure.axes]
    assert shown == list(titles)


def test_six_long_category_names_rotate_and_keep_their_bars():
    plot = bars(METHODS)
    saved = plot.to_json()
    figure = plot.render()
    assert_readable(figure, (3.5, 2.6))
    labels = drawn_ticks(figure.axes[0].xaxis)
    assert [label.get_text() for label in labels] == METHODS
    assert {label.get_rotation() for label in labels} == {30}
    # The end of each name, not its middle, sits under its bar.
    for label, patch in zip(labels, figure.axes[0].patches, strict=True):
        middle = patch.get_window_extent()
        end = corners(label)[:, 0].max()
        assert middle.x0 < end < middle.x1
    assert plot.to_json() == saved


def test_category_names_that_fit_on_more_lines_stay_upright():
    names = ["Zero forcing", "MMSE", "Deep unfolding", "Ours", "Größe σ²"]
    figure = bars(names).render()
    assert_readable(figure, (3.5, 2.6))
    labels = drawn_ticks(figure.axes[0].xaxis)
    assert [" ".join(label.get_text().split()) for label in labels] == names
    assert {label.get_rotation() for label in labels} == {0}
    assert labels[2].get_text() == "Deep\nunfolding"
    # Every name starts on the same line, however many lines it has.
    renderer = cast(Any, figure.canvas).get_renderer()
    starts = [cast(Any, label)._get_layout(renderer)[1][0] for label in labels]
    drops = [
        start[-1][1] if isinstance(start[-1], tuple) else start[-1] for start in starts
    ]
    assert np.ptp(drops) < 1


@pytest.mark.parametrize(
    "names", [["-20", "\u221210", "0", "10", "20"], ["Größe", "naïve", "Δt", "σ²"]]
)
def test_short_negative_and_unicode_names_are_untouched(names):
    figure = bars(names).render()
    labels = drawn_ticks(figure.axes[0].xaxis)
    assert [label.get_text() for label in labels] == names
    assert {label.get_rotation() for label in labels} == {0}


def test_iso_dates_used_as_names_are_rotated_not_cut():
    names = [f"2026-01-{day:02}" for day in range(1, 9)]
    figure = bars(names).render()
    assert_readable(figure, (3.5, 2.6))
    labels = drawn_ticks(figure.axes[0].xaxis)
    assert [label.get_text() for label in labels] == names


@pytest.mark.parametrize("angle", [0, 20])
def test_explicit_rotation_of_category_names_is_untouched(angle):
    figure = bars(METHODS).ticks("x", {"rotation": angle}).render()
    labels = drawn_ticks(figure.axes[0].xaxis)
    assert [label.get_text() for label in labels] == METHODS
    assert {label.get_rotation() for label in labels} == {angle}


def test_category_names_listed_by_the_author_are_untouched():
    names = [f"{name} v2" for name in METHODS]
    figure = (
        bars(METHODS)
        .ticks(
            "x",
            {
                "locator": {"kind": "fixed", "values": list(range(6))},
                "formatter": {"kind": "fixed", "labels": names},
            },
        )
        .render()
    )
    labels = drawn_ticks(figure.axes[0].xaxis)
    assert [label.get_text() for label in labels] == names
    assert {label.get_rotation() for label in labels} == {0}


def test_native_bar_and_distribution_names_are_fitted_too():
    table = {"c": METHODS * 2, "v": list(range(12)), "g": ["A"] * 6 + ["B"] * 6}
    plots = (
        mp.plot(table).bar("c", "v", group="g", geometry={}),
        mp.plot(table).box("c", "v"),
    )
    for plot in plots:
        figure = plot.labels(x="Model", y="Score").legend(show=False).size(3.5, 2.6)
        figure = figure.render()
        assert_readable(figure, (3.5, 2.6))
        labels = drawn_ticks(figure.axes[0].xaxis)
        assert [label.get_text() for label in labels] == METHODS


def test_long_names_beside_horizontal_bars_wrap():
    name = "Retrieval-augmented transformer with cross-attention"
    table = {"c": [name, "Recurrent baseline", "Ours"], "v": [1, 2, 3]}
    figure = mp.plot(table).barh("c", "v").labels(x="v").size(3.5, 2.6).render()
    assert_readable(figure, (3.5, 2.6))
    first = drawn_ticks(figure.axes[0].yaxis)[0]
    assert first.get_text().replace("\n", " ") == name
    assert first.get_window_extent().width <= 0.4 * figure.bbox.width + 1


SPANS = {
    "2 hours": (timedelta(hours=2), 1),
    "3 days": (timedelta(days=3), 1),
    "5 weeks": (timedelta(weeks=5), 1),
    "7 months": (timedelta(days=212), 2),
    "3 years": (timedelta(days=1096), 3),
    "40 years": (timedelta(days=14610), None),
    "new year": (timedelta(days=100), 2),
}


@pytest.mark.parametrize("span", SPANS)
@pytest.mark.parametrize("side", ["x", "y"])
@pytest.mark.parametrize("width", [3.5, 7.16])
def test_automatic_dates_fit_and_state_each_year_once(span, side, width):
    length, _ = SPANS[span]
    start = datetime(2025, 10, 8, 9, 40)
    table = {
        "t": [(start + length * k / 10).isoformat() for k in range(11)],
        "v": [3, 1, 4, 1, 5, 9, 2, 6, 5, 3, 5],
    }
    columns = ("t", "v") if side == "x" else ("v", "t")
    plot = mp.plot(table).line(*columns).date_axis(side, timezone="UTC")
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        warnings.simplefilter("ignore", DeprecationWarning)
        figure = plot.labels(x="Date", y="Date").size(width, 2.6).render()
    assert_readable(figure, (width, 2.6))
    axis = getattr(figure.axes[0], side + "axis")
    labels = drawn_ticks(axis)
    assert 3 <= len(labels) <= 13
    for a, b in pairwise(labels):
        assert apart(corners(a), corners(b)) >= 3 * figure.dpi / 72
    texts = [label.get_text() for label in labels]
    years = re.findall(r"\b\d{4}\b", " ".join(texts))
    assert len(years) == len(set(years)) >= 1
    # Every label reads back to the date of its own tick.
    epoch = datetime(1970, 1, 1)
    low, high = sorted(axis.get_view_interval())
    places = [loc for loc in axis.get_majorticklocs() if low <= loc <= high]
    year = None
    for place, text in zip(places, texts, strict=True):
        moment = epoch + timedelta(days=float(place))
        stated = re.search(r"\b\d{4}\b", text)
        year = int(stated[0]) if stated else year
        assert year == moment.year
        if ":" in text:
            assert f"{moment:%H:%M}" in text
        for name in re.findall(r"[A-Z][a-z]{2}", text):
            assert name == f"{moment:%b}"


def test_dates_of_linked_facets_are_thinned_for_the_narrowest_panel():
    days = [f"2026-03-{day:02}" for day in range(1, 29)]
    table = {
        "t": days * 3,
        "v": list(range(84)),
        "f": [name for name in "abc" for _ in days],
    }
    plot = mp.plot(table).line("t", "v").date_axis("x", timezone="UTC")
    figure = plot.facet(col="f").size(3.5, 2).render()
    assert_readable(figure, (3.5, 2))
    first = [label.get_text() for label in drawn_ticks(figure.axes[0].xaxis)]
    assert "2026" in first[0]
    for ax in figure.axes:
        assert [label.get_text() for label in drawn_ticks(ax.xaxis)] == first


def test_date_labels_follow_the_declared_timezone():
    table = {"t": ["2026-01-04T20:00:00Z", "2026-01-05T04:00:00Z"], "v": [1, 2]}
    plot = mp.plot(table).line("t", "v").date_axis("x", timezone="+09:00")
    figure = plot.size(7.16, 2.6).render()
    texts = [label.get_text() for label in drawn_ticks(figure.axes[0].xaxis)]
    assert texts[0].split("\n") == ["05:00", "Jan 5, 2026"]


def test_explicit_date_ticks_are_untouched():
    days = [f"2026-01-{day:02}" for day in range(1, 13)]
    plot = mp.plot({"t": days, "v": list(range(12))}).line("t", "v")
    plot.date_axis("x", timezone="UTC").size(3.5, 2.6).ticks(
        "x",
        {
            "locator": {"kind": "calendar", "unit": "day", "interval": 1},
            "formatter": {"kind": "date", "pattern": "iso_date"},
        },
    )
    texts = [label.get_text() for label in drawn_ticks(plot.render().axes[0].xaxis)]
    assert texts == days


def test_fitting_a_finished_figure_again_changes_nothing():
    days = [f"2026-01-{day:02}" for day in range(1, 29)]
    dates = mp.plot({"t": days, "v": list(range(28))}).line("t", "v")
    for plot in (
        line(x=LONG_X, y=LONG_Y).size(3.5, 2.6),
        bars(METHODS),
        bars(["Zero forcing", "MMSE", "Deep unfolding", "Ours", "Oracle"]),
        dates.date_axis("x", timezone="UTC").size(2.4, 2),
    ):
        figure = plot.render()
        before = figure.axes[0].get_xlabel(), figure.axes[0].get_ylabel()
        ticks = [label.get_text() for label in drawn_ticks(figure.axes[0].xaxis)]
        for _ in range(2):
            assert not _axis_text.fit(figure)
            figure.canvas.draw()
        assert (figure.axes[0].get_xlabel(), figure.axes[0].get_ylabel()) == before
        shown = [label.get_text() for label in drawn_ticks(figure.axes[0].xaxis)]
        assert shown == ticks


@pytest.mark.parametrize("which", ["major", "minor"])
def test_names_fit_beside_other_tick_settings(which):
    data = {"m": METHODS, "v": [1, 2, 3, 4, 5, 6]}
    plot = mp.plot(data).size(3.5, 2.4).bar("m", "v", geometry={})
    plot.ticks("x", {"locator": {"kind": "auto"}}, which=which)
    assert_readable(plot.render(), (3.5, 2.4))


def test_texts_listed_for_a_colour_bar_stay_as_written():
    grid = [[float(i * j) for i in range(4)] for j in range(4)]
    figure = mp.plot().matrix("z", grid).size(3.5, 1.2).heatmap("z").render()
    (bar,) = [ax for ax in figure.axes if hasattr(ax, "_colorbar")]
    names = ["a rather long name of a value", "one more long name of a value"]
    bar._colorbar.set_ticks([4, 4.5], labels=names)
    figure.canvas.draw()
    _axis_text.fit(figure)
    assert [t.get_text() for t in bar.get_yticklabels()] == names
