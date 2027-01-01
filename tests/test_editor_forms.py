"""Forms both editors share: what one submitted form does to a figure."""

import json
import math

import mudplot as mp
import pytest
from dashboard.editor_server import EditorSession, _build_action
from mudplot import actions as A
from mudplot._editor import _main, day_text, form_actions, form_data, render_preview
from mudplot.spec import LegendSpec, SeriesStyleSpec, TemporalSpec


def figure():
    data = {
        "load": [1, 2, 3, 1, 2, 3],
        "delay": [3, 4, 6, 2, 3, 4],
        "low": [2, 3, 5, 1, 2, 3],
        "high": [4, 5, 7, 3, 4, 5],
        "method": ["Old"] * 3 + ["New"] * 3,
    }
    return mp.plot(data).line("load", "delay", group="method").spec


def submit(spec, **fields):
    for name, text in fields.items():
        if name.startswith("name_"):  # series names travel as JSON
            fields[name] = json.dumps(text)
    return mp.apply(form_actions(spec, fields), spec)


def test_a_series_look_shows_even_when_a_layer_had_its_own_colour():
    spec = mp.plot({"x": [1, 2], "a": [1, 2], "b": [2, 1]})
    spec = spec.line("x", "a", label="A", color="black").line("x", "b", label="B").spec
    looks = {"name_0": "A", "color_0": "#C2410C", "marker_0": "s", "name_1": "B"}
    after = submit(spec, type="set_series_styles", **looks)
    assert after.panels[0].layers[0].color is None
    assert after.theme.series_styles == {"A": SeriesStyleSpec("#C2410C", "s")}


def test_changing_one_group_keeps_the_colour_shared_by_the_others():
    spec = figure()
    spec.panels[0].layers[0].color = "black"
    looks = {"name_0": "Old", "color_0": "black", "name_1": "New", "color_1": "teal"}
    after = submit(spec, type="set_series_styles", **looks)
    assert after.panels[0].layers[0].color is None
    styles = after.theme.series_styles
    assert styles is not None
    assert {name: style.color for name, style in styles.items()} == {
        "Old": "black",
        "New": "teal",
    }


def test_series_form_keeps_dashes_and_styles_of_absent_series():
    spec = figure()
    spec.theme.series_styles = {
        "New": SeriesStyleSpec(color="red", line_style="--"),
        "Later": SeriesStyleSpec(color="blue"),
    }
    after = submit(spec, type="set_series_styles", name_0="New", color_0="")
    assert after.theme.series_styles == {
        "New": SeriesStyleSpec(line_style="--"),
        "Later": SeriesStyleSpec(color="blue"),
    }


@pytest.mark.parametrize(
    ("zone", "typed", "day"),
    [
        (None, "2024-01-02", 19724.0),
        ("+09:00", "2024-01-02", 19723.625),
        ("+09:00", "2024-01-02T09:00", 19724.0),
        ("UTC", "19724.5", 19724.5),
    ],
)
def test_date_axes_accept_dates_in_their_own_clock(zone, typed, day):
    spec = figure()
    spec.panels[0].x.temporal = TemporalSpec(
        timezone=zone, unit="day", origin="1970-01-01T00:00Z"
    )
    after = submit(spec, type="set_limits", axis="x", lo=typed, hi="2024-02-01")
    limits = after.panels[0].x.limits
    assert limits is not None and limits[0] == day
    # The form shows the stored limit as a date that reads back unchanged.
    shown = day_text(limits[0], zone)
    again = submit(after, type="set_limits", axis="x", lo=shown, hi="2024-02-01")
    assert again.panels[0].x.limits == limits


def test_limits_name_what_is_wrong():
    spec = figure()
    with pytest.raises(ValueError, match="both lower and upper limits are required"):
        submit(spec, type="set_limits", axis="y", lo="0", hi="")
    with pytest.raises(ValueError, match="upper limit must be a number"):
        submit(spec, type="set_limits", axis="y", lo="0", hi="2024-01-01")
    spec.panels[0].x.temporal = TemporalSpec(timezone="UTC")
    with pytest.raises(ValueError, match="lower limit must be a date such as"):
        submit(spec, type="set_limits", axis="x", lo="Jan 3", hi="2024-01-01")


