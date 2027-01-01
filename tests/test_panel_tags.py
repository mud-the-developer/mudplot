"""Panel tags keep a physical, aligned place next to what they name."""

from __future__ import annotations

import mudplot as mp
import pytest

pytest.importorskip("matplotlib")
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from mudplot._layout_render import panel_axes

from _extents import drawn, overlap, problems


def _plot(rows=1, cols=2, width=7.16, *, title="Case", scale=1, y="Rate (Mbit/s)"):
    data = {"x": [0, 1, 2], "y": [1 * scale, 3 * scale, 2 * scale]}
    plot = mp.plot(data).size(width, 2.4 * rows).layout(rows, cols)
    for panel in range(rows * cols):
        plot.line("x", "y", panel=panel)
        plot.labels(
            x="SNR (dB)",
            y=y,
            title=f"{title} {panel + 1}" if title else None,
            panel=panel,
        )
    return plot


@pytest.fixture
def render():
    figures = []

    def draw(plot):
        figures.append(plot.render())
        return figures[-1]

    yield draw
    for figure in figures:
        plt.close(figure)


def _tag(ax):
    return ax._mudplot_tag_artist


def _baseline(text):
    return text.get_transform().transform(text.get_position())[1]


@pytest.mark.parametrize(
    "rows,cols,width", [(1, 1, 3.5), (1, 2, 3.5), (1, 2, 7.16), (2, 3, 7.16)]
)
@pytest.mark.parametrize("title", ["Case", None])
@pytest.mark.parametrize("label", [7, 12])
def test_plain_tag_sits_on_the_title_line_over_the_axis_names(
    render, rows, cols, width, title, label
):
    plot = _plot(rows, cols, width, title=title).auto_label()
    figure = render(plot.font(label_size=label, tick_size=label))
    renderer = drawn(figure)
    assert problems(figure) == []
    for ax, letter in zip(panel_axes(figure), "abcdef", strict=False):
        tag = _tag(ax)
        assert (tag.get_text(), tag.get_fontweight()) == (f"{letter})", "bold")
        box = tag.get_window_extent(renderer)
        names = ax.yaxis.get_tightbbox(renderer)
        assert box.x0 == pytest.approx(names.x0, abs=figure.dpi * 2.5 / 72)
        assert box.y0 > ax.bbox.y1
        if title:
            assert _baseline(tag) == pytest.approx(_baseline(ax.title), abs=0.6)


def test_tags_of_a_row_share_one_line_even_if_one_title_is_taller(render):
    plot = _plot().auto_label().labels(title="Two\nlines", panel=1)
    plot.labels(title="", panel=0)
    figure = render(plot)
    drawn(figure)
    first, second = (_tag(ax) for ax in panel_axes(figure))
    assert _baseline(first) == pytest.approx(_baseline(second), abs=0.6)
    assert problems(figure) == []


def test_tag_steps_over_a_wide_title_and_an_offset_text(render):
    for plot in (
        _plot(1, 2, 3.5, title="A long name for"),
        _plot(1, 2, 3.5, title=None, scale=1_000_000_000, y=""),
    ):
        figure = render(plot.auto_label())
        renderer = drawn(figure)
        for ax in panel_axes(figure):
            box = _tag(ax).get_window_extent(renderer)
            for other in (ax.title, ax.yaxis.get_offset_text()):
                if other.get_text():
                    assert not overlap(box, other.get_window_extent(renderer))
            assert box.y1 <= figure.bbox.y1 and box.x0 >= 0


def test_tag_stands_beside_an_axis_name_longer_than_its_axis(render):
    figure = render(
        _plot(2, 1, 3.5, title=None, y="A very long name of a rate (Mbit/s)")
        .size(3.5, 3.6)
        .auto_label()
    )
    renderer = drawn(figure)
    for ax in panel_axes(figure):
        box = _tag(ax).get_window_extent(renderer)
        assert not overlap(box, ax.yaxis.label.get_window_extent(renderer))


