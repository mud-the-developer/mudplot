"""What a person sees in the everyday forms of both editors."""

import json
import threading

import mudplot as mp
import pytest
from dashboard.editor_server import make_server
from mudplot.spec import TemporalSpec
from playwright.sync_api import expect

from test_editor_browser import _settle

pytest_plugins = ["test_editor_browser"]


class Front:
    """One editor and the few names in which the two differ."""

    def __init__(self, page, url, rust):
        self.page, self.url, self.rust = page, url, rust

    def spec(self):
        return self.page.request.get(self.url + "/spec.json").json()

    def press(self, name, index=0):
        self.page.get_by_role("button", name=name, exact=True).nth(index).click()
        _settle(self.page)

    def label(self, axis):
        name = f"{axis} label" if self.rust else f"{axis.upper()}-axis label"
        return self.page.get_by_label(name, exact=True)

    def limit(self, axis, side):
        if self.rust:
            return self.page.get_by_label(f"{axis} {side} limit")
        name = f"{side.capitalize()} limit"
        return self.page.get_by_label(name, exact=True).nth("xy".index(axis))

    def apply_limits(self, axis):
        if self.rust:
            self.press(f"Set {axis} limits")
        else:
            self.press("Apply limits", "xy".index(axis))

    def open(self, spec):
        self.page.request.post(self.url + "/open", form={"json": mp.to_json(spec)})
        self.page.goto(self.url)
        _settle(self.page)

    def act(self, kind, **fields):
        """Apply an action the way the JSON form of this page does."""
        form = self.page.locator("form:has(input[name=advanced]) textarea")
        form.evaluate(
            "(e, t) => { e.value = t; }", json.dumps({"type": kind, **fields})
        )
        form.evaluate("e => e.form.requestSubmit()")
        _settle(self.page)

    def select_panel(self, index):
        if self.rust:
            self.page.get_by_label("Active panel (zero-based)").select_option(
                str(index)
            )
            self.press("Select panel")
        else:
            self.page.locator(".panel-btn").nth(index).click()
            _settle(self.page)

    def alert(self):
        return self.page.get_by_role("alert")


def figure():
    data = {
        "load": [0, 1, 2, 0, 1, 2],
        "delay": [3, 4, 6, 2, 3, 4],
        "low": [2, 3, 5, 1, 2, 3],
        "high": [4, 5, 7, 3, 4, 5],
        "method": ["Old"] * 3 + ["New"] * 3,
    }
    plot = mp.plot(data).line("load", "delay", group="method")
    plot.labels(title="Delay by\nmethod", x="Load", y="Delay\n(ms)")
    return plot.tex_size("ieee", columns=1).spec


@pytest.fixture(params=["python", "rust"])
def front(request, browser):
    rust = request.param == "rust"
    server = None
    if rust:
        url, _ = request.getfixturevalue("rust_editor_server")
    else:
        server = make_server(port=0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_address[1]}"
    page = browser.new_page(viewport={"width": 1280, "height": 800})
    page.request.post(url + "/open", form={"json": mp.to_json(figure())})
    page.goto(url)
    _settle(page)
    yield Front(page, url, rust)
    page.close()
    if server is not None:
        server.shutdown()
        server.server_close()


def test_round_sizes_are_accepted_after_a_paper_column_width(front):
    width = front.spec()["size"][0]
    front.page.get_by_label("Height (in)").fill("2.5")
    front.press("Set size")
    assert front.spec()["size"] == [width, 2.5]


def test_a_rejected_edit_is_visible_and_keeps_all_typed_text(front):
    front.label("x").fill("Typed but not applied")
    field = front.limit("y", "lower")
    field.scroll_into_view_if_needed()
    field.fill("0")
    front.apply_limits("y")
    expect(front.alert()).to_be_in_viewport()
    expect(front.alert()).to_contain_text("both lower and upper limits are required")
    expect(front.limit("y", "lower")).to_have_value("0")
    expect(front.label("x")).to_have_value("Typed but not applied")
    # A later success elsewhere removes the message but not the text.
    front.label("y").fill("Delay")
    front.label("y").press("Enter")
    _settle(front.page)
    expect(front.alert()).to_have_count(0)
    expect(front.limit("y", "lower")).to_have_value("0")
    expect(front.label("x")).to_have_value("Typed but not applied")
    panel = front.spec()["panels"][0]
    assert panel["y"]["label"] == "Delay" and panel["x"]["label"] == "Load"


