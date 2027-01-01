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


def test_each_band_takes_the_colour_of_the_curve_inside_it():
    data = {"x": [0, 1, 2], "up": [1, 2, 3], "down": [3, 2, None]}
    for name, values in list(data.items())[1:]:
        for side, shift in (("lo", -0.5), ("hi", 0.5)):
            data[f"{name} {side}"] = [None if v is None else v + shift for v in values]
    plot = mp.plot(data)
    for name in ("up", "down"):
        plot.band("x", f"{name} lo", f"{name} hi")
    for name in ("down", "up"):
        plot.line("x", name, label=name)
    ax = plot.render().axes[0]
    first, second = (to_hex(line.get_color()) for line in ax.lines)
    bands = [to_hex(c.get_facecolor()[0][:3]) for c in ax.collections]
    assert bands == [second, first] and first != second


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


@pytest.mark.parametrize("range_first", [True, False])
@pytest.mark.parametrize("grouped", [True, False])
def test_a_named_curve_and_its_range_share_one_colour(grouped, range_first):
    data = _data(["Ours"])
    who = {"group": "method"} if grouped else {"label": "Ours"}
    plot = mp.plot(data)
    steps = [
        lambda: plot.band("snr", "low", "high", group=who.get("group")),
        lambda: plot.line("snr", "gain", **who),
    ]
    for step in steps if range_first else reversed(steps):
        step()
    ax = plot.highlight("Ours", color=ACCENT).render().axes[0]
    (band,), (line,) = ax.collections, ax.lines
    assert to_hex(line.get_color()) == to_hex(band.get_facecolor()[0]) == ACCENT


def test_a_range_with_its_own_source_or_colour_keeps_its_entry(tmp_path):
    data = _data(["Ours", "CNN"])
    plot = mp.plot(data).line("snr", "gain", group="method", color="#0000ff")
    plot.band("snr", "low", "high", group="method", color="#ff0000")
    texts = plot.render().axes[0].get_legend().get_texts()
    assert sorted(t.get_text() for t in texts) == ["CNN", "CNN", "Ours", "Ours"]
    links = ["https://a.example/one", "https://b.example/two"]
    plot = mp.plot(_data(["Ours"])).line("snr", "gain", label="Ours", href=links[0])
    plot.errorbar(
        "snr", "gain", y_lower="low", y_upper="high", label="Ours", href=links[1]
    )
    plot.save(tmp_path / "links.svg")
    text = (tmp_path / "links.svg").read_text()
    assert all(link in text for link in links)


def test_a_range_without_a_curve_keeps_its_own_colour():
    data = _data(["Ours", "CNN"])
    plot = mp.plot(data).band("snr", "low", "high", group="method")
    plot.line("snr", "gain", group="method", hue_order=["Ours"], color="#ff0000")
    ours, cnn = plot.render().axes[0].collections
    assert to_hex(ours.get_facecolor()[0]) == "#ff0000"
    assert to_hex(cnn.get_facecolor()[0]) != "#ff0000"


def test_a_name_that_two_groups_share_is_refused():
    for groups in ([True, "True"], [1, "1"]):
        plot = mp.plot({"x": [1, 2], "y": [1, 2], "g": groups})
        plot.line("x", "y", group="g").series_styles({str(groups[0]): {"color": "red"}})
        (issue,) = mp.validate(plot.spec)
        assert "rename" in issue


def test_groups_without_a_name_still_pair():
    data = {"x": [0, 1] * 2, "y": [1, 2, 3, 4], "g": ["", "", "B", "B"]}
    plot = mp.plot({**data, "hi": [2, 3, 4, 5]}).line("x", "y", group="g")
    ax = plot.band("x", "y", "hi", group="g").render().axes[0]
    for line, band in zip(ax.lines, ax.collections, strict=True):
        assert to_hex(line.get_color()) == to_hex(band.get_facecolor()[0])


