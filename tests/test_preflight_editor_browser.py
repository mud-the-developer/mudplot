"""Publication findings must lead to the right editable item, not its label."""

import json
from pathlib import Path

import mudplot as mp
import pytest
from mudplot.spec import LayerSpec

pytest.importorskip("playwright")
from playwright.sync_api import expect

from test_editor_browser import _settle, _spec

pytest_plugins = ["test_editor_browser"]

BIB = '@article{left, title="Left"}\n@article{right, title="Right"}'


def _figure():
    left = {
        "type": "line",
        "x": "x",
        "y": "a",
        "label": "Same",
        "citation": "left",
        "href": "https://example.org/left",
    }
    right = {**left, "y": "b", "citation": "typo", "href": "https://example.org/right"}
    return mp.FigureSpec.from_dict(
        {
            "data": {"columns": {"x": [1, 2, 3], "a": [2, 3, 1], "b": [1, 3, 4]}},
            "size": [6.5, 2.75],
            "dpi": 100,
            "panels": [{"layers": [left]}, {"layers": [left, right]}],
        }
    )


def _open_details(page, key):
    section = page.locator(f'details[data-key="{key}"]')
    if section.get_attribute("open") is None:
        section.locator(":scope > summary").press("Enter")
    return section


def _open_file(page, path):
    section = _open_details(page, "open")
    page.locator("#spec-file").set_input_files(str(path))
    expect(page.locator("#spec-json")).to_have_value(path.read_text(encoding="utf-8"))
    section.get_by_role("button", name="Open figure").press("Enter")
    _settle(page)


def _preflight(page):
    section = _open_details(page, "preflight")
    section.get_by_label("BibTeX source (optional)").fill(BIB)
    section.get_by_role("button", name="Run preflight").press("Enter")
    expect(page.get_by_role("heading", name="Publication preflight")).to_be_visible()
    expect(page.get_by_text("BibTeX keys checked.", exact=False)).to_be_visible()


def test_duplicate_label_finding_repair_download_and_reopen(editor, tmp_path):
    page, url = editor
    source = tmp_path / "source.mplot.json"
    output = tmp_path / "fixed.mplot.json"
    original = _figure()
    mp.save_spec(original, source)
    _open_file(page, source)
    _preflight(page)
    finding = page.locator('li[data-code="bib-missing"]')
    expect(finding).to_have_count(1)
    expect(finding).to_contain_text("typo")
    assert _spec(url) == original.to_dict()
    locate = finding.get_by_role(
        "button",
        name="Find in editor: Panel 1 · layer 1 · legend entry 1",
        exact=True,
    )
    finding.screenshot(path=tmp_path / "finding.png")
    locate.press("Enter")
    field = page.get_by_label("Replace layer 1 · full typed action JSON")
    expect(field).to_be_focused()
    replacement = json.loads(field.input_value())
    assert replacement["layer"]["href"] == "https://example.org/right"
    replacement["layer"]["citation"] = "right"
    field.fill(json.dumps(replacement))
    layer_controls = page.locator('details[data-key="replace-layer-1-1"]')
    layer_controls.get_by_role("button", name="Replace layer").press("Enter")
    _settle(page)
    with page.expect_download() as download:
        page.get_by_role("link", name="Spec (.json)", exact=True).click()
    download.value.save_as(output)
    expected = original.to_dict()
    expected["panels"][1]["layers"][1]["citation"] = "right"
    assert mp.load_spec(output, strict_fields=True).to_dict() == expected
    assert mp.load_spec(source) == original
    _open_file(page, output)
    _preflight(page)
    expect(page.locator('li[data-code="bib-missing"]')).to_have_count(0)
    assert _spec(url) == expected


def test_stale_report_does_not_locate_a_replaced_figure(editor, browser):
    page, url = editor
    other = browser.new_page()
    try:
        _preflight(page)
        other.goto(url)
        other.get_by_role("button", name="Reset", exact=True).press("Enter")
        _settle(other)
        with page.expect_response(
            lambda r: r.url == url + "/preflight/locate"
        ) as reply:
            locate = page.get_by_role("button", name="Find in editor:", exact=False)
            locate.first.press("Enter")
        assert reply.value.status == 409
        expect(page.get_by_text("This report is stale.", exact=False)).to_be_visible()
        assert _spec(url) == mp.FigureSpec().to_dict()
    finally:
        other.close()