def test_legend_form_ends_a_drag_only_when_the_location_changes():
    spec = figure()
    spec.panels[0].legend = LegendSpec(
        bbox_to_anchor=[0.4, 0.4], location="upper left", handler="line-pair"
    )
    form = {"type": "update_legend", "show": "1", "location": "upper left"}
    titled = submit(spec, **form, title="Method\r\nname", ncols="2").panels[0].legend
    assert titled.bbox_to_anchor == [0.4, 0.4]
    assert (titled.title, titled.ncols, titled.handler) == (
        "Method\nname",
        2,
        "line-pair",
    )
    moved = submit(spec, **{**form, "location": "direct"}).panels[0].legend
    assert moved.bbox_to_anchor is None and moved.location == "direct"


def grid_figure():
    plot = mp.plot({"x": [1, 2], "y": [1, 2]}).layout(1, 2)
    return plot.line("x", "y", label="A").line("x", "y", label="A", panel=1)


def test_tags_form_does_what_the_python_call_does_and_removes_all_tags():
    plot = grid_figure()
    form = {"type": "set_panel_tags", "style": "(a)", "position": "below"}
    tagged = submit(plot.spec, **form)
    assert tagged == plot.panel_tags("(a)", position="below").spec
    with pytest.raises(ValueError, match="nothing was changed"):
        submit(tagged, **form)
    bold = submit(tagged, **{**form, "style": "A"}, bold="1").panel_tags
    assert bold is not None and (bold.style, bold.bold) == ("A", True)
    # Letters set on a single panel are tags to the reader, so they go as well.
    tagged.panels[1].label = "x"
    assert form_data(tagged, 0)["tags"]["own"] == "1"
    assert submit(tagged, type="set_panel_tags", style="") == grid_figure().spec
    with pytest.raises(ValueError, match="choose a tag style"):
        submit(grid_figure().spec, **{**form, "style": ""})


def test_a_file_with_only_automatic_tags_shows_them():
    spec = grid_figure().auto_label().spec
    shown = {"style": "a)", "position": "above", "bold": True, "own": ""}
    assert form_data(spec, 0)["tags"] == shown
    plain = submit(spec, type="set_panel_tags", style="a)", position="above")
    assert plain.panel_tags is not None and not plain.panel_tags.bold
    assert submit(spec, type="set_panel_tags", style="") == grid_figure().spec


def test_shared_legend_form_changes_keeps_and_removes_it():
    plain = grid_figure().spec
    form = {"type": "set_shared_legend", "location": "outside top"}
    with pytest.raises(ValueError, match="tick “One legend for all panels”"):
        submit(plain, **form, title="Method")
    spec = submit(plain, **form, show="1", title="Method", ncols="2")
    expected = grid_figure().shared_legend("outside top", title="Method", ncols=2)
    assert spec == expected.spec
    legend = spec.shared_legend
    assert legend is not None
    legend.handler, legend.bbox_to_anchor = "line-pair", [0.5, 0.9]
    kept = submit(spec, **form, show="1", frame="1").shared_legend
    assert kept is not None and kept.title is None and kept.frame
    assert (kept.handler, kept.bbox_to_anchor) == ("line-pair", [0.5, 0.9])
    form["location"] = "outside right"
    moved = submit(spec, **form, show="1").shared_legend
    assert moved is not None and moved.bbox_to_anchor is None
    assert submit(spec, **form) == plain