@pytest.mark.parametrize(
    "ids, listed", [(["01", "03"], True), (["A", "B"], False), ([True, False], True)]
)
def test_only_an_axis_that_shows_the_names_replaces_the_legend(ids, listed):
    plot = mp.plot({"id": ids, "v": [2, 5]}).bar("id", "v", group="id")
    assert (plot.render().axes[0].get_legend() is not None) is listed


def test_highlight_shows_through_native_marker_fills():
    style = mp.ComponentStyleSpec(face_color="blue", marker_size=9)
    plot = mp.plot({"x": [0, 1], "y": [0, 1]})
    plot.scatter("x", "y", label="A", native_style=style).highlight("A", color=ACCENT)
    (points,) = plot.render().axes[0].collections
    assert to_hex(points.get_facecolor()[0]) == ACCENT
    assert points.get_sizes()[0] == 81
    plot.store.undo()
    assert plot.spec.panels[0].layers[0].native_style == style


def test_error_bars_with_a_colour_of_their_own_keep_their_entry():
    data = {"x": [0, 1], "y": [2, 3], "e": [0.1, 0.1]}
    for color, count in (("red", 2), ("blue", 1), (None, 1)):
        plot = mp.plot(data).line("x", "y", color="blue", label="A")
        plot.errorbar("x", "y", yerr="e", color=color, label="A")
        assert len(plot.render().axes[0].get_legend().get_texts()) == count


def test_a_shared_source_leaves_one_entry_in_every_format():
    data = {"x": [0, 1], "y": [1, 2], "e": [0.1, 0.1]}
    named = {"label": "Mean", "citation": "ref"}
    plot = mp.plot(data).line("x", "y", **named).errorbar("x", "y", yerr="e", **named)
    for fmt in ("png", "pgf"):
        legend = mp.render(plot.legend().spec, fmt=fmt).axes[0].get_legend()
        assert len(legend.get_texts()) == 1


def test_a_band_of_a_group_that_has_no_curve_is_not_painted_like_one():
    data = {"x": [0, 1] * 2, "g": list("AABB"), "y": [1, 2, None, None]}
    plot = mp.plot({**data, "lo": [0, 1, 3, 4], "hi": [2, 3, 5, 6]})
    plot.line("x", "y", group="g", color="red").band("x", "lo", "hi", group="g")
    first, second = plot.render().axes[0].collections
    assert to_hex(first.get_facecolor()[0]) == to_hex("red")
    assert to_hex(second.get_facecolor()[0]) != to_hex("red")


def test_a_band_follows_the_colour_that_its_curve_really_has():
    data = {"x": [0, 1], "g": ["A", "A"], "y": [1, 2], "lo": [0, 1], "hi": [2, 3]}
    plot = mp.plot(data).line("x", "y", group="g", color="blue")
    plot.band("x", "lo", "hi", group="g").series_styles({"A": {"color": "red"}})
    (band,) = plot.render().axes[0].collections
    assert to_hex(band.get_facecolor()[0]) == to_hex("blue")


def test_numbers_written_as_text_count_for_the_curve_inside_a_band():
    data = {"x": [0, 1], "lo": [0, 0], "hi": [2, 2], "a": [1, "40"], "b": [4, 4]}
    plot = mp.plot(data).band("x", "lo", "hi")
    plot.line("x", "a", label="A").line("x", "b", label="B")
    ax = plot.render().axes[0]
    colors = {to_hex(line.get_color()) for line in ax.lines}
    assert to_hex(ax.collections[0].get_facecolor()[0]) not in colors


def test_the_legend_stays_when_the_chosen_groups_are_read_as_numbers():
    plot = mp.plot({"id": ["01", "03", "other"], "v": [2, 5, 7]})
    plot.bar("id", "v", group="id", hue_order=["01", "03"])
    legend = plot.render().axes[0].get_legend()
    assert [t.get_text() for t in legend.get_texts()] == ["01", "03"]


