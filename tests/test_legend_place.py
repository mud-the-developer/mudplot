"""Outside legends and the one shared legend, measured on the drawn figure."""

from __future__ import annotations

import warnings

import mudplot as mp
import pytest

pytest.importorskip("matplotlib")
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from mudplot._layout_render import panel_axes, panel_legend

from _extents import drawn, problems

NAMES = ["Proposed", "Baseline", "Greedy", "Round robin", "Oracle", "Random access"]


def _data(series):
    rows = [
        (x, 3 + x * (i + 1), name)
        for i, name in enumerate(NAMES[:series])
        for x in range(5)
    ]
    x, y, g = (list(column) for column in zip(*rows, strict=True))
    return {"x": x, "y": y, "g": g}


def _plot(series, rows, cols, width, *, title=False, y2=False):
    plot = mp.plot(_data(series)).size(width, 2.5 * rows).layout(rows, cols)
    for panel in range(rows * cols):
        plot.line("x", "y", group="g", panel=panel)
        plot.labels(
            x="SNR (dB)",
            y="Rate (Mbit/s)",
            title=f"Case {panel + 1}" if title else None,
            panel=panel,
        )
        if y2:
            plot.secondary_yaxis("Power (W)", panel=panel)
            plot.line("x", "x", color="#444444", axis="y2", panel=panel)
    return plot


@pytest.fixture
def render():
    figures = []

    def draw(plot, **options):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            warnings.simplefilter("ignore", DeprecationWarning)
            figure = plot.render(**options)
        figures.append(figure)
        return figure

    yield draw
    for figure in figures:
        plt.close(figure)


def _texts(legend):
    return [text.get_text() for text in legend.get_texts()]


def _rows(legend, renderer):
    """Legend names as they read on paper, top to bottom and left to right."""
    rows = {}
    for text in legend.get_texts():
        box = text.get_window_extent(renderer)
        rows.setdefault(round(box.y0 / 5), []).append((box.x0, text.get_text()))
    return [
        [name for _, name in sorted(rows[key])] for key in sorted(rows, reverse=True)
    ]


@pytest.mark.parametrize("location", ["outside top", "outside bottom", "outside right"])
@pytest.mark.parametrize("series", range(1, 7))
@pytest.mark.parametrize("title,y2", [(False, False), (True, True)])
def test_outside_legend_clears_every_decoration_of_a_column_figure(
    render, location, series, title, y2
):
    plot = _plot(series, 1, 1, 3.5, title=title, y2=y2).legend(location=location)
    figure = render(plot)
    assert problems(figure) == []
    assert _texts(panel_legend(figure.axes[0])) == NAMES[:series]


# Two legends beside two panels do not fit one column, so that case is not listed.
@pytest.mark.parametrize(
    "location,rows,cols,width",
    [
        ("outside top", 1, 2, 3.5),
        ("outside top", 1, 2, 7.16),
        ("outside top", 2, 3, 7.16),
        ("outside bottom", 1, 2, 3.5),
        ("outside bottom", 1, 2, 7.16),
        ("outside bottom", 2, 3, 7.16),
        ("outside right", 1, 2, 7.16),
        ("outside right", 2, 3, 7.16),
    ],
)
def test_outside_legends_stay_out_of_the_next_panel(
    render, location, rows, cols, width
):
    plot = _plot(3, rows, cols, width, title=True)
    for panel in range(rows * cols):
        plot.legend(location=location, panel=panel)
    assert problems(render(plot)) == []


@pytest.mark.parametrize("size", [6, 9, 14])
def test_outside_legend_gap_is_physical_at_every_font_and_figure_size(render, size):
    gaps = []
    for width, height in ((3.5, 2.6), (7.16, 5)):
        plot = (
            _plot(2, 1, 1, width)
            .size(width, height)
            .font(label_size=size, tick_size=size, title_size=size)
        )
        figure = render(plot.legend(location="outside bottom"))
        renderer = drawn(figure)
        ax = figure.axes[0]
        box = ax.get_legend().get_window_extent(renderer)
        name = ax.xaxis.label.get_window_extent(renderer)
        gaps.append((name.y0 - box.y1) / figure.dpi * 72)
        assert problems(figure) == []
    assert gaps[0] == pytest.approx(gaps[1], abs=0.3)
    assert 0 <= gaps[0] <= 4


def test_outside_legend_reads_left_to_right_in_even_rows(render):
    figure = render(_plot(5, 1, 1, 3.5).legend(location="outside top"))
    renderer = drawn(figure)
    legend = figure.axes[0].get_legend()
    rows = _rows(legend, renderer)
    assert [name for row in rows for name in row] == NAMES[:5]
    assert [len(row) for row in rows] == [3, 2]


