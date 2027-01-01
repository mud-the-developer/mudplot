"""One look per named method, in every panel and beside its own ranges."""

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import mudplot as mp
import pytest
from matplotlib.colors import to_hex, to_rgb

ACCENT, GREY = "#d02020", "#808080"


@pytest.fixture(autouse=True)
def _close():
    yield
    plt.close("all")


def _data(names=("Ours", "CNN", "Linear")):
    rows = [(s, n, 30 + s / 5 - 4 * i) for i, n in enumerate(names) for s in (0, 5, 10)]
    snr, method, gain = map(list, zip(*rows, strict=True))
    return {
        "snr": snr,
        "method": method,
        "gain": gain,
        "low": [v - 1 for v in gain],
        "high": [v + 1 for v in gain],
        "text": [f"{s} dB" for s in snr],
    }


def _legend(ax):
    handles, labels = ax.get_legend_handles_labels()
    return dict(zip(labels, handles, strict=True))


def _line_colors(ax):
    return {name: to_hex(line.get_color()) for name, line in _legend(ax).items()}


STYLES = {"Ours": {"color": ACCENT, "marker": "*"}, "CNN": {"line_style": ":"}}


def test_a_named_look_follows_its_series_into_every_mark_and_order():
    drawn = []
    for names in (("Ours", "CNN", "Linear"), ("Linear", "CNN", "Ours")):
        figure = (
            mp.plot(_data(names))
            .line("snr", "gain", group="method")
            .bar("text", "gain", group="method", panel=1)
            .series_styles(STYLES)
            .layout(1, 2)
            .render()
        )
        curves, bars = (_legend(ax) for ax in figure.axes)
        assert to_hex(curves["Ours"].get_color()) == ACCENT
        assert curves["Ours"].get_marker() == "*"
        assert curves["CNN"].get_linestyle() == ":"
        assert to_hex(bars["Ours"].patches[0].get_facecolor()) == ACCENT
        drawn.append(_line_colors(figure.axes[0]))
    assert len(set(drawn[0].values())) == 3


def test_other_series_skip_a_look_that_is_taken():
    plain = mp.plot(_data()).line("snr", "gain", group="method")
    first = _line_colors(plain.render().axes[0])["Ours"]
    plain.series_styles({"Linear": {"color": first, "marker": "o"}})
    curves = _legend(plain.render().axes[0])
    others = [curves["Ours"], curves["CNN"]]
    assert to_hex(curves["Linear"].get_color()) == first
    assert first not in {to_hex(line.get_color()) for line in others}
    assert "o" not in {line.get_marker() for line in others}


def test_an_explicit_layer_colour_still_wins_and_none_clears_the_map():
    plot = mp.plot(_data()).line("snr", "gain", group="method", color="#123456")
    plot.series_styles(STYLES)
    assert set(_line_colors(plot.render().axes[0]).values()) == {"#123456"}
    assert "series_styles" in plot.to_json()
    assert "series_styles" not in plot.series_styles(None).to_json()


def test_the_label_names_an_ungrouped_layer():
    plot = (
        mp.plot({"x": [1, 2], "a": [1, 2], "b": [2, 3]})
        .line("x", "a", label="Ours")
        .line("x", "b", label="CNN")
        .series_styles({"CNN": {"color": ACCENT, "marker": "s"}})
    )
    curves = _legend(plot.render().axes[0])
    assert to_hex(curves["CNN"].get_color()) == ACCENT
    assert curves["CNN"].get_marker() == "s"


@pytest.mark.parametrize(
    "styles, message",
    [
        ({"Ours": {"color": "bleu"}}, "is not a color"),
        ({"Ours": {"marker": "zz"}}, "is not a marker"),
        ({" ": {"color": "red"}}, "nonempty text"),
    ],
)
def test_bad_looks_are_reported_before_rendering(styles, message):
    plot = mp.plot(_data()).line("snr", "gain", group="method").series_styles(styles)
    assert any(message in issue for issue in mp.validate(plot.spec))


def test_a_name_that_fits_a_number_and_a_text_group_is_ambiguous():
    data = {"x": [1, 2], "y": [1, 2], "g": [1, "1"]}
    plot = mp.plot(data).line("x", "y", group="g")
    plot.series_styles({"1": {"color": "red"}})
    assert any("number and a text group" in issue for issue in mp.validate(plot.spec))


def test_highlight_leaves_one_series_in_colour():
    plot = mp.plot(_data()).line("snr", "gain", group="method", color="#00aa00")
    before = plot.to_json()
    colors = _line_colors(plot.highlight("Ours").render().axes[0])

    def spread(name):
        return max(to_rgb(colors[name])) - min(to_rgb(colors[name]))

    assert spread("Ours") > 0.5 and max(spread("CNN"), spread("Linear")) < 0.1
    assert colors["CNN"] != colors["Linear"]
    while plot.to_json() != before:
        plot._store.undo()  # ordinary steps, each undoable


def test_highlight_refuses_an_unknown_name():
    plot = mp.plot(_data()).line("snr", "gain", group="method")
    with pytest.raises(ValueError, match="give a layer a group or label"):
        mp.plot({"x": [1], "y": [2]}).line("x", "y").highlight("Mine")
    with pytest.raises(ValueError, match="no series named 'Mine'"):
        plot.highlight("Mine")


@pytest.mark.parametrize("range_first", [True, False])
@pytest.mark.parametrize("kind", ["band", "errorbar"])
def test_a_range_shares_the_colour_and_entry_of_its_curve(kind, range_first):
    plot = mp.plot(_data())

    def draw_range():
        if kind == "band":
            plot.band("snr", "low", "high", group="method")
        else:
            plot.errorbar("snr", "gain", y_lower="low", y_upper="high", group="method")

    if range_first:
        draw_range()
    plot.line("snr", "gain", group="method")
    if not range_first:
        draw_range()
    ax = plot.render().axes[0]
    assert [t.get_text() for t in ax.get_legend().get_texts()] == [
        "Ours",
        "CNN",
        "Linear",
    ]
    curves = [line for line in ax.lines if line.get_linestyle() != "None"]
    inks = [to_hex(line.get_color()) for line in curves[:3]]
    assert len(set(inks)) == 3
    if kind == "band":
        ranges = [to_hex(c.get_facecolor()[0][:3]) for c in ax.collections]
    else:
        ranges = [to_hex(c.get_color()[0]) for c in ax.collections]
    assert ranges == inks


def test_a_range_that_could_belong_to_two_curves_keeps_its_own_colour():
    plot = (
        mp.plot(_data(("Ours", "CNN")))
        .band("snr", "low", "high", group="method")
        .line("snr", "gain", group="method")
        .line("snr", "high", group="method")
    )
    ax = plot.render().axes[0]
    bands = {to_hex(c.get_facecolor()[0][:3]) for c in ax.collections}
    assert bands.isdisjoint(to_hex(line.get_color()) for line in ax.lines)


def test_reference_lines_and_remarks_take_no_series_colour():
    data = _data()
    plain = mp.plot(data).line("snr", "gain", group="method").render()
    marked = (
        mp.plot(data)
        .hline(29, label="Target")
        .vline(5)
        .text("note", [1, 29])
        .line("snr", "gain", group="method")
        .render()
    )
    inks = _line_colors(marked.axes[0])
    target = inks.pop("Target")
    assert inks == _line_colors(plain.axes[0])
    assert max(to_rgb(target)) - min(to_rgb(target)) < 0.15
    assert target not in inks.values()