def test_text_typed_over_a_changed_value_is_set_aside_not_applied(front):
    front.label("x").fill("Mine")
    action = {"type": "SetAxisLabel", "axis": "x", "text": "Theirs"}
    form = {"json": json.dumps(action)}
    front.page.request.post(front.url + "/action/raw", form=form)
    front.label("y").fill("Delay")
    front.label("y").press("Enter")
    _settle(front.page)
    expect(front.label("x")).to_have_value("Theirs")
    notice = front.page.locator(".notice")
    expect(notice).to_contain_text("Your text was not applied")
    expect(notice.locator("textarea")).to_have_value("Mine")


def test_line_breaks_survive_other_edits_and_shift_enter_adds_one(front):
    title = front.page.get_by_label("Panel title", exact=True)
    expect(title).to_have_value("Delay by\nmethod")
    name = "Title citation" if front.rust else "Citation key (optional)"
    front.page.get_by_label(name, exact=True).first.fill("key")
    title.press("Enter")
    _settle(front.page)
    panel = front.spec()["panels"][0]
    assert (panel["title"], panel["title_citation"]) == ("Delay by\nmethod", "key")
    front.label("x").fill("Offered load")
    front.label("x").press("End")
    front.label("x").press("Shift+Enter")
    front.label("x").press_sequentially("(%)")
    front.label("x").press("Enter")
    _settle(front.page)
    assert front.spec()["panels"][0]["x"]["label"] == "Offered load\n(%)"


def test_a_stopped_server_and_a_too_large_file_say_so(front, tmp_path):
    page = front.page
    before = front.spec()
    front.label("x").fill("Keep me")
    page.route("**/control/**", lambda route: route.abort())
    page.route("**/action", lambda route: route.abort())
    front.label("x").press("Enter")
    expect(front.alert()).to_contain_text("The editor did not answer")
    expect(front.alert()).to_be_in_viewport()
    expect(front.label("x")).to_have_value("Keep me")
    page.unroute("**/control/**")
    page.unroute("**/action")
    box = page.locator('form[hx-post="/open"] textarea')
    # Quotes grow threefold in transit, so this passes 16 MB only when sent.
    box.evaluate("area => { area.value = '\"'.repeat(6e6); }")
    page.locator('form[hx-post="/open"]').evaluate("form => form.requestSubmit()")
    expect(front.alert()).to_contain_text("accepts at most 16 MB")
    expect(front.alert()).to_have_count(1)
    assert box.evaluate("area => area.value.length") == 6_000_000
    assert front.spec() == before
    if not front.rust:
        large = tmp_path / "large.json"
        large.write_bytes(b" " * (16 * 1024 * 1024 + 1))
        page.locator("#spec-file").set_input_files(str(large))
        expect(front.alert()).to_contain_text("This is 16.0 MB")


def test_legend_form_shows_and_changes_the_current_legend(front):
    page = front.page
    page.get_by_role("combobox", name="Legend location", exact=True).select_option(
        "outside right"
    )
    page.get_by_label("Legend title", exact=True).fill("Method")
    page.get_by_label("Legend frame", exact=True).check()
    front.press("Apply legend")
    expect(page.get_by_label("Legend frame", exact=True)).to_be_checked()
    page.get_by_label("Show legend").uncheck()
    front.press("Apply legend")
    legend = front.spec()["panels"][0]["legend"]
    assert legend["location"] == "outside right" and legend["title"] == "Method"
    assert legend["frame"] is True and legend["show"] is False