def test_reopen_released_terminal_figure_preserves_observations_and_axes(editor):
    page, url = editor
    path = (
        Path(__file__).resolve().parents[1] / "docs/images/terminal-scatter.mplot.json"
    )
    _open_file(page, path)
    assert _spec(url) == mp.load_spec(path).to_dict()


def test_strict_open_preserves_figure_and_draft_until_corrected(editor):
    page, url = editor
    previous = _spec(url)
    preview_src = page.locator(".preview-wrap img").get_attribute("src")
    preview = page.request.get(url + preview_src).body()
    raw = _figure().to_dict()
    raw.pop("version")
    layer = raw["panels"][1]["layers"][1]
    layer["lable"] = "not a label"
    text = "\n" + json.dumps(raw, indent=2)
    section = _open_details(page, "open")
    expect(section.get_by_role("checkbox")).to_have_count(0)
    expect(section).to_contain_text("Unknown model fields are rejected.")
    box = section.locator("#spec-json")
    box.fill(text)
    section.get_by_role("button", name="Open figure").press("Enter")
    _settle(page)
    expect(page.get_by_role("alert")).to_contain_text(
        "unknown field: panels[1].layers[1].lable"
    )
    expect(box).to_have_value(text)
    assert _spec(url) == previous
    expect(page.locator(".preview-wrap img")).to_have_attribute("src", preview_src)
    assert page.request.get(url + preview_src).body() == preview
    page.get_by_role("button", name="Undo", exact=True).press("Enter")
    _settle(page)
    assert not _spec(url)["panels"][0]["layers"]
    page.get_by_role("button", name="Redo", exact=True).press("Enter")
    _settle(page)
    assert _spec(url) == previous
    del layer["lable"]
    box.fill(json.dumps(raw))
    section.get_by_role("button", name="Open figure").press("Enter")
    _settle(page)
    expect(page.get_by_role("alert")).to_have_count(0)
    assert _spec(url) == _figure().to_dict()


def test_advanced_raw_action_keeps_rejected_draft_and_undo(editor):
    page, url = editor
    before = _spec(url)
    section = _open_details(page, "advanced")
    box = section.locator("textarea")
    submit = section.get_by_role("button", name="Dispatch JSON action")
    columns = {
        **before["data"]["columns"],
        "free-form / diagnostics": [1] * len(before["data"]["columns"]["x"]),
    }
    box.fill(json.dumps({"type": "SetData", "columns": columns}))
    submit.press("Enter")
    _settle(page)
    expect(page.get_by_role("alert")).to_have_count(0)
    changed = _spec(url)
    assert changed["data"]["columns"] == columns
    src = page.locator(".preview-wrap img").get_attribute("src")
    preview = page.request.get(url + src).body()

    draft = json.dumps(
        {
            "type": "AddLayer",
            "layer": {"type": "line", "x": "x", "y": "y", "lable": "bad"},
        },
        indent=2,
    )
    box.fill(draft)
    submit.press("Enter")
    _settle(page)
    expect(page.get_by_role("alert")).to_contain_text("unknown field: layer.lable")
    expect(box).to_have_value(draft)
    assert _spec(url) == changed
    expect(page.locator(".preview-wrap img")).to_have_attribute("src", src)
    assert page.request.get(url + src).body() == preview
    page.get_by_role("button", name="Undo", exact=True).press("Enter")
    _settle(page)
    assert _spec(url) == before


def _open_second_panel(page, tmp_path):
    path = tmp_path / "two-panels.mplot.json"
    mp.save_spec(_figure(), path)
    _open_file(page, path)
    page.get_by_role("group", name="Active panel").get_by_role(
        "button", name="1:", exact=False
    ).press("Enter")
    _settle(page)


def _preview(page, url):
    src = page.locator(".preview-wrap img").get_attribute("src")
    return src, page.request.get(url + src).body()


def _expect_history(page, count):
    expect(page.locator('details[data-key="history"] > summary')).to_have_text(
        f"Action history · {count} actions"
    )