def test_layer_form_changes_only_its_own_fields():
    spec = mp.plot({"x": [1, 2], "y": [3, 4], "e": [1, 1]})
    spec = spec.errorbar("x", "y", yerr="e", label="Mean", capsize=4).spec
    form = {"type": "update_layer", "layer_index": "0", "label": "Mean"}
    after = submit(spec, **form, yerr="e", value_labels="1", label_format=".1f ms")
    layer = after.panels[0].layers[0]
    assert (layer.value_labels, layer.label_format) == (True, ".1f ms")
    assert (layer.yerr, layer.capsize, layer.label) == ("e", 4, "Mean")
    with pytest.raises(ValueError, match="nothing was changed"):
        submit(spec, **form, yerr="e", label_format="g")
    bare = submit(spec, **form, yerr="", label_format="g").panels[0].layers[0]
    assert bare.yerr is None


def test_added_band_and_error_bar_have_their_columns_at_once():
    spec = figure()
    form = {"type": "add_layer", "x": "load", "y": "delay", "group": "method"}
    bounds = {"y_lower": "low", "y_upper": "high"}
    band = submit(spec, **form, layer_type="band", **bounds).panels[0].layers[-1]
    assert (band.y, band.y2) == ("low", "high")
    bars = submit(spec, **form, layer_type="errorbar", **bounds).panels[0].layers[-1]
    assert (bars.y, bars.y_lower, bars.y_upper) == ("delay", "low", "high")
    for kind in ("band", "errorbar"):
        with pytest.raises(ValueError, match=f"{kind} needs .*lower and an upper"):
            submit(spec, **form, layer_type=kind)


@pytest.mark.parametrize("scale", ["linear", "log"])
def test_a_new_annotation_starts_inside_the_visible_range(scale):
    spec = mp.plot({"x": [200, 210, 9000], "y": [0.001, 0.02, 3]})
    spec = spec.line("x", "y").xscale(scale).yscale(scale).spec
    _, (layout,) = render_preview(spec)
    for text, limits in zip(
        layout["form"]["center"], (layout["xlim"], layout["ylim"]), strict=True
    ):
        low, high = map(math.log10 if scale == "log" else float, limits)
        value = math.log10(float(text)) if scale == "log" else float(text)
        assert 0.4 < (value - low) / (high - low) < 0.6


def test_a_new_annotation_on_a_date_axis_starts_at_a_date():
    spec = mp.plot({"day": ["2024-01-01", "2024-01-09"], "y": [1, 2]})
    spec = spec.line("day", "y").spec
    spec.panels[0].x.temporal = TemporalSpec(timezone="UTC")
    _, (layout,) = render_preview(spec)
    x, y = layout["form"]["center"]
    assert x.startswith("2024-01-05")
    added = submit(spec, type="add_layer", layer_type="text", text="a", x=x, y=y)
    assert added.panels[0].layers[-1].at == [pytest.approx(19727, abs=0.01), float(y)]


def test_a_smaller_grid_names_lost_panels_and_undoes_in_one_step():
    session = EditorSession()
    plot = mp.plot({"x": [1, 2], "y": [1, 2]}).layout(1, 3)
    plot.line("x", "y").line("x", "y", panel=1).labels(title="Loss\nrate", panel=1)
    session.load_spec(plot.to_json())
    before = session.store.state

    def grid(rows, cols, **confirm):
        fields = {"rows": str(rows), "cols": str(cols), **confirm}
        session.dispatch_safe(_build_action("set_layout", fields, session.store.state))

    grid(1, 2)  # the third panel is empty, so nothing is lost
    assert len(session.store.state.panels) == 2
    with pytest.raises(ValueError, match="no room for panel 1 “Loss rate”"):
        grid(1, 1)
    assert len(session.store.state.panels) == 2
    with pytest.raises(ValueError, match="no room for panel 1 “Loss rate”"):
        grid(1, 1, remove="panel 0 (1 layer)")  # consent for another panel
    grid(1, 1, remove="panel 1 “Loss rate” (1 layer)")
    assert session.error is None
    after = session.store.state
    assert after.layout == [1, 1] and len(after.panels) == 1
    session.undo()
    session.undo()
    assert session.store.state == before
    session.redo()
    session.redo()
    assert session.store.state == after