def test_panel_tags_are_shown_changed_removed_and_undone(front):
    page = front.page
    style = page.get_by_label("Tag style")
    expect(style).to_have_value("")
    before = front.spec()
    style.select_option("(a)")
    page.get_by_label("Tag position").select_option("below")
    front.press("Apply tags")
    tagged = front.spec()
    assert tagged["panel_tags"] == {"style": "(a)", "position": "below", "bold": False}
    assert tagged["auto_label_panels"] is True
    page.reload()
    _settle(page)
    expect(style).to_have_value("(a)")
    expect(page.get_by_label("Tag position")).to_have_value("below")
    page.get_by_label("Bold tags").check()
    front.press("Apply tags")
    assert front.spec()["panel_tags"]["bold"] is True
    style.select_option("")
    front.press("Apply tags")
    assert front.spec() == before
    front.press("Undo")
    expect(page.get_by_label("Bold tags")).to_be_checked()
    front.press("Undo")
    assert front.spec() == tagged
    front.press("Undo")
    assert front.spec() == before


def test_automatic_tags_of_an_older_file_are_shown(front):
    action = json.dumps({"type": "SetAutoLabel", "enabled": True})
    front.page.request.post(front.url + "/action/raw", form={"json": action})
    front.page.reload()
    _settle(front.page)
    expect(front.page.get_by_label("Tag style")).to_have_value("a)")
    expect(front.page.get_by_label("Bold tags")).to_be_checked()


def test_shared_legend_is_shown_changed_removed_and_undone(front):
    page = front.page
    before = front.spec()
    link = page.get_by_role("link", name="Shared legend")
    expect(link).to_have_count(0)
    title = page.get_by_label("Shared legend title")
    title.fill("Method")
    front.press("Apply shared legend")
    expect(front.alert()).to_contain_text("One legend for all panels")
    expect(title).to_have_value("Method")
    page.get_by_label("One legend for all panels").check()
    front.press("Apply shared legend")
    shared = front.spec()
    assert shared["shared_legend"]["title"] == "Method"
    page.reload()
    _settle(page)
    expect(page.get_by_label("One legend for all panels")).to_be_checked()
    expect(title).to_have_value("Method")
    link.click()
    expect(page.get_by_role("heading", name="Shared legend")).to_be_in_viewport()
    location = page.get_by_label("Shared legend location")
    location.select_option("outside right")
    page.get_by_label("Shared legend frame").check()
    front.press("Apply shared legend")
    changed = front.spec()["shared_legend"]
    assert changed["location"] == "outside right" and changed["frame"] is True
    page.get_by_label("One legend for all panels").uncheck()
    front.press("Apply shared legend")
    assert front.spec() == before
    front.press("Undo")
    expect(location).to_have_value("outside right")
    front.press("Undo")
    assert front.spec() == shared


def test_dragged_legend_can_return_to_its_location(front):
    action = {"type": "UpdateLegend", "params": {"bbox_to_anchor": [0.5, 0.5]}}
    form = {"json": json.dumps(action)}
    front.page.request.post(front.url + "/action/raw", form=form)
    front.page.reload()
    _settle(front.page)
    front.press("Reset position")
    assert front.spec()["panels"][0]["legend"]["bbox_to_anchor"] is None
    expect(front.page.get_by_role("button", name="Reset position")).to_have_count(0)


def test_series_looks_by_name_survive_other_edits(front):
    page = front.page
    page.get_by_label("Pick the colour of New").fill("#c2410c")
    expect(page.get_by_label("Colour of New", exact=True)).to_have_value("#c2410c")
    page.get_by_label("Marker of New").select_option("D")
    front.label("x").fill("Load (%)")
    front.label("x").press("Enter")
    _settle(page)
    expect(page.get_by_label("Marker of New")).to_have_value("D")
    front.press("Apply series looks")
    styles = front.spec()["theme"]["series_styles"]
    assert styles == {"New": {"color": "#c2410c", "marker": "D"}}


def test_band_form_asks_for_its_columns_and_draws_it(front):
    page = front.page
    form = page.locator("form").filter(has=page.get_by_label("Lower column"))
    form = form.filter(has=page.get_by_label("Layer type")).first
    expect(form.get_by_label("Lower column")).to_be_hidden()
    form.get_by_label("Layer type").select_option("band")
    expect(form.get_by_label("y column", exact=True)).to_be_hidden()
    for label, column in (
        ("x column", "load"),
        ("Lower column", "low"),
        ("Upper column", "high"),
        ("group column (optional)", "method"),
    ):
        form.get_by_label(label, exact=True).fill(column)
    form.get_by_role("button", name="Add layer").click()
    _settle(page)
    expect(front.alert()).to_have_count(0)
    layer = front.spec()["panels"][0]["layers"][-1]
    assert (layer["type"], layer["y"], layer["y2"]) == ("band", "low", "high")