def test_replace_layer_keeps_only_origin_draft_and_can_repair(editor, tmp_path):
    page, url = editor
    _open_second_panel(page, tmp_path)
    neighbor = _open_details(page, "replace-layer-1-0")
    neighbor_box = neighbor.locator("textarea")
    neighboring_action = json.loads(neighbor_box.input_value())
    neighboring_action["layer"]["label"] = "Neighbor edited separately"
    neighbor_box.fill(json.dumps(neighboring_action))
    neighbor.get_by_role("button", name="Replace layer").press("Enter")
    _settle(page)
    neighbor_value = neighbor_box.input_value()
    before = _spec(url)
    assert before["panels"][1]["layers"][0]["label"] == "Neighbor edited separately"
    preview = _preview(page, url)

    section = _open_details(page, "replace-layer-1-1")
    box = section.locator("textarea")
    submit = section.get_by_role("button", name="Replace layer")
    corrected = json.loads(box.input_value())
    corrected["layer"]["label"] = "Repaired layer"
    invalid = {
        **corrected,
        "panel": 0,
        "layer_index": 0,
        "layer": {**corrected["layer"], "lable": '</textarea> <& "café"'},
    }
    out_of_bounds = {**corrected, "layer_index": 99}
    for draft, error in (
        ("", "Expecting value"),
        ("\n\n" + json.dumps(invalid, indent=2, ensure_ascii=False), "layer.lable"),
        (json.dumps(out_of_bounds), "layer_index must name an existing"),
    ):
        box.fill(draft)
        submit.press("Enter")
        _settle(page)
        expect(page.get_by_role("alert")).to_contain_text(error)
        expect(box).to_be_visible()
        expect(box).to_have_value(draft)
        expect(neighbor_box).to_have_value(neighbor_value)
        expect(page.locator('details[data-key="advanced"] textarea')).to_have_value("")
        assert _spec(url) == before
        assert _preview(page, url) == preview
        _expect_history(page, 1)

    expected = _spec(url)
    expected["panels"][1]["layers"][1]["label"] = "Repaired layer"
    box.fill(json.dumps(corrected))
    submit.press("Enter")
    _settle(page)
    expect(page.get_by_role("alert")).to_have_count(0)
    assert _spec(url) == expected
    _expect_history(page, 2)
    page.get_by_role("button", name="Undo", exact=True).press("Enter")
    _settle(page)
    assert _spec(url) == before
    _expect_history(page, 1)


def test_add_any_layer_keeps_kind_and_exact_draft_and_can_repair(editor, tmp_path):
    page, url = editor
    _open_second_panel(page, tmp_path)
    before = _spec(url)
    preview = _preview(page, url)
    replacement = page.locator("#edit-layer-1-1")
    canonical = replacement.input_value()
    section = _open_details(page, "all-layers")
    box = section.locator("textarea")
    kind = section.get_by_role("combobox", name="Layer type")
    submit = section.get_by_role("button", name="Add layer")
    expect(kind.locator('option[value="hline"]')).to_have_text(
        "hline — required: value"
    )
    kind.select_option("hline")
    for draft, error in (
        ("", "must be valid JSON"),
        ('\n\n{"value": 1, "label": "</textarea> <& café"', "must be valid JSON"),
        ('\n{"value": 1, "references": {"row": {"citaiton": "paper"}}}', "citaiton"),
    ):
        box.fill(draft)
        submit.press("Enter")
        _settle(page)
        expect(page.get_by_role("alert")).to_contain_text(error)
        expect(box).to_be_visible()
        expect(box).to_have_value(draft)
        expect(kind).to_have_value("hline")
        expect(replacement).to_have_value(canonical)
        assert _spec(url) == before
        assert _preview(page, url) == preview
        _expect_history(page, 0)

    layer = {"type": "hline", "value": 1.5, "label": "Threshold"}
    box.fill(json.dumps({"value": layer["value"], "label": layer["label"]}))
    submit.press("Enter")
    _settle(page)
    expect(page.get_by_role("alert")).to_have_count(0)
    expected = _spec(url)
    added = expected["panels"][1]["layers"].pop()
    assert added == LayerSpec.from_dict(layer).to_dict()
    assert expected == before
    _expect_history(page, 1)
    page.get_by_role("button", name="Undo", exact=True).press("Enter")
    _settle(page)
    assert _spec(url) == before
    _expect_history(page, 0)