def test_highlight_shows_on_rings_with_a_coloured_outline():
    plot = mp.plot({"x": [0, 1], "y": [0, 1]})
    hollow = mp.ComponentStyleSpec(face_color="none")
    plot.scatter("x", "y", label="A", edge_color="blue", native_style=hollow)
    (points,) = plot.highlight("A", color=ACCENT).render().axes[0].collections
    assert to_hex(points.get_edgecolor()[0]) == ACCENT
    assert len(points.get_facecolor()) == 0


def test_highlight_greys_a_group_without_a_readable_name():
    data = {"x": [0, 1] * 2, "y": [1, 2, 3, 4], "g": [" ", " ", "B", "B"]}
    plot = mp.plot(data).line("x", "y", group="g").highlight("B", color=ACCENT)
    blank, chosen = plot.render().axes[0].lines
    red, green, blue = to_rgb(blank.get_color())
    assert max(red, green, blue) - min(red, green, blue) < 0.1
    assert to_hex(chosen.get_color()) == ACCENT


def test_whiskers_alone_with_a_colour_of_their_own_keep_their_entry():
    data = {"x": [0, 1], "y": [2, 3], "e": [0.1, 0.1]}
    plot = mp.plot(data).line("x", "y", label="A", color="blue")
    plot.errorbar("x", "y", label="A", yerr="e", marker="none", error_color="red")
    assert len(plot.render().axes[0].get_legend().get_texts()) == 2


def test_a_line_that_leaves_categories_out_lends_no_colour_there():
    data = {"x": [0, 1, 2, 3], "g": list("AABB"), "y": [1, 2, 3, 4]}
    plot = mp.plot({**data, "lo": [0, 1, 2, 3], "hi": [2, 3, 4, 5]})
    config = {"predictor": "categorical"}
    plot.line("x", "y", group="g", line=config, order=[0, 1], color="red")
    plot.band("x", "lo", "hi", group="g")
    first, second = plot.render().axes[0].collections
    assert to_hex(first.get_facecolor()[0]) == to_hex("red")
    assert to_hex(second.get_facecolor()[0]) != to_hex("red")


def test_a_band_keeps_the_colour_of_a_curve_ordered_by_instants():
    data = {"t": ["2025-01-01T00:00:00Z", "2025-01-02T00:00:00Z"], "g": ["A", "A"]}
    plot = mp.plot({**data, "y": [2, 3], "lo": [1, 2], "hi": [3, 4]})
    plot.line("t", "y", group="g", order=["2025-01-01", "2025-01-02"], color="red")
    plot.band("t", "lo", "hi", group="g").date_axis("x", timezone="UTC")
    (band,) = plot.render().axes[0].collections
    assert to_hex(band.get_facecolor()[0]) == to_hex("red")


@pytest.mark.parametrize("kind", ["errorbar", "interval", "native"])
def test_markerless_ranges_keep_the_key_for_their_visible_ink(kind):
    plot = mp.plot({"x": [0, 1], "y": [2, 3], "e": [0.1, 0.1]})
    plot.scatter("x", "y", label="A", color="blue")
    if kind == "native":
        style = mp.ComponentStyleSpec(marker="none")
        plot.errorbar(
            "x", "y", label="A", yerr="e", native_style=style, error_color="red"
        )
    else:
        draw = plot.errorbar if kind == "errorbar" else plot.interval
        options = {} if kind == "errorbar" else {"connect": True}
        draw(
            "x",
            "y",
            label="A",
            yerr="e",
            marker="none",
            line_style="--",
            color="red",
            error_color="blue",
            **options,
        )
    assert len(plot.render().axes[0].get_legend().get_texts()) == 2


def test_a_reserved_group_does_not_turn_numbers_into_names():
    plot = mp.plot({"id": ["01", "03"], "v": [2, 5]})
    plot.bar("id", "v", group="id", hue_order=["01", "03", "other"])
    legend = plot.render().axes[0].get_legend()
    assert {"01", "03"} <= {t.get_text() for t in legend.get_texts()}
    ax = plot.interval("id", "v", group="id").render().axes[0]
    assert [t.get_text() for t in ax.get_xticklabels()] == ["01", "03"]
    assert ax.get_legend() is None