def test_quick_edit_sets_value_labels_and_sizing_is_stored(front):
    page = front.page
    page.get_by_text("Quick edit layer 0").click()
    page.get_by_label("Value labels").check()
    page.get_by_label("Number format").fill(".1f")
    front.press("Update layer 0")
    layer = front.spec()["panels"][0]["layers"][0]
    assert (layer["value_labels"], layer["label_format"]) == (True, ".1f")
    page.get_by_label("Sizing policy").select_option("smart")
    front.press("Apply sizing")
    assert front.spec()["layout_policy"] == "smart"


def test_panels_are_named_before_a_smaller_grid_drops_them(front):
    page = front.page
    before = front.spec()
    columns = page.get_by_label("Columns", exact=True)
    columns.fill("2")
    front.press("Set grid")
    form = {"type": "SetTitle", "text": "Loss", "panel": 1}
    page.request.post(front.url + "/action/raw", form={"json": json.dumps(form)})
    page.reload()
    _settle(page)
    confirm = page.get_by_label("Remove panel 1 “Loss” (no layers)")
    expect(confirm).to_have_count(0)
    columns.fill("1")
    expect(confirm).to_be_visible()
    front.press("Set grid")
    expect(front.alert()).to_contain_text("no room for panel 1 “Loss”")
    expect(columns).to_have_value("1")
    assert len(front.spec()["panels"]) == 2
    confirm.check()
    front.press("Set grid")
    assert len(front.spec()["panels"]) == 1
    assert front.spec()["panels"][0]["layers"] == before["panels"][0]["layers"]
    front.press("Undo")
    assert len(front.spec()["panels"]) == 2


def test_reset_can_be_undone(front):
    before = front.spec()
    front.press("Reset")
    assert front.spec() != before
    front.press("Undo")
    assert front.spec() == before


def test_date_axis_limits_are_typed_and_shown_as_dates(front):
    plot = mp.plot({"day": ["2024-01-01", "2024-01-09"], "y": [1, 2]})
    spec = plot.line("day", "y").spec.to_dict()
    spec["panels"][0]["x"]["temporal"] = {"timezone": "UTC"}
    front.page.request.post(front.url + "/open", form={"json": json.dumps(spec)})
    front.page.reload()
    _settle(front.page)
    front.limit("x", "lower").fill("2024-01-02")
    front.limit("x", "upper").fill("2024-01-05T12:00")
    front.apply_limits("x")
    assert front.spec()["panels"][0]["x"]["limits"] == [19724, 19727.5]
    expect(front.limit("x", "lower")).to_have_value("2024-01-02")
    expect(front.limit("x", "upper")).to_have_value("2024-01-05T12:00")


def test_the_page_follows_an_editor_that_was_started_again(browser):
    first, second = make_server(port=0), make_server(port=0)
    for server in (first, second):
        threading.Thread(target=server.serve_forever, daemon=True).start()
    page = browser.new_page()
    try:
        old, new = (f"http://127.0.0.1:{s.server_address[1]}" for s in (first, second))
        page.goto(old)
        for text in ("one", "two"):
            page.get_by_label("Suptitle", exact=True).fill(text)
            page.get_by_label("Suptitle", exact=True).press("Enter")
            _settle(page)

        def restarted(route):
            headers = {"HX-Request": "true"}
            route.fulfill(
                response=route.fetch(url=new + "/action", headers=headers),
            )

        page.route("**/action", restarted)
        for _ in range(2):  # the first answer only shows the empty new figure
            page.get_by_label("Suptitle", exact=True).fill("three")
            page.get_by_label("Suptitle", exact=True).press("Enter")
            _settle(page)
        expect(page.get_by_text("Action history · 1 actions")).to_be_visible()
    finally:
        page.close()
        for server in (first, second):
            server.shutdown()
            server.server_close()


def two_panels():
    plot = mp.plot({"x": [1, 2], "y": [1, 2]}).mosaic([["A", "B"]])
    return plot.line("x", "y").line("x", "y", panel=1)