def test_undo_brings_a_reset_figure_back_with_its_history():
    session = EditorSession()
    session.dispatch_safe(A.SetSuptitle("one"))
    session.dispatch_safe(A.SetSuptitle("two"))
    session.undo()
    session.reset()
    assert session.store.state == mp.FigureSpec()
    session.dispatch_safe(A.SetSuptitle("fresh"))
    session.undo()
    session.undo()
    assert session.store.state.suptitle == "one"
    for expected in ("", "fresh", "fresh"):
        session.redo()
        assert session.store.state.suptitle == expected
    for expected in ("", "one", ""):
        session.undo()
        assert session.store.state.suptitle == expected
    session.dispatch_safe(A.SetSuptitle("new branch"))
    session.redo()
    assert session.store.state.suptitle == "new branch"


def test_form_command_writes_only_a_valid_figure(tmp_path, capsys):
    source, fields, out = (str(tmp_path / f"{name}.json") for name in "abc")
    mp.save_spec(figure(), source)

    def run(**form):
        with open(fields, "w", encoding="utf-8") as file:
            json.dump(form, file)
        return _main([source, fields, out])

    form = {"type": "update_layer", "layer_index": "0", "value_labels": "1"}
    assert run(**form, label_format="two") == 1
    assert capsys.readouterr().err.startswith("error: ")
    assert not (tmp_path / "c.json").exists()
    assert run(**form, label_format=".0f") == 0
    assert mp.load_spec(out).panels[0].layers[0].label_format == ".0f"


def test_series_forms_keep_the_look_of_groups_they_have_no_room_for():
    names = [f"m{i:02}" for i in range(61)]
    spec = mp.plot({"x": [1] * 61, "y": [1] * 61, "m": names})
    spec = spec.line("x", "y", group="m", color="black", marker="s").spec
    spec.theme.series_styles = {"m60": SeriesStyleSpec("red", "D")}
    shown = form_data(spec, 0)["series"]
    assert len(shown) == 60
    looks = {"name_0": "m00", "color_0": "teal", "marker_0": "o"}
    after = submit(spec, type="set_series_styles", **looks)
    styles = after.theme.series_styles
    assert styles is not None
    assert styles["m00"] == SeriesStyleSpec("teal", "o")
    assert all(styles[name] == SeriesStyleSpec("black", "s") for name in names[1:])


@pytest.mark.parametrize("marker", [" ", "", "None"])
def test_a_line_without_markers_keeps_none_when_its_colour_changes(marker):
    spec = figure()
    spec.panels[0].layers[0].marker = marker
    row = form_data(spec, 0)["series"][0]
    assert row["marker"] != ""  # the choice "Automatic" would be wrong
    looks = {"name_0": "Old", "color_0": "teal", "marker_0": row["marker"]}
    after = submit(spec, type="set_series_styles", **looks)
    assert after.panels[0].layers[0].marker == marker
    # Changing the marker of one group leaves the other without markers.
    looks["marker_0"] = "s"
    styles = submit(spec, type="set_series_styles", **looks).theme.series_styles
    assert styles is not None
    assert styles["Old"].marker == "s"
    assert styles["New"].marker in (" ", "None", "none")


LOOKS = {"name_0": "A", "color_0": "teal", "name_2": "C", "color_2": "blue"}


@pytest.mark.parametrize(
    ("kind", "other", "named"),
    [
        ("two layer colours", {"group": "h", "color": "red"}, None),
        ("a named colour", {"label": "B"}, "red"),
        ("a palette colour", {"label": "B"}, None),
    ],
)
def test_a_name_with_two_colours_is_not_repainted_silently(kind, other, named):
    plot = mp.plot({"x": [1, 1], "y": [1, 2], "g": ["A", "B"], "h": ["B", "C"]})
    plot.line("x", "y", group="g", color="black")
    spec = plot.line("x", "y", **other).spec
    if named:
        spec.theme.series_styles = {"B": SeriesStyleSpec(named)}
    with pytest.raises(ValueError, match="“B” is drawn with more than one colour"):
        submit(spec, type="set_series_styles", **LOOKS)