def test_one_row_when_all_names_fit(render):
    figure = render(_plot(6, 1, 1, 7.16).legend(location="outside bottom"))
    legend = figure.axes[0].get_legend()
    assert _rows(legend, drawn(figure)) == [NAMES]


def test_explicit_columns_keep_the_native_order(render):
    plot = _plot(5, 1, 1, 7.16).legend(location="outside top", ncols=2)
    figure = render(plot)
    rows = _rows(figure.axes[0].get_legend(), drawn(figure))
    assert rows == [[NAMES[0], NAMES[3]], [NAMES[1], NAMES[4]], [NAMES[2]]]


def test_right_legend_ignores_a_title_wider_than_the_axes(render):
    plot = _plot(3, 1, 2, 7.16)
    title = "A title that is clearly wider than the axes below it"
    plot.labels(title=title).legend(location="outside right")
    figure = render(plot)
    renderer = drawn(figure)
    ax = figure.axes[0]
    gap = ax.get_legend().get_window_extent(renderer).x0 - ax.bbox.x1
    assert gap / figure.dpi * 72 < 12


def test_outside_legend_of_a_3d_panel_is_not_clipped(render):
    plot = mp.plot({"x": [0, 1, 2], "y": [0, 1, 0], "z": [1, 2, 3]}).size(3.5, 3)
    plot.projection3d().scatter3d("x", "y", "z", label="Measured points")
    for location in ("outside top", "outside bottom", "outside right"):
        figure = render(plot.legend(location=location))
        box = figure.axes[0].get_legend().get_window_extent(drawn(figure))
        canvas = figure.bbox
        assert box.x0 >= canvas.x0 and box.y0 >= canvas.y0
        assert box.x1 <= canvas.x1 + 0.5 and box.y1 <= canvas.y1 + 0.5


@pytest.mark.parametrize("location", ["outside top", "outside bottom", "outside right"])
@pytest.mark.parametrize(
    "rows,cols,width,series",
    [(1, 1, 3.5, 6), (1, 2, 3.5, 4), (1, 2, 7.16, 6), (2, 3, 7.16, 3)],
)
@pytest.mark.parametrize("decorated", [False, True])
def test_shared_legend_lists_each_name_once_and_touches_nothing(
    render, location, rows, cols, width, series, decorated
):
    plot = _plot(series, rows, cols, width, title=decorated, y2=decorated and width > 4)
    plot.shared_legend(location, title="Scheme" if decorated else None)
    if decorated:
        plot.suptitle("All cases").panel_tags("(a)", position="below")
    figure = render(plot)
    assert problems(figure) == []
    (legend,) = figure.legends
    assert _texts(legend) == NAMES[:series]
    assert all(panel_legend(ax) is None for ax in panel_axes(figure))
    if decorated:
        assert legend.get_title().get_text() == "Scheme"


@pytest.mark.parametrize("nested", [False, True])
def test_shared_legend_takes_no_more_height_than_it_needs(render, nested):
    """A figure title and the legend must not both be reserved twice."""
    plot = _plot(3, 1, 2, 7.16)
    if nested:
        plot.mosaic([["a", "b"]])
    figure = render(plot.suptitle("All cases").shared_legend("outside top"))
    assert problems(figure) == []
    renderer = drawn(figure)
    (legend,) = figure.legends
    gap = legend.get_window_extent(renderer).y0 - figure.axes[0].bbox.y1
    assert 0 < gap / figure.dpi * 72 < 15


def test_shared_legend_keeps_names_with_two_looks_and_hidden_panels(render):
    data = {"x": [0, 1, 2], "a": [1, 2, 3], "b": [3, 2, 1]}
    plot = mp.plot(data).size(7.16, 2.5).layout(1, 3)
    plot.line("x", "a", label="Ours", color="#0055aa")
    plot.line("x", "b", label="Ours", color="#aa3300", panel=1).legend(False, panel=1)
    plot.line("x", "a", label="Ours", color="#0055aa", panel=2)
    plot.line("x", "b", label="Limit", color="#222222", panel=2)
    figure = render(plot.shared_legend("outside top"))
    (legend,) = figure.legends
    assert _texts(legend) == ["Ours", "Ours", "Limit"]
    colors = [handle.get_color() for handle in legend.legend_handles]
    assert colors == ["#0055aa", "#aa3300", "#222222"]