@pytest.mark.parametrize("form", ["replace-layer-0-0", "all-layers"])
def test_stale_layer_draft_is_read_only_without_rebinding(editor, browser, form):
    page, url = editor
    section = _open_details(page, form)
    box = section.locator("textarea")
    default_text = box.input_value()
    if form == "all-layers":
        kind = section.get_by_role("combobox", name="Layer type")
        default_kind = kind.input_value()
        kind.select_option("hline")
        draft = '\n{"value": 1, "label": "Stale <& layer"}'
        button = "Add layer"
    else:
        old_action = json.loads(box.input_value())
        old_action["layer"]["label"] = "Stale <& layer"
        draft = "\n" + json.dumps(old_action, indent=2)
        button = "Replace layer"
    box.fill(draft)

    other = browser.new_page()
    try:
        other.goto(url)
        current = _open_details(other, "replace-layer-0-0")
        edit = current.locator("textarea")
        action = json.loads(edit.input_value())
        action["layer"]["label"] = "Current layer"
        edit.fill(json.dumps(action))
        current.get_by_role("button", name="Replace layer").press("Enter")
        _settle(other)
        canonical = edit.input_value()
        before = _spec(url)
        assert before["panels"][0]["layers"][0]["label"] == "Current layer"
        preview = _preview(other, url)
    finally:
        other.close()

    section.get_by_role("button", name=button).press("Enter")
    _settle(page)
    expect(page.get_by_role("alert")).to_contain_text("Figure changed")
    rejected = page.get_by_label("Rejected layer draft (read-only)")
    expect(rejected).to_have_count(1)
    expect(rejected).to_be_visible()
    expect(rejected).to_have_value(draft)
    expect(rejected).not_to_be_editable()
    assert rejected.evaluate("(element) => element.form === null")
    expect(page.locator("#edit-layer-0-0")).to_have_value(canonical)
    if form == "all-layers":
        expect(box).to_have_value(default_text)
        expect(kind).to_have_value(default_kind)
        expect(page.get_by_text("Submitted layer type: hline")).to_be_visible()
    else:
        expect(box).to_have_value(canonical)
    assert _spec(url) == before
    assert _preview(page, url) == preview
    _expect_history(page, 3)
    page.reload()
    expect(page.get_by_label("Rejected layer draft (read-only)")).to_have_count(0)


def test_failed_simple_add_forms_keep_everything_typed(editor):
    page, url = editor
    before = _spec(url)
    preview = _preview(page, url)
    series = page.locator(".panel").filter(
        has=page.get_by_role("heading", name="Add layer", exact=True)
    )
    annotation = page.locator(".panel").filter(
        has=page.get_by_role("heading", name="Add text / annotation", exact=True)
    )
    series_kind = series.get_by_role("combobox", name="Layer type")
    annotation_kind = annotation.get_by_role("combobox", name="Kind")
    series_kind.select_option("scatter")
    label = '</textarea> <& "series"'
    fields = {
        "x column": "missing",
        "y column": "y",
        "group column (optional)": "series",
        "Legend label (optional)": label,
        "Citation key (optional)": "cite",
        "Link (optional)": "https://example.org/?x=1&y=2",
    }
    for name, value in fields.items():
        series.get_by_label(name, exact=True).fill(value)
    series.get_by_role("button", name="Add layer").press("Enter")
    _settle(page)
    expect(page.get_by_role("alert")).to_contain_text("missing")
    expect(series_kind).to_have_value("scatter")
    for name, value in fields.items():
        expect(series.get_by_label(name, exact=True)).to_have_value(value)
    expect(annotation_kind).to_have_value("text")
    expect(annotation.get_by_label("Text", exact=True)).to_have_value("")
    # The middle of the drawn 0 to 10 range, not the corner at zero.
    expect(annotation.get_by_label("x", exact=True)).to_have_value("5")
    _expect_history(page, 2)

    annotation_kind.select_option("annotate")
    annotation.get_by_label("Text", exact=True).fill("Recover <& this")
    annotation.get_by_label("x", exact=True).fill("")
    annotation.get_by_label("y", exact=True).fill("0.5")
    annotation.get_by_role("button", name="Add annotation").press("Enter")
    _settle(page)
    expect(page.get_by_role("alert")).to_contain_text("x must be a number")
    expect(annotation_kind).to_have_value("annotate")
    expect(annotation.get_by_label("Text", exact=True)).to_have_value("Recover <& this")
    expect(annotation.get_by_label("x", exact=True)).to_have_value("")
    expect(annotation.get_by_label("y", exact=True)).to_have_value("0.5")
    expect(series_kind).to_have_value("scatter")
    for name, value in fields.items():
        expect(series.get_by_label(name, exact=True)).to_have_value(value)
    assert _spec(url) == before
    assert _preview(page, url) == preview
    _expect_history(page, 2)