@pytest.mark.parametrize("other", [{"group": "h", "color": "#000"}, {"label": "B"}])
def test_one_colour_in_two_spellings_is_one_look(other):
    plot = mp.plot({"x": [1, 1], "y": [1, 2], "g": ["A", "B"], "h": ["B", "C"]})
    plot.line("x", "y", group="g", color="black", marker="")
    spec = plot.line("x", "y", marker=" ", **other).spec
    spec.theme.series_styles = {"B": SeriesStyleSpec("#000000")}
    looks = {**LOOKS, "marker_0": "s", "marker_2": "s"}
    styles = submit(spec, type="set_series_styles", **looks).theme.series_styles
    assert styles is not None
    assert styles["A"] == SeriesStyleSpec("teal", "s")
    assert styles["B"].color in ("black", "#000", "#000000")
    assert styles["B"].marker in (None, " ", "none")


def test_automatic_looks_that_already_match_can_be_kept():
    plot = mp.plot({"x": [1, 2], "y": [1, 2], "g": ["A", "B"]})
    plot.line("x", "y", group="g", color="black", marker="o")
    spec = plot.scatter("x", "y", label="B").spec
    spec.theme.redundant_encoding = True
    spec.theme.palette.colors = ["#000000", "#222222", "#555555"]
    looks = {"name_0": "A", "color_0": "teal", "marker_0": "s"}
    styles = submit(spec, type="set_series_styles", **looks).theme.series_styles
    assert styles and styles["B"] == SeriesStyleSpec("black", "o")


def test_only_layers_that_draw_a_group_can_determine_its_kept_colour():
    data = {"x": [1, 2] * 3, "g": list("AABBCC")}
    data["one"] = [1, 2, 3, 4, None, None]
    data["two"] = [None, None, None, None, 5, 6]
    plot = mp.plot(data).line("x", "one", group="g", color="black")
    spec = plot.line("x", "two", group="g", color="red").spec
    styles = submit(spec, type="set_series_styles", **LOOKS).theme.series_styles
    assert styles and styles["B"].color == "black"


def test_type_only_data_edits_expire_open_forms():
    session = EditorSession()
    data = {"x": [1, 2], "y": [1, 2], "g": [1, 2]}
    session.load_spec(mp.to_json(mp.plot(data).line("x", "y", group="g").spec))
    before = session.revision
    session.dispatch_safe(A.SetData({**data, "g": [1.0, 2.0]}))
    assert session.error is None
    with pytest.raises(ValueError, match="Figure changed"):
        session.check_form({"revision": before})


def test_an_error_bar_that_follows_its_curve_is_no_second_look():
    data = {
        "x": [1, 2] * 2,
        "y": [1, 2, 3, 4],
        "e": [1] * 4,
        "g": ["A"] * 2 + ["B"] * 2,
    }
    plot = mp.plot(data).line("x", "y", group="g", color="black", marker="o")
    spec = plot.errorbar("x", "y", yerr="e", group="g", marker="o").spec
    looks = {"name_0": "A", "color_0": "teal", "marker_0": "o"}
    styles = submit(spec, type="set_series_styles", **looks).theme.series_styles
    assert styles == {"A": SeriesStyleSpec("teal"), "B": SeriesStyleSpec("black")}


def test_series_names_that_differ_only_in_line_breaks_stay_apart():
    plot = mp.plot({"x": [1, 2], "y": [1, 2]})
    plot.line("x", "y", label="A\r\nB", color="red")
    spec = plot.line("x", "y", label="A\nB", color="blue").spec
    fields = {"type": "set_series_styles"}
    for i, row in enumerate(form_data(spec, 0)["series"]):
        fields |= {f"name_{i}": row["key"], f"color_{i}": row["color"]}
    with pytest.raises(ValueError, match="nothing was changed"):
        form_actions(spec, fields)
    after = mp.apply(form_actions(spec, {**fields, "color_1": "teal"}), spec)
    assert after.theme.series_styles == {"A\nB": SeriesStyleSpec("teal")}
    assert [layer.color for layer in after.panels[0].layers] == ["red", None]


