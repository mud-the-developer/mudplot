"""Real Rust editor, Python CLI and Chromium; no replacement bridge or reports."""

import json
from pathlib import Path

import mudplot as mp

from test_rust_specialized_controls import (
    history,
    opened,
    rust_browser,
    selected,
    settle,
)

# Reuse the existing installed/source bridge and real Chromium fixture.
__all__ = ["rust_browser"]


def publication_document():
    return (
        mp.plot({"x": [0, 1, 2], "y": [3, 2, 4], "method": ["Model"] * 3})
        .layout(1, 2)
        .line("x", "y", label="Model", panel=0)
        .line(
            "x",
            "y",
            label="Model",
            panel=1,
            color="#222222",
            marker="o",
            line_style="-",
            href="https://example.org/first",
        )
        .line(
            "x",
            "y",
            group="method",
            panel=1,
            color="#222222",
            marker="o",
            line_style="-",
            references={"Model": mp.Reference(citation="missing")},
        )
        .spec.to_dict()
    )


def run_preflight(page, bib=""):
    details = page.locator("#publication-preflight")
    if not details.evaluate("el => el.open"):
        details.locator("summary").press("Enter")
    details.locator('[name="bib"]').fill(bib)
    details.get_by_role("button", name="Run preflight").press("Enter")
    settle(page)
    return details.get_by_role("region", name="Preflight report")


def test_read_only_preflight_title_repair_and_private_bib(rust_browser, tmp_path):
    from playwright.sync_api import expect

    browser, url, directory = rust_browser
    page = browser.new_page()
    try:
        page.goto(url)
        document = publication_document()
        document["panels"][0].update(title="Study", title_citation="not-found")
        opened(page, document)
        expect(page.get_by_role("region", name="Preflight report")).to_have_count(0)
        saved = page.request.get(url + "/spec.json").body()
        png = page.request.get(url + "/fig.png").body()
        revision = page.locator(".preview-wrap").get_attribute("data-revision")
        for route in ("/preflight", "/preflight/locate"):
            for headers in (
                {"Origin": "https://other.invalid"},
                {"Host": "other.invalid"},
            ):
                denied = page.request.post(url + route, form={}, headers=headers)
                assert denied.status == 403
        # A filename pasted into the text box must *not* resolve a host file.
        secret = "private-bibliography-title-that-must-not-be-logged"
        bibfile = tmp_path / "references.bib"
        bibfile.write_text(f"@book{{not-found,title={{{secret}}}}}", encoding="utf-8")
        report = run_preflight(page, str(bibfile))
        title = report.locator('li[data-code="bib-missing"][data-panel="0"]')
        expect(title).to_contain_text("not-found")
        expect(report).to_contain_text("Errors found")
        title.scroll_into_view_if_needed()
        page.screenshot(path=directory / "preflight-report.png")
        assert page.request.get(url + "/spec.json").body() == saved
        assert page.request.get(url + "/fig.png").body() == png
        assert page.locator(".preview-wrap").get_attribute("data-revision") == revision
        expect(page.locator('[name="bib"]')).to_have_value("")

        stale_target = title.locator("form").evaluate(
            "form => Object.fromEntries(new FormData(form))"
        )
        report = run_preflight(page, f"@book{{fixed,title={{{secret}}}}}")
        stale = page.request.post(url + "/preflight/locate", form=stale_target)
        assert "Finding is no longer current" in stale.text()
        title.get_by_role("button").press("Enter")
        expect(page.get_by_label("Panel title", exact=True)).to_be_focused()
        page.get_by_label("Title citation", exact=True).fill("fixed")
        page.get_by_role("button", name="Set title", exact=True).press("Enter")
        settle(page)
        expect(page.get_by_role("region", name="Preflight report")).to_have_count(0)
        report = run_preflight(page, "@book{fixed,} @book{missing,}")
        expect(report.locator('[data-code="bib-missing"]')).to_have_count(0)
        history(page, "Undo")
        assert page.request.get(url + "/spec.json").body() == saved
        assert secret not in (directory / "server.log").read_text()
    finally:
        page.close()