def test_text_for_a_new_layer_or_note_stays_with_its_panel(front):
    front.open(two_panels().spec)
    note = front.page.get_by_role("textbox", name="Text", exact=True)
    column = front.page.get_by_label("x column", exact=True)
    note.fill("Peak")
    column.fill("x")
    front.select_panel(1)
    expect(note).to_have_value("")
    expect(column).to_have_value("")
    front.select_panel(0)
    expect(note).to_have_value("Peak")
    expect(column).to_have_value("x")


def test_typed_text_follows_its_panel_and_outlives_it_as_a_note(front):
    front.open(two_panels().spec)
    front.label("x").fill("Time")
    front.act("ReorderPanels", panel_ids=["B", "A"])
    expect(front.label("x")).to_have_value("Time")
    front.select_panel(0)
    expect(front.label("x")).to_have_value("")
    front.act("RemovePanel", panel_id="A")
    expect(front.label("x")).to_have_value("")
    notice = front.page.locator(".notice textarea")
    expect(notice).to_have_count(1)
    expect(notice).to_have_value("Time")


def test_quick_edits_stay_with_their_layer(front):
    plot = mp.plot({"x": [1, 2], "y": [1, 2]})
    for label in ("one", "two", "three"):
        plot.line("x", "y", label=label)
    front.open(plot.spec)
    page = front.page
    for index in (0, 1):
        page.get_by_text(f"Quick edit layer {index}").click()
    labels = page.get_by_role("checkbox", name="Value labels")
    formats = page.get_by_label("Number format")
    labels.nth(0).check()
    formats.nth(1).fill(".2f")
    # Another form of the same layer changes its colour, not the typed text.
    page.get_by_label("Colour of two", exact=True).fill("teal")
    front.press("Apply series looks")
    expect(labels.nth(0)).to_be_checked()
    expect(formats.nth(1)).to_have_value(".2f")
    front.act("RemoveLayer", layer_index=0)
    expect(labels.nth(0)).not_to_be_checked()
    expect(formats.nth(0)).to_have_value(".2f")
    expect(formats.nth(1)).to_have_value("g")
    notice = page.locator(".notice label")
    expect(notice).to_contain_text("Value labels")
    expect(notice.locator("textarea")).to_have_value("on")


def test_typing_goes_on_while_a_form_is_applied(front):
    page = front.page
    held = []
    page.route("**/action", held.append)
    page.route("**/control/**", held.append)
    title = page.get_by_label("Panel title", exact=True)
    title.fill("Delay")
    title.press("Enter")
    page.wait_for_timeout(100)
    if front.rust:  # this editor takes no typing until the reply is there
        expect(title).to_be_disabled()
    else:
        page.keyboard.type(" and loss")
    held[0].continue_()
    _settle(page)
    assert front.spec()["panels"][0]["title"] == "Delay"
    if front.rust:
        expect(title).to_have_value("Delay")
        return
    expect(title).to_have_value("Delay and loss")
    page.keyboard.type(" rate")
    title.press("Enter")
    page.wait_for_timeout(100)
    title.fill("Delay")  # back to the value before this request
    held[1].continue_()
    _settle(page)
    assert front.spec()["panels"][0]["title"] == "Delay and loss rate"
    expect(title).to_have_value("Delay")
    title.press("Enter")
    page.wait_for_timeout(100)
    held[2].continue_()
    _settle(page)
    assert front.spec()["panels"][0]["title"] == "Delay"
    expect(page.locator(".unapplied, .notice")).to_have_count(0)


def test_typing_goes_on_in_a_layer_form_that_renames_its_layer(front):
    if front.rust:
        pytest.skip("this editor takes no typing until the reply is there")
    front.open(mp.plot({"x": [1, 2], "y": [1, 2]}).line("x", "y", label="a").spec)
    page = front.page
    held = []
    page.route("**/action", held.append)
    page.get_by_text("Quick edit layer 0").click()
    label = page.get_by_label("Legend label", exact=True)
    label.fill("Old")
    label.press("Enter")
    page.wait_for_timeout(100)
    page.keyboard.type(" method")
    held[0].continue_()
    _settle(page)
    assert front.spec()["panels"][0]["layers"][0]["label"] == "Old"
    expect(label).to_have_value("Old method")
    expect(label).to_be_focused()