@pytest.mark.parametrize(
    ("section_key", "button", "action_path"),
    [
        ("replace-layer-0-0", "Replace layer", "/action/raw"),
        ("all-layers", "Add layer", "/action"),
    ],
)
def test_native_layer_posts_reopen_the_rejected_form(
    browser, editor, section_key, button, action_path
):
    _, url = editor
    context = browser.new_context(java_script_enabled=False)
    try:
        page = context.new_page()
        page.goto(url)
        before = _spec(url)
        section = _open_details(page, section_key)
        box = section.locator("textarea")
        kind = section.get_by_role("combobox", name="Layer type")
        if section_key == "all-layers":
            kind.select_option("hline")
        text = '\n\n</textarea> <& "café"'
        box.fill(text)
        with page.expect_response(
            lambda response: response.url == url + action_path
        ) as post:
            section.get_by_role("button", name=button).press("Enter")
        assert post.value.status == 200
        expect(box).to_be_visible()
        expect(box).to_have_value(text)
        if section_key == "all-layers":
            expect(kind).to_have_value("hline")
        expect(page.get_by_role("alert")).to_be_visible()
        assert _spec(url) == before
        _expect_history(page, 2)
    finally:
        context.close()


@pytest.mark.parametrize(
    ("path", "fields", "error"),
    [
        pytest.param(
            "/action",
            {
                "type": "add_layer_json",
                "layer_origin": "any-layer",
                "layer_type": 'unknown<&"',
                "layer_json": '\n{"x": "x", "y": "y"}',
            },
            "Unknown layer type",
            id="unregistered-any-kind",
        ),
        pytest.param(
            "/action",
            {"type": "add_layer", "layer_origin": "series", "layer_type": "unknown"},
            "Unknown layer type",
            id="unregistered-series-kind",
        ),
        pytest.param(
            "/action",
            {"type": "add_layer", "layer_origin": "annotation", "layer_type": "line"},
            "Unknown layer type",
            id="kind-unavailable-in-annotation-form",
        ),
        pytest.param(
            "/action",
            {
                "type": "add_layer_json",
                "layer_origin": "series",
                "layer_type": "hline",
                "layer_json": '\n{"value": 1}',
            },
            "Unknown layer form origin",
            id="mismatched-add-origin",
        ),
        pytest.param(
            "/action/raw",
            {
                "layer_origin": "",
                "json": '\n{"type": "SetSuptitle", "text": "Must not apply"}',
            },
            "Unknown layer form origin",
            id="empty-raw-origin",
        ),
    ],
)
def test_rejected_layer_form_post_does_not_bind_draft(editor, path, fields, error):
    page, url = editor
    before = _spec(url)
    preview = _preview(page, url)
    form = page.locator("#edit-layer-0-0").locator("xpath=ancestor::form")
    generation = form.locator('input[name="view_generation"]').input_value()
    response = page.request.post(
        url + path,
        form={"panel": "0", "view_generation": generation, **fields},
        max_redirects=0,
    )
    assert response.status == 200
    page.set_content(response.text(), wait_until="domcontentloaded")

    expect(page.get_by_role("alert")).to_contain_text(error)
    rejected = page.get_by_label("Rejected layer draft (read-only)")
    expect(rejected).to_have_count(1)
    expect(rejected).not_to_be_editable()
    assert rejected.evaluate("(element) => element.form === null")
    if "layer_type" in fields:
        expect(
            page.get_by_text("Submitted layer type: " + fields["layer_type"])
        ).to_be_visible()
    if "json" in fields or "layer_json" in fields:
        expect(rejected).to_have_value(fields.get("json") or fields["layer_json"])
    else:
        assert json.loads(rejected.input_value())["layer_type"] == fields["layer_type"]
    assert _spec(url) == before
    assert _preview(page, url) == preview
    _expect_history(page, 2)