def test_points_coloured_by_data_offer_a_marker_but_no_colour():
    data = {"x": [1, 2], "y": [1, 2], "t": [3, 4]}
    plot = mp.plot(data).scatter("x", "y", c="t", label="Sensors")
    (row,) = form_data(plot.spec, 0)["series"]
    assert (row["has_color"], row["has_marker"]) == (False, True)
    looks = {"name_0": "Sensors", "marker_0": "s"}
    styles = submit(plot.spec, type="set_series_styles", **looks).theme.series_styles
    assert styles == {"Sensors": SeriesStyleSpec(marker="s")}
    plot.line("x", "y", label="Sensors")  # a line of that name has a colour
    assert form_data(plot.spec, 0)["series"][0]["has_color"]


def test_changing_one_date_limit_keeps_the_other_exactly():
    spec = mp.plot({"day": ["2024-01-01", "2024-01-09"], "y": [1, 2]})
    spec = spec.line("day", "y").spec
    spec.panels[0].x.temporal = TemporalSpec(timezone="UTC")
    low = math.nextafter(19724.0, math.inf)
    spec.panels[0].x.limits = [low, 19725.0]
    shown = form_data(spec, 0)["dates"]["x"]["limits"]
    assert shown[1] == "2024-01-03"
    after = submit(spec, type="set_limits", axis="x", lo=shown[0], hi="2024-01-04")
    assert after.panels[0].x.limits == [low, 19726.0]


@pytest.mark.parametrize("seconds", [10, 1, 0.01, 1e-5])
def test_a_new_annotation_stays_inside_a_short_time_window(seconds):
    spec = mp.plot({"day": ["2024-01-01", "2024-01-02"], "y": [1, 2]})
    spec = spec.line("day", "y").spec
    axis = spec.panels[0].x
    axis.temporal = TemporalSpec(timezone="+09:00")
    low = 19723 + 10 / 86400
    axis.limits = [low, low + seconds / 86400]
    _, (layout,) = render_preview(spec)
    x, y = layout["form"]["center"]
    added = submit(spec, type="add_layer", layer_type="text", text="a", x=x, y=y)
    at = added.panels[0].layers[-1].at
    assert at is not None and low < at[0] < axis.limits[1]


def test_a_new_annotation_stays_inside_a_narrow_number_window():
    spec = mp.plot({"x": [0, 2], "y": [1, 2]}).line("x", "y").spec
    low, high = 1.0, 1.0 + 1e-15
    spec.panels[0].x.limits = [low, high]
    _, (layout,) = render_preview(spec)
    assert low < float(layout["form"]["center"][0]) < high


def test_an_untouched_column_name_with_a_line_break_stays():
    data = {"x": [1, 2], "y": [1, 2], "std\nerr": [0.1, 0.2], "stderr": [1, 1]}
    spec = mp.plot(data).errorbar("x", "y", yerr="std\nerr").spec
    form = form_data(spec, 0)
    (shown,) = [f["value"] for f in form["layers"][0]["fields"] if f["name"] == "yerr"]
    assert "\n" not in shown and shown in form["columns"]
    fields = {"layer_index": "0", "label_format": "g", "value_labels": "1"}
    after = submit(spec, type="update_layer", yerr=shown, **fields)
    layer = after.panels[0].layers[0]
    assert layer.value_labels and layer.yerr == "std\nerr"
    # The other column, which looks the same without the break, can be chosen.
    after = submit(spec, type="update_layer", yerr="stderr", **fields)
    assert after.panels[0].layers[0].yerr == "stderr"
    new = {"layer_type": "errorbar", "x": "x", "y": "y", "yerr": shown}
    assert submit(spec, type="add_layer", **new).panels[0].layers[1].yerr == "std\nerr"