def test_tag_and_outside_legend_share_the_top(render):
    plot = _plot().auto_label()
    data = plot.spec.data.columns
    assert data
    for panel in (0, 1):
        plot.line("x", "x", label="Second", panel=panel)
        plot.legend(location="outside top", panel=panel)
    assert problems(render(plot)) == []


@pytest.mark.parametrize(
    "style,expected",
    [("a)", "b)"), ("(a)", "(b)"), ("a", "b"), ("(A)", "(B)"), ("A", "B")],
)
def test_tag_styles(render, style, expected):
    figure = render(_plot().panel_tags(style))
    tag = _tag(panel_axes(figure)[1])
    assert tag.get_text() == expected
    assert tag.get_fontweight() == "normal"
    assert tag.get_fontsize() == panel_axes(figure)[1].xaxis.label.get_fontsize()


@pytest.mark.parametrize("rows,cols,width", [(1, 2, 3.5), (2, 3, 7.16)])
def test_tag_below_makes_a_subcaption_of_the_title(render, rows, cols, width):
    plot = _plot(rows, cols, width, title="A longer title that needs two lines")
    figure = render(plot.panel_tags("(a)", position="below"))
    renderer = drawn(figure)
    assert problems(figure) == []
    for index, ax in enumerate(panel_axes(figure)):
        tag = _tag(ax)
        words = " ".join(tag.get_text().split())
        letter = "abcdef"[index]
        assert words == f"({letter}) A longer title that needs two lines {index + 1}"
        assert ax.title.get_text() == ""
        box = tag.get_window_extent(renderer)
        name = ax.xaxis.label.get_window_extent(renderer)
        assert box.y1 <= name.y0
        assert (box.x0 + box.x1) / 2 == pytest.approx((name.x0 + name.x1) / 2, abs=1)
        assert box.width <= ax.bbox.width + 1


def test_tag_in_the_axis_name_or_below_without_one(render):
    plot = _plot(title=None).labels(x="", panel=1)
    figure = render(plot.panel_tags("(a)", position="xlabel"))
    first, second = panel_axes(figure)
    assert first.get_xlabel() == "(a) SNR (dB)"
    assert not hasattr(first, "_mudplot_tag_artist")
    assert second.get_xlabel() == ""
    assert _tag(second).get_text() == "(b)"
    assert _tag(second).get_window_extent(drawn(figure)).y1 < second.bbox.y0
    assert problems(figure) == []


def test_own_label_replaces_the_letter(render):
    plot = _plot().panel_tags("(a)", bold=True).panel_label("x_1%", panel=1)
    figure = render(plot)
    assert _tag(panel_axes(figure)[1]).get_text() == "(x_1%)"
    # The same label shares a text with normal words and must still parse there.
    figure = render(plot.panel_tags("(a)", position="xlabel", bold=True))
    drawn(figure)


def test_subcaption_keeps_the_link_of_the_title(tmp_path):
    plot = _plot().title_reference(href="https://example.org/case")
    plot.panel_tags("(a)", position="below")
    target = tmp_path / "figure.svg"
    plt.close(plot.save(str(target)))
    assert 'xlink:href="https://example.org/case"' in target.read_text()


def test_saved_file_shows_the_measured_ticks(tmp_path):
    """Ticks that change after the theme is left would shift every tag."""
    figure = _plot(1, 2, 3.5, title=None, scale=5).auto_label().render()
    try:
        ax = figure.axes[0]
        labels = [text.get_text() for text in ax.get_yticklabels()]
        place = _tag(ax).get_window_extent().extents
        figure.savefig(tmp_path / "figure.png")
        assert [text.get_text() for text in ax.get_yticklabels()] == labels
        assert _tag(ax).get_window_extent().extents == pytest.approx(place, abs=0.5)
    finally:
        plt.close(figure)