def test_group_location_mark_and_reference_repair_export_reopen(rust_browser):
    from playwright.sync_api import expect

    browser, url, _ = rust_browser
    page = browser.new_page()
    try:
        page.goto(url)
        opened(page, publication_document())
        selected(page, 0)
        original = page.request.get(url + "/spec.json").json()
        bib = "@article{known,year={2026}}"
        report = run_preflight(page, bib)
        target = report.locator(
            '[data-code="bib-missing"][data-panel="1"][data-layer="1"]'
            '[data-group="Model"][data-legend-entry="1"]'
        )
        expect(target).to_contain_text("missing")
        cue = report.locator('[data-code="noncolor-cues"][data-panel="1"]')
        assert any(
            "warning" in s or "error" in s
            for s in cue.locator("strong").all_text_contents()
        )
        target.get_by_role("button").press("Enter")
        editor = page.locator('details[data-key="replace-layer-1-1"]')
        box = editor.locator("textarea")
        expect(box).to_be_focused()
        expect(editor).to_contain_text("legend entry 1")
        expect(editor).to_contain_text("group Model")
        action = json.loads(box.input_value())
        assert (action["panel"], action["layer_index"]) == (1, 1)
        action["layer"]["references"]["Model"]["citation"] = "known"
        action["layer"].update(color="#a65b00", marker="x", line_style="--")
        box.fill(json.dumps(action))
        edit_form = editor.locator("form").evaluate(
            "form => Object.fromEntries(new FormData(form))"
        )
        editor.get_by_role("button", name="Replace layer", exact=True).press("Enter")
        settle(page)
        expect(page.get_by_role("region", name="Preflight report")).to_have_count(0)
        stale_save = page.request.post(url + "/action/raw", form=edit_form)
        assert "Review the current editor before saving" in stale_save.text()
        report = run_preflight(page, bib)
        expect(report).to_contain_text("No error-level findings")
        expect(report.locator('[data-code="bib-missing"]')).to_have_count(0)
        for status in cue.locator("strong").all_text_contents():
            assert "warning" not in status and "error" not in status
        with page.expect_download() as download:
            page.get_by_role("link", name="Download FigureSpec").press("Enter")
        exported = json.loads(Path(download.value.path()).read_bytes())
        first, repaired = exported["panels"][1]["layers"]
        # The reducer may materialize defaults; compare the semantic FigureSpecs.
        assert mp.from_json(json.dumps(original)).panels[1].layers[0].to_dict() == first
        assert repaired["references"]["Model"]["citation"] == "known"
        assert (repaired["color"], repaired["marker"], repaired["line_style"]) == (
            "#a65b00",
            "x",
            "--",
        )
        svg = page.request.get(url + "/fig.svg")
        assert svg.ok and b"#a65b00" in svg.body() and b"stroke-dasharray" in svg.body()
        history(page, "Undo")
        assert page.request.get(url + "/spec.json").json() == original
        opened(page, exported)
        assert page.request.get(url + "/spec.json").json() == exported
        expect(page.get_by_role("region", name="Preflight report")).to_have_count(0)
        expect(run_preflight(page, bib)).to_contain_text("No error-level findings")
    finally:
        page.close()


def test_reopen_released_terminal_figure_preserves_observations_and_axes(rust_browser):
    browser, url, _ = rust_browser
    path = (
        Path(__file__).resolve().parents[1] / "docs/images/terminal-scatter.mplot.json"
    )
    page = browser.new_page()
    try:
        page.goto(url)
        opened(page, json.loads(path.read_bytes()))
        downloaded = page.request.get(url + "/spec.json").body()
        assert mp.from_json(downloaded.decode()) == mp.load_spec(path)
    finally:
        page.close()


def test_strict_open_rejects_raw_fields_until_corrected(rust_browser):
    from playwright.sync_api import expect

    browser, url, _ = rust_browser
    page = browser.new_page()
    try:
        page.goto(url)
        before = page.request.get(url + "/spec.json").json()
        opened(page, publication_document())
        saved = page.request.get(url + "/spec.json").json()
        image = page.locator(".preview-wrap img")
        src = image.get_attribute("src")
        preview = page.request.get(url + src).body()
        form = page.locator('form[hx-post="/open"]')
        expect(form.get_by_role("checkbox")).to_have_count(0)
        expect(form).to_contain_text("Unknown model fields are rejected.")
        box = form.get_by_label("FigureSpec JSON")
        doc = publication_document()
        doc.pop("version")
        doc["suptitle"] = "Corrected local copy"
        layer = doc["panels"][1]["layers"][1]
        layer["colour_typo"] = "blue"
        for draft, error in (
            (
                '{"version":"0.1", "version":"0.1"}',
                'duplicate JSON object key "version"',
            ),
            ('{"provennce":"example"}', "unknown field: provennce"),
            (
                json.dumps(doc, indent=1),
                "unknown field: panels[1].layers[1].colour_typo",
            ),
        ):
            box.fill(draft)
            form.get_by_role("button").press("Enter")
            settle(page)
            expect(page.get_by_role("alert")).to_contain_text(error)
            expect(box).to_have_value(draft)
            assert page.request.get(url + "/spec.json").json() == saved
            expect(image).to_have_attribute("src", src)
            assert page.request.get(url + src).body() == preview
        history(page, "Undo")
        assert page.request.get(url + "/spec.json").json() == before
        history(page, "Redo")
        assert page.request.get(url + "/spec.json").json() == saved
        del layer["colour_typo"]
        box.fill(json.dumps(doc))
        form.get_by_role("button").press("Enter")
        settle(page)
        expect(page.get_by_role("alert")).to_have_count(0)
        assert page.request.get(url + "/spec.json").json() == {"version": "0.1", **doc}
    finally:
        page.close()


def test_advanced_raw_action_keeps_rejected_draft_and_undo(rust_browser):
    from playwright.sync_api import expect

    browser, url, _ = rust_browser
    page = browser.new_page()
    try:
        page.goto(url)
        opened(page, publication_document())
        before = page.request.get(url + "/spec.json").json()
        section = page.locator('details[data-key="raw-action"]')
        section.locator("summary").press("Enter")
        box = section.locator("textarea")
        submit = section.get_by_role("button", name="Apply action")
        columns = {**before["data"]["columns"], "free-form / diagnostics": [1, 2, 3]}
        box.fill(json.dumps({"type": "SetData", "columns": columns}))
        submit.press("Enter")
        settle(page)
        expect(page.get_by_role("alert")).to_have_count(0)
        changed = page.request.get(url + "/spec.json").json()
        assert changed["data"]["columns"] == columns
        image = page.locator(".preview-wrap img")
        src = image.get_attribute("src")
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
        settle(page)
        expect(page.get_by_role("alert")).to_contain_text("unknown field: layer.lable")
        expect(box).to_have_value(draft)
        assert page.request.get(url + "/spec.json").json() == changed
        expect(image).to_have_attribute("src", src)
        assert page.request.get(url + src).body() == preview
        history(page, "Undo")
        assert page.request.get(url + "/spec.json").json() == before
    finally:
        page.close()