def test_shared_legend_includes_insets_and_second_axes(render):
    data = {"x": [0, 1, 2], "a": [1, 2, 3], "b": [3, 2, 1]}
    plot = mp.plot(data).size(3.5, 2.8).line("x", "a", label="Main")
    plot.secondary_yaxis("Power (W)").line("x", "b", label="Power", axis="y2")
    spec = plot.spec.to_dict()
    inset = mp.plot(data).line("x", "b", label="Zoom").spec.to_dict()["panels"][0]
    spec["panels"][0].update(
        panel_id="main",
        placement={"cell": {"grid": "g", "row": 0, "col": 0}},
    )
    inset.update(
        panel_id="inset",
        placement={"inset": {"parent": "main", "bounds": [0.6, 0.15, 0.3, 0.3]}},
    )
    spec["panels"].append(inset)
    spec["panel_layout"] = {"grids": [{"grid_id": "g", "rows": 1, "cols": 1}]}
    spec["shared_legend"] = {"location": "outside bottom"}
    figure = mp.render(mp.FigureSpec.from_dict(spec))
    try:
        (legend,) = figure.legends
        assert _texts(legend) == ["Main", "Power", "Zoom"]
        box = legend.get_window_extent(drawn(figure))
        assert all(
            ax.get_tightbbox().y0 >= box.y1 - 0.5 for ax in panel_axes(figure)[:1]
        )
    finally:
        plt.close(figure)


def test_shared_legend_of_3d_panels_gets_its_own_strip(render):
    data = {"x": [0, 1, 2], "y": [0, 1, 0], "z": [1, 2, 3]}
    plot = mp.plot(data).size(7.16, 3).layout(1, 2)
    for panel in (0, 1):
        plot.projection3d(panel=panel)
        plot.scatter3d("x", "y", "z", label="Measured", panel=panel)
    figure = render(plot.suptitle("Two views").shared_legend("outside top"))
    renderer = drawn(figure)
    (legend,) = figure.legends
    box = legend.get_window_extent(renderer)
    assert _texts(legend) == ["Measured"]
    assert box.y1 <= figure._suptitle.get_window_extent(renderer).y0
    assert all(ax.get_tightbbox(renderer).y1 <= box.y0 + 0.5 for ax in figure.axes)


def test_shared_legend_keeps_the_links_of_its_entries(tmp_path):
    data = {"x": [0, 1], "a": [1, 2], "b": [2, 1]}
    plot = mp.plot(data).layout(1, 2)
    for panel in (0, 1):
        plot.line("x", "a", label="Ours", href="https://example.org/ours", panel=panel)
        plot.line("x", "b", label="Other", panel=panel)
    target = tmp_path / "figure.svg"
    plt.close(plot.shared_legend("outside top").save(str(target)))
    assert target.read_text().count('xlink:href="https://example.org/ours"') == 1


def test_shared_legend_sees_one_name_in_a_repeated_latex_citation():
    """LaTeX output numbers each mention, so equal names read differently."""
    plot = mp.plot({"x": [0, 1], "a": [1, 2], "b": [2, 1]}).layout(1, 2)
    for panel in (0, 1):
        plot.line("x", "a", label="Ours", citation="smith2024", panel=panel)
        plot.line("x", "b", label="Ours", citation="other2025", panel=panel)
    figure = mp.render(plot.shared_legend("outside top").spec, fmt="pgf")
    try:
        assert len(figure.legends[0].get_texts()) == 2
    finally:
        plt.close(figure)


def test_best_place_avoids_the_curves_of_both_y_axes(render):
    data = {
        "x": list(range(6)),
        "a": [1, 2, 3, 5, 8, 12],
        "b": [90, 80, 72, 65, 60, 57],
    }
    plot = mp.plot(data).size(3.5, 2.5).line("x", "a", label="Delay")
    plot.line("x", "b", label="Load", axis="y2").secondary_yaxis("Load (%)")
    figure = render(plot)
    (ax,) = panel_axes(figure)
    figure.canvas.draw()
    box = panel_legend(ax).get_window_extent()
    lines = [line for axes in figure.axes for line in axes.lines]
    assert len(lines) == 2
    for line in lines:
        path = line.get_transform().transform_path(line.get_path())
        assert not path.intersects_bbox(box, filled=False)