def test_consent_to_remove_panels_covers_only_the_named_ones(front):
    plot = mp.plot({"x": [1, 2], "y": [1, 2]}).layout(1, 3)
    for panel in range(3):
        plot.line("x", "y", panel=panel)
    front.open(plot.spec)
    page = front.page
    columns = page.get_by_label("Columns", exact=True)
    consent = page.locator(".grid-loss input")
    columns.fill("2")
    consent.check()
    columns.fill("1")
    expect(consent).not_to_be_checked()
    consent.check()
    front.label("y").fill("Loss")
    front.label("y").press("Enter")
    _settle(page)
    expect(columns).to_have_value("1")
    expect(consent).not_to_be_checked()
    front.press("Set grid")
    expect(front.alert()).to_contain_text("no room for panel 1")
    assert len(front.spec()["panels"]) == 3


def test_consent_to_remove_panels_never_reaches_another_figure(front):
    front.open(two_panels().spec)
    page = front.page
    page.get_by_label("Columns", exact=True).fill("1")
    page.locator(".grid-loss input").check()
    other = mp.to_json(two_panels().suptitle("Other").spec)
    page.request.post(front.url + "/open", form={"json": other})
    front.press("Set grid")
    expect(front.alert()).to_contain_text("hanged")
    assert len(front.spec()["panels"]) == 2


def test_dates_typed_for_an_older_clock_are_refused(front):
    plot = mp.plot({"day": ["2024-01-01", "2024-01-09"], "y": [1, 2]})
    spec = plot.line("day", "y").date_axis("x", timezone="UTC").spec
    front.open(spec)
    front.limit("x", "lower").fill("2024-01-02")
    front.limit("x", "upper").fill("2024-01-05")
    spec.panels[0].x.temporal = TemporalSpec(timezone="+09:00")
    front.page.request.post(front.url + "/open", form={"json": mp.to_json(spec)})
    front.apply_limits("x")
    expect(front.alert()).to_contain_text("hanged")
    assert front.spec()["panels"][0]["x"]["limits"] is None


def test_bibliography_waits_for_its_own_check(front):
    page = front.page
    page.get_by_text("Publication preflight", exact=True).click()
    source = page.locator("textarea[name=bib]")
    source.fill("@article{a, title={A}}")
    front.label("x").fill("Time")
    front.label("x").press("Enter")
    _settle(page)
    expect(source).to_have_value("@article{a, title={A}}")
    front.select_panel(0) if front.rust else front.press("Apply sizing")
    expect(source).to_have_value("@article{a, title={A}}")
    front.press("Run preflight")
    if not front.rust:
        page.goto(front.url)
    expect(source).to_have_value("")


def test_changing_the_layer_kind_replaces_only_the_untouched_sample(front):
    page = front.page
    box = page.locator("textarea[data-sample]")
    form = page.locator("form:has(textarea[data-sample])")
    kind = form.locator("select[name=layer_type]")
    if not front.rust:
        page.get_by_text("Add any layer", exact=True).click()
    sample = box.input_value()
    kind.select_option("errorbar")
    assert json.loads(box.input_value())["yerr"] == "error"
    kind.select_option("line")
    expect(box).to_have_value(sample)
    mine = '{"x": "load", "y": "delay", "yerr": "low"}'
    box.fill(mine)
    form.get_by_role("button", name="Add layer").click()
    _settle(page)
    expect(front.alert()).to_contain_text("yerr")
    kind.select_option("errorbar")
    expect(box).to_have_value(mine)


def test_points_coloured_by_data_have_no_colour_field(front):
    plot = mp.plot({"x": [1, 2], "y": [1, 2], "t": [3, 4]})
    front.open(plot.scatter("x", "y", c="t", label="Sensors").spec)
    expect(front.page.get_by_label("Marker of Sensors")).to_be_visible()
    expect(front.page.get_by_label("Colour of Sensors")).to_have_count(0)
    front.page.get_by_label("Marker of Sensors").select_option("s")
    front.press("Apply series looks")
    styles = front.spec()["theme"]["series_styles"]
    assert styles["Sensors"]["marker"] == "s"