def test_inside_and_dragged_legends_do_not_move(render):
    """The reference is Matplotlib itself, so no default of ours can slip in."""
    plot = _plot(2, 1, 1, 3.5)
    figure = render(plot.legend(bbox_to_anchor=[0.5, 0.6]))
    box = figure.axes[0].get_legend().get_window_extent(drawn(figure))
    centre = figure.transFigure.inverted().transform(
        ((box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2)
    )
    assert centre == pytest.approx((0.5, 0.6), abs=0.005)
    figure = render(plot.legend(location="upper left"))
    renderer = drawn(figure)
    ax = figure.axes[0]
    before = ax.get_legend().get_window_extent(renderer).extents
    ax.legend(
        *ax.get_legend_handles_labels(),
        loc="upper left",
        frameon=False,
        fontsize=ax.get_legend().get_texts()[0].get_fontsize(),
    )
    figure.canvas.draw()
    after = ax.get_legend().get_window_extent(renderer).extents
    assert before == pytest.approx(after, abs=0.5)


METHODS = {"m": ["Ours", "Neural"], "v": [3, 2], "lo": [2.5, 1.5], "hi": [3.5, 2.5]}
REPEATS = {"m": ["Ours", "Neural"] * 3, "v": [3, 2, 4, 2, 3.5, 2.5]}


def _names(figure):
    legend = panel_axes(figure)[0].get_legend()
    return [] if legend is None else _texts(legend)


@pytest.mark.parametrize("kind", ["bar", "barplot", "countplot", "box", "swarmplot"])
def test_a_legend_does_not_repeat_the_names_under_the_marks(render, kind):
    plot = mp.plot(METHODS if kind == "bar" else REPEATS)
    values = () if kind == "countplot" else ("v",)
    getattr(plot, kind)("m", *values, group="m")
    assert _names(render(plot)) == []
    assert _names(render(plot.legend(location="upper right"))) == ["Ours", "Neural"]


def test_names_that_the_ticks_do_not_give_stay_in_the_legend(render):
    bars = mp.plot(METHODS).bar("m", "v", group="m").hline(2, label="Target")
    assert _names(render(bars)) == ["Target"]
    # Error bars on the same names add none, and lying bars have them on the y axis.
    lying = mp.plot(METHODS).barh("m", "v", group="m")
    lying.interval("m", "v", lower="lo", upper="hi", group="m", orient="h")
    assert _names(render(lying)) == []
    # Numbers on an axis need no tick at every bar.
    numeric = mp.plot({"snr": [0, 5], "v": [3, 2]}).bar("snr", "v", group="snr")
    assert _names(render(numeric)) == ["0", "5"]
    chosen = mp.plot(METHODS).bar("m", "v", group="m")
    assert _names(render(chosen.ticks("x", {"rotation": 30}))) == []
    fixed = {"kind": "fixed", "values": [0]}
    chosen.ticks(
        "x", {"locator": fixed, "formatter": {"kind": "fixed", "labels": ["Ours"]}}
    )
    assert _names(render(chosen)) == ["Ours", "Neural"]


def test_references_and_a_shared_legend_keep_such_names(render):
    cited = mp.plot(METHODS)
    references = {"Neural": mp.Reference(citation="lee2024")}
    cited.bar("m", "v", group="m", references=references)
    assert len(_names(render(cited))) == 2
    shared = mp.plot(METHODS).layout(1, 2)
    shared.bar("m", "v", group="m").bar("m", "v", group="m", panel=1)
    figure = render(shared.shared_legend("outside top"))
    assert _texts(figure.legends[0]) == ["Ours", "Neural"]


LINKS = ["https://e.org/a", "https://e.org/b"]


@pytest.mark.parametrize("links", [LINKS, [LINKS[0], None], [None, LINKS[0]]])
def test_a_common_legend_loses_no_link(links, tmp_path):
    plot = mp.plot({"x": [0, 1], "y": [0, 1]}).layout(1, 2)
    for panel, link in enumerate(links):
        plot.line("x", "y", label="Model", color="blue", href=link, panel=panel)
    plot.shared_legend().save(tmp_path / "links.svg")
    text = (tmp_path / "links.svg").read_text()
    assert all(link in text for link in links if link)
    figure = plot.render()
    assert len(figure.legends[0].get_texts()) == len([link for link in links if link])


def test_a_common_legend_lists_a_range_once():
    data = {"x": [0, 1], "a": [0, 1], "b": [1, 2], "c": [4, 9]}
    plot = mp.plot(data).layout(1, 2)
    plot.band("x", "a", "b", label="Range", color="blue")
    plot.band("x", "a", "c", label="Range", color="blue", panel=1)
    (legend,) = plot.shared_legend().render().legends
    assert [t.get_text() for t in legend.get_texts()] == ["Range"]


def test_a_common_legend_below_a_named_guide_leaves_the_panels_alone():
    data = {"x": [0, 1, 2], "y": [1, 2, 3], "c": [1.0, 2.0, 3.0]}
    plot = mp.plot(data).size(7, 3).layout(1, 2)
    for panel in range(2):
        roles = {"hue": "c", "hue_kind": "numeric", "scale_id": "c"}
        plot.scatter("x", "y", semantics=roles, colorbar=True, panel=panel)
        plot.line("x", "y", label="Fit", panel=panel)
    plot.shared_guides([{"scale_id": "c", "location": "outside top"}])
    figure = plot.shared_legend("outside top").render()
    frame = panel_axes(figure)[0].bbox
    assert frame.height > 0.5 * figure.bbox.height
    assert not problems(figure)
