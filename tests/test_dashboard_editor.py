"""Tests for the dashboard's interactive editor.

Split into pure view-layer unit tests (no server) and integration tests that
spin up a real (ephemeral-port) HTTP server via ``make_server()``.
"""

import html
import http.client
import json
import socket
import struct
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlencode, urlparse

import matplotlib
import pytest

matplotlib.use("Agg")

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import mudplot as mp
from dashboard.editor_server import EditorSession, _build_action, make_server
from dashboard.editor_view import render_app_body, render_docs_page, render_page
from dashboard.samples import FIGURE_SAMPLES, SAMPLES, sample_columns, sample_figure
from mudplot import actions as A
from mudplot.capabilities import LAYER_TYPES
from mudplot.spec import FigureSpec, LayerSpec, LegendSpec
from mudplot.store import Store

_REVIEW_JSON_BOUNDARIES = json.loads(
    (REPO_ROOT / "tests/fixtures/review_json_boundaries.json").read_text(
        encoding="utf-8"
    )
)

# --------------------------------------------------------------------------
# pure view-layer tests
# --------------------------------------------------------------------------


def test_label_controls_preserve_position_and_allow_clearing():
    store = Store()
    store.dispatch(A.SetTitlePosition([0.2, 0.8]))
    for kind, fields in (
        ("set_title", {"text": 'Title <&"'}),
        ("set_axis_label", {"axis": "x", "text": "Time (s)"}),
        ("set_axis_label", {"axis": "y", "text": "Amplitude"}),
    ):
        store.dispatch(_build_action(kind, fields, store.state))
    panel = store.state.panels[0]
    assert panel.title_position == [0.2, 0.8]
    assert panel.x.label == "Time (s)"
    assert panel.y.label == "Amplitude"
    page = render_page(store.state, [])
    assert "Title &lt;&amp;&quot;" in page
    # labels must stay bound to their control (screen readers, and the
    # browser tests' get_by_label locators, both depend on it)
    assert '<label>X-axis label<textarea class="line"' in page
    assert '<label>Spec JSON<textarea name="json"' in page
    store.dispatch(_build_action("set_title", {}, store.state))
    assert store.state.panels[0].title == ""


def test_vector_export_uses_configured_size_and_rejects_bad_format():
    session = EditorSession()
    session.dispatch_safe(A.SetData({"x": [1, 2, 3], "y": [1, 4, 9]}))
    session.dispatch_safe(
        A.AddLayer(
            LayerSpec(
                type="line",
                x="x",
                y="y",
                label="paper",
                href="https://example.org/paper",
            )
        )
    )
    session.dispatch_safe(A.SetSize(4.0, 3.0))
    assert session.error is None
    assert session.export("pdf").startswith(b"%PDF")
    svg_bytes = session.export("svg")
    assert svg_bytes == session.export("svg")
    svg = svg_bytes.decode()
    assert "<svg" in svg
    assert "https://example.org/paper" in svg
    # exact configured physical size, not a cropped/expanded one
    assert 'width="288pt"' in svg and 'height="216pt"' in svg
    with pytest.raises(ValueError):
        session.export("jpeg")

    session.dispatch_safe(A.SetSize(100, 50))
    session.dispatch_safe(A.SetDpi(2400))
    assert struct.unpack(">II", session.png[16:24]) == (2000, 1000)
    assert session.store.state.dpi == 2400


def test_collapsible_sections_are_keyed_for_state_restore():
    # The swap handler restores <details> by data-key, so every collapsible
    # section must carry one (summary text alone is unstable: the history
    # label embeds a live action count).
    body = render_app_body(FigureSpec(), [])
    assert body.count("<details") == body.count("data-key=")
    page = render_page(FigureSpec(), [])
    for key in ("samples", "advanced", "history"):
        assert f'data-key="{key}"' in page


def test_render_page_contains_core_sections():
    html = render_page(FigureSpec(), [])
    for text in (
        "mudplot editor",
        "Sample data",
        "Theme &amp; journal",
        "Palette",
        "Add layer",
        "History",
        "Advanced",
        "Export",
        "Preview",
        "Action history",
    ):
        assert text in html
    assert (
        '<a class="button-link secondary" href="/fig.pdf" '
        'download="figure.pdf">PDF (vector)</a>' in html
    )
    assert "</button></a>" not in html


def test_any_layer_form_is_driven_by_every_registered_layer_type():
    page = render_page(FigureSpec(), [])
    assert 'name="layer_json"' in page
    for layer_type in LAYER_TYPES:
        assert f'<option value="{layer_type}">' in page


def test_render_page_shows_error_banner():
    html = render_page(FigureSpec(), [], error="something went wrong")
    assert 'class="error"' in html
    assert "something went wrong" in html


def test_render_page_no_error_banner_when_none():
    html = render_page(FigureSpec(), [])
    assert 'class="error"' not in html


def test_render_page_escapes_untrusted_text():
    spec = FigureSpec()
    spec.suptitle = "<script>alert(1)</script>"
    spec.data.columns = {'<img src=x onerror="alert(2)">': [1]}
    html = render_page(spec, [])
    assert "<script>alert(1)</script>" not in html
    assert '<img src=x onerror="alert(2)">' not in html
    assert "&lt;script&gt;" in html
    assert "&lt;img" in html
    assert '"allowScriptTags":false' in html


def test_render_page_lists_available_columns():
    spec = FigureSpec()
    spec.data.columns = {"foo": [1, 2], "bar": [3, 4]}
    html = render_page(spec, [])
    assert "foo" in html
    assert "bar" in html


def test_render_page_shows_action_log_entries():
    log = [{"type": "SetTitle", "text": "hi"}]
    html = render_page(FigureSpec(), log)
    assert "SetTitle" in html


def test_render_page_lists_current_layers_with_remove_buttons():
    from mudplot.spec import LayerSpec

    spec = FigureSpec()
    spec.data.columns = {"x": [1, 2], "y": [3, 4]}
    spec.panels[0].layers = [LayerSpec(type="line", x="x", y="y")]
    html = render_page(spec, [])
    assert "Current layers" in html
    assert "layer-row" in html
    assert "remove_layer" in html


def test_render_page_shows_no_layers_hint_when_empty():
    html = render_page(FigureSpec(), [])
    assert "(no layers yet)" in html


def test_render_page_has_editor_tab_active_and_links_docs():
    html = render_page(FigureSpec(), [])
    assert 'class="navtab active" href="/"' in html
    assert 'href="/docs"' in html


def test_render_docs_page_has_docs_tab_active_and_links_editor():
    html = render_docs_page("<h2>hello</h2>")
    assert 'class="navtab active" href="/docs"' in html
    assert 'href="/">Editor' in html
    assert "<h2>hello</h2>" in html


def test_render_page_no_legend_handle_without_explicit_position():
    spec = FigureSpec()
    spec.data.columns = {"x": [1, 2], "y": [3, 4]}
    html = render_page(spec, [])
    assert 'class="drag-handle legend"' not in html


def test_render_page_handles_are_measured_from_rendered_artists():
    from mudplot._editor import render_preview
    from mudplot.spec import AxisSpec, LayerSpec, PanelSpec

    spec = FigureSpec()
    spec.data.columns = {"x": [1, 10, 100], "y": [1, 10, 100]}
    spec.panels[0] = PanelSpec(
        title="Hi",
        title_position=[0.5, 0.9],
        x=AxisSpec(scale="log", limits=[100, 1]),
        y=AxisSpec(scale="log", limits=[1, 100]),
        legend=LegendSpec(bbox_to_anchor=[0.25, 0.75]),
        layers=[
            LayerSpec(type="line", x="x", y="y", label="series"),
            LayerSpec(type="text", text="n", at=[10, 10]),
        ],
    )
    _, layouts = render_preview(spec)
    layout = layouts[0]
    page = render_page(spec, [], layout=layout)
    for entry in layout["handles"]:
        assert f'class="drag-handle {entry["kind"]}"' in page
        assert f'data-imgx="{entry["imgx"]:.17g}"' in page
        assert f'data-imgy="{entry["imgy"]:.17g}"' in page
    assert 'aria-label="Move legend; drag or use arrow keys"' in page
    assert 'aria-label="Move panel title; drag or use arrow keys"' in page
    assert 'aria-label="Move text layer 2; drag or use arrow keys"' in page
    # Without the paired render metadata the view must not guess any positions.
    assert 'class="drag-handle' not in render_page(spec, [], layout={})


def test_render_page_non_cartesian_data_drag_is_truthfully_unavailable():
    from mudplot._editor import render_preview
    from mudplot.spec import LayerSpec, PanelSpec

    spec = FigureSpec()
    spec.data.columns = {"x": [1, 2], "y": [3, 4]}
    spec.panels[0] = PanelSpec(
        projection="polar",
        title="Polar",
        title_position=[0.5, 0.9],
        layers=[LayerSpec(type="line", x="x", y="y", label="series")],
        legend=LegendSpec(bbox_to_anchor=[0.1, 0.1]),
    )
    _, layouts = render_preview(spec)
    page = render_page(spec, [], layout=layouts[0])
    assert layouts[0]["data_drag_disabled"]
    assert 'class="drag-handle legend"' in page
    assert 'class="drag-handle title"' in page
    assert 'class="drag-handle layer-at"' not in page


def test_sample_import_keeps_optional_dependencies_lazy():
    script = (
        "import sys; import dashboard.samples as s; s.sample_columns('sine'); "
        "assert 'numpy' not in sys.modules; assert 'matplotlib' not in sys.modules"
    )
    subprocess.run([sys.executable, "-S", "-c", script], cwd=REPO_ROOT, check=True)


@pytest.mark.parametrize("name", FIGURE_SAMPLES)
def test_complete_figure_samples_are_fresh_and_match_reviewed_builders(name):
    from examples.publication_showcase import build_plot

    _, kind, width = FIGURE_SAMPLES[name]
    spec = sample_figure(name)
    assert mp.validate(spec) == []
    assert spec == build_plot(kind, width_px=width).spec
    spec.panels[0].title = "changed locally"
    spec.data.columns["response"][0] = 999
    assert sample_figure(name) == build_plot(kind, width_px=width).spec


@pytest.mark.parametrize("name", ["unknown", "../../secret", "", None, []])
def test_unknown_figure_sample_is_rejected_before_loading_code(name):
    with pytest.raises(ValueError, match="unknown figure example"):
        sample_figure(name)


def test_example_draft_is_escaped_and_requires_explicit_open():
    payload = '</textarea><script>alert("x")</script>'
    page = render_page(FigureSpec(), [], draft_json=payload)
    assert html.escape(payload) in page and payload not in page
    assert '<details id="open-figure" data-key="open" open>' in page
    assert "Draft not applied yet" in page
    assert 'hx-replace-url="/"' in page
    assert '<body hx-history="false">' in page
    for name in FIGURE_SAMPLES:
        assert f"/?example={name}#open-figure" in page


def test_samples_are_valid_columns():
    for name in SAMPLES:
        cols = sample_columns(name)
        lengths = {len(v) for v in cols.values()}
        assert len(lengths) == 1  # row-aligned


def test_sample_columns_unknown_raises():
    with pytest.raises(ValueError, match="unknown sample"):
        sample_columns("does-not-exist")


def test_projection_control_targets_the_selected_panel():
    spec = FigureSpec()
    action = _build_action("set_projection", {"projection": "3d", "panel": "0"}, spec)
    assert action == A.SetProjection("3d", panel=0)
    page = render_page(spec, [])
    assert 'name="projection"' in page
    assert '<option value="polar">polar</option>' in page


def test_axis_controls_build_scale_limits_secondary_and_z_actions():
    spec = FigureSpec()
    assert _build_action(
        "set_scale", {"axis": "x", "scale": "log", "panel": "0"}, spec
    ) == A.SetScale("x", "log", panel=0)
    assert _build_action(
        "set_limits", {"axis": "y", "lo": "-1", "hi": "2", "panel": "0"}, spec
    ) == A.SetLimits("y", -1.0, 2.0, panel=0)
    assert _build_action(
        "set_limits", {"axis": "y", "lo": "", "hi": "", "panel": "0"}, spec
    ) == A.SetLimits("y", None, None, panel=0)
    assert _build_action(
        "set_secondary_axis",
        {"label": "Y2", "scale": "log", "lo": "1", "hi": "10"},
        spec,
    ) == A.SetSecondaryAxis("Y2", "log", [1.0, 10.0], panel=0)
    assert _build_action("clear_secondary_axis", {}, spec) == A.SetSecondaryAxis(
        None, panel=0
    )
    assert _build_action(
        "set_z_axis",
        {"label": "Z", "scale": "linear", "lo": "", "hi": ""},
        spec,
    ) == A.SetZAxis("Z", "linear", None, panel=0)


def test_axis_controls_render_for_2d_and_z_controls_render_only_for_3d():
    spec = FigureSpec()
    page_2d = render_page(spec, [])
    assert "Axis scales &amp; limits" in page_2d
    assert 'value="set_secondary_axis"' in page_2d
    assert 'value="set_z_axis"' not in page_2d
    spec.panels[0].projection = "3d"
    page_3d = render_page(spec, [])
    assert 'value="set_z_axis"' in page_3d
    assert 'value="set_secondary_axis"' not in page_3d
    spec.panels[0].projection = "polar"
    page_polar = render_page(spec, [])
    assert 'value="set_z_axis"' not in page_polar
    assert 'value="set_secondary_axis"' not in page_polar


def test_build_action_set_legend_position_preserves_other_legend_fields():
    spec = FigureSpec()
    spec.panels[0].legend = LegendSpec(
        title="series", location="upper left", frame=True, ncols=2, handler="line-pair"
    )
    action = _build_action(
        "set_legend_position", {"x": "0.3", "y": "0.4", "panel": "0"}, spec
    )
    assert action == A.SetLegend(
        show=True,
        title="series",
        location="upper left",
        frame=True,
        panel=0,
        bbox_to_anchor=[0.3, 0.4],
        ncols=2,
        handler="line-pair",
    )


def test_build_action_reset_legend_position_clears_bbox_only():
    spec = FigureSpec()
    spec.panels[0].legend = LegendSpec(
        title="series",
        bbox_to_anchor=[0.3, 0.4],
        location="upper left",
        ncols=2,
        handler="line-pair",
    )
    action = _build_action("reset_legend_position", {"panel": "0"}, spec)
    assert isinstance(action, A.SetLegend)
    assert action.bbox_to_anchor is None
    assert action.title == "series"
    assert action.location == "upper left"
    assert action.ncols == 2
    assert action.handler == "line-pair"


# --------------------------------------------------------------------------
# EditorSession (no HTTP)
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "extra, path",
    [
        ({"typo": 1}, "typo"),
        (
            {"references": {"Example group": {"citaiton": "test"}}},
            'references["Example group"].citaiton',
        ),
    ],
)
def test_build_action_rejects_unknown_json_layer_field(extra, path):
    with pytest.raises(ValueError) as exc:
        _build_action(
            "add_layer_json",
            {
                "layer_type": "line",
                "layer_json": json.dumps({"x": "x", "y": "y", **extra}),
            },
            FigureSpec(),
        )
    assert str(exc.value) == f"unknown field: {path}"


def test_build_action_reports_invalid_numeric_field():
    with pytest.raises(ValueError, match="width must be a number"):
        _build_action("set_size", {"width": "wide", "height": "2"}, FigureSpec())


def test_session_rejects_invalid_or_unrenderable_changes_atomically(monkeypatch):
    session = EditorSession()
    session.dispatch_safe(A.SetSuptitle("keep"))
    before = session.store.state.to_dict()
    before_history = session.store.history
    before_png = session.png

    session.dispatch_safe(A.AddLayer(LayerSpec(type="line", x="missing", y="y")))
    assert session.error is not None
    assert session.store.state.to_dict() == before
    assert session.store.history == before_history

    def fail_render(*_args):
        raise RuntimeError("render failed")

    monkeypatch.setattr(session, "_render_preview", fail_render)
    session.dispatch_safe(A.SetSuptitle("must not commit"))
    assert "render failed" in (session.error or "")
    assert session.store.state.to_dict() == before
    assert session.store.history == before_history
    assert session.png == before_png

    with pytest.raises(ValueError, match="render failed"):
        session.load_spec(json.dumps(FigureSpec(suptitle="must not import").to_dict()))
    for operation in (session.undo, session.redo, session.reset):
        operation()
        assert session.store.state.to_dict() == before
        assert session.store.history == before_history
        assert session.png == before_png


def test_session_dispatch_safe_records_error_without_raising():
    session = EditorSession()
    session.dispatch_safe(A.SetTheme("not-a-real-theme"))
    assert session.error is not None
    assert "not-a-real-theme" in session.error


def test_session_dispatch_safe_clears_error_on_success():
    session = EditorSession()
    session.dispatch_safe(A.SetTheme("not-a-real-theme"))
    assert session.error is not None
    session.dispatch_safe(A.SetSuptitle("ok"))
    assert session.error is None


def test_session_png_cached_after_construction():
    session = EditorSession()
    assert session.png[:8] == b"\x89PNG\r\n\x1a\n"


def test_session_refresh_shows_placeholder_on_invalid_spec():
    session = EditorSession()
    session.store = Store(FigureSpec(panels=[]))  # invalid: no panels
    session.refresh()
    assert session.png[:8] == b"\x89PNG\r\n\x1a\n"
    assert session.error is not None
    assert session.layout == {}


def test_session_layout_reflects_panel_bbox_and_limits_after_dispatch():
    session = EditorSession()
    session.dispatch_safe(A.SetData({"x": [1, 2, 3], "y": [1, 4, 9]}))
    session.dispatch_safe(
        A.AddLayer(LayerSpec(type="line", x="x", y="y")),
    )
    assert session.error is None
    assert session.layout["is_3d"] is False
    assert len(session.layout["panel_bbox"]) == 4
    assert session.layout["xlim"][0] < 1 and session.layout["xlim"][1] > 3
    assert session.layout["text_layers"] == []


def test_session_layout_lists_text_and_annotate_layers():
    session = EditorSession()
    session.dispatch_safe(A.SetData({"x": [1, 2], "y": [1, 2]}))
    session.dispatch_safe(A.AddLayer(LayerSpec(type="line", x="x", y="y")))
    session.dispatch_safe(A.AddLayer(LayerSpec(type="text", text="n", at=[1.5, 1.5])))
    assert session.layout["text_layers"] == [
        {"index": 1, "type": "text", "at": [1.5, 1.5]}
    ]


def test_session_layout_empty_for_3d_panel():
    from mudplot.spec import PanelSpec

    session = EditorSession()
    session.store = Store(FigureSpec(panels=[PanelSpec(projection="3d")]))
    session.dispatch_safe(A.SetData({"x": [1], "y": [1], "z": [1]}))
    session.dispatch_safe(A.AddLayer(LayerSpec(type="line3d", x="x", y="y", z="z")))
    assert session.layout["is_3d"] and session.layout["panel"] == 0
    assert session.layout["data_drag_disabled"] and session.layout["handles"] == []


# --------------------------------------------------------------------------
# integration tests: a real (ephemeral) HTTP server
# --------------------------------------------------------------------------


def test_server_rejects_non_loopback_bind_before_creating_a_session():
    with pytest.raises(ValueError, match="loopback"):
        make_server("0.0.0.0", 0)


def test_server_supports_ipv6_loopback():
    if not socket.has_ipv6:
        pytest.skip("Python has no IPv6 support")
    server = make_server("::1", 0)
    try:
        assert server.address_family == socket.AF_INET6
    finally:
        server.server_close()


@pytest.fixture
def running_server():
    server = make_server(port=0)  # OS-assigned ephemeral port
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.shutdown()


def _post(url: str, fields: dict) -> int:
    data = urlencode(fields).encode()
    req = urllib.request.Request(url, data=data, method="POST")
    with urllib.request.urlopen(req) as r:
        return r.status


def test_get_home_page(running_server):
    with urllib.request.urlopen(running_server + "/") as r:
        assert r.status == 200
        assert r.headers["X-Content-Type-Options"] == "nosniff"
        assert r.headers["X-Frame-Options"] == "DENY"
        assert r.headers["Cache-Control"] == "no-store"
        assert r.headers["Referrer-Policy"] == "same-origin"
        assert r.headers["Cross-Origin-Resource-Policy"] == "same-origin"
        csp = r.headers["Content-Security-Policy"]
        assert "object-src 'none'" in csp
        assert "script-src 'self';" in csp
        assert "script-src 'self' 'unsafe-inline'" not in csp
        assert b"mudplot editor" in r.read()


def test_non_loopback_or_malformed_host_is_rejected(running_server):
    for host in (
        "attacker.example",
        "127.0.0.1:invalid-port",
        "user@127.0.0.1",
        "127.0.0.1/path",
        "127.0.0.1?query",
    ):
        request = urllib.request.Request(
            running_server + "/spec.json", headers={"Host": host}
        )
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(request)
        assert exc.value.code == 403


@pytest.mark.parametrize(
    "headers",
    [
        {"Origin": "https://attacker.example"},
        {"Origin": "null"},
        {"Origin": "null", "Sec-Fetch-Site": "same-origin"},
    ],
)
def test_cross_origin_mutation_is_rejected_without_changing_state(
    running_server, headers
):
    data = urlencode({"type": "set_suptitle", "text": "CSRF"}).encode()
    request = urllib.request.Request(
        running_server + "/action",
        data=data,
        headers=headers,
    )
    with pytest.raises(urllib.error.HTTPError) as exc:
        urllib.request.urlopen(request)
    assert exc.value.code == 403
    with urllib.request.urlopen(running_server + "/spec.json") as response:
        assert json.load(response)["suptitle"] == ""


def test_get_unknown_path_is_404(running_server):
    with pytest.raises(urllib.error.HTTPError) as exc:
        urllib.request.urlopen(running_server + "/nope")
    assert exc.value.code == 404


def test_form_field_count_is_bounded(running_server):
    data = urlencode({str(index): "x" for index in range(1_001)}).encode()
    request = urllib.request.Request(running_server + "/action", data=data)
    with pytest.raises(urllib.error.HTTPError) as exc:
        urllib.request.urlopen(request)
    assert exc.value.code == 400


@pytest.mark.parametrize("length", ["invalid", str(16 * 1024 * 1024 + 1)])
def test_invalid_or_oversized_content_length_returns_400(running_server, length):
    parsed = urlparse(running_server)
    connection = http.client.HTTPConnection(parsed.hostname, parsed.port)
    try:
        connection.putrequest("POST", "/action")
        connection.putheader("Content-Length", length)
        connection.endheaders()
        assert connection.getresponse().status == 400
    finally:
        connection.close()


def test_add_any_layer_form_dispatches_valid_layer(running_server):
    assert (
        _post(
            running_server + "/action",
            {
                "type": "add_layer_json",
                "layer_type": "hline",
                "layer_json": json.dumps({"value": 0.5, "label": "Threshold"}),
            },
        )
        == 200
    )
    with urllib.request.urlopen(running_server + "/spec.json") as response:
        layer = json.loads(response.read())["panels"][0]["layers"][0]
    assert layer["type"] == "hline"
    assert layer["value"] == 0.5


def test_load_sample_then_add_layer_then_render(running_server):
    assert (
        _post(running_server + "/action", {"type": "load_sample", "name": "sine"})
        == 200
    )
    assert (
        _post(
            running_server + "/action",
            {
                "type": "add_layer",
                "layer_type": "line",
                "x": "x",
                "y": "y",
                "group": "series",
            },
        )
        == 200
    )
    with urllib.request.urlopen(running_server + "/fig.png") as r:
        assert r.status == 200
        assert r.headers.get("Content-Type") == "image/png"
        png = r.read()
        assert png[:8] == b"\x89PNG\r\n\x1a\n"


def test_spec_json_reflects_dispatched_actions(running_server):
    _post(running_server + "/action", {"type": "set_suptitle", "text": "hello"})
    with urllib.request.urlopen(running_server + "/spec.json") as r:
        spec = json.loads(r.read())
    assert spec["suptitle"] == "hello"


def test_set_theme_and_palette(running_server):
    assert (
        _post(running_server + "/action", {"type": "set_theme", "name": "boxed"}) == 200
    )
    assert (
        _post(
            running_server + "/action",
            {
                "type": "set_palette",
                "kind": "sequential",
                "hue_start": "10",
                "chroma": "40",
                "lightness": "50",
            },
        )
        == 200
    )
    with urllib.request.urlopen(running_server + "/spec.json") as r:
        spec = json.loads(r.read())
    assert spec["theme"]["name"] == "boxed"
    assert spec["theme"]["palette"]["kind"] == "sequential"
    _post(
        running_server + "/action",
        {"type": "set_palette_profile", "profile": "mono-lightstep"},
    )
    with urllib.request.urlopen(running_server + "/spec.json") as r:
        theme = json.load(r)["theme"]
    assert theme["palette"]["kind"] == "qualitative"
    assert theme["palette"]["colors"][0] == "#505050"
    assert theme["redundant_encoding"] is True
    _post(running_server + "/undo", {})
    with urllib.request.urlopen(running_server + "/spec.json") as r:
        assert json.load(r) == spec


def test_undo_redo_via_http(running_server):
    _post(running_server + "/action", {"type": "set_suptitle", "text": "v1"})
    _post(running_server + "/action", {"type": "set_suptitle", "text": "v2"})
    _post(running_server + "/undo", {})
    with urllib.request.urlopen(running_server + "/spec.json") as r:
        assert json.loads(r.read())["suptitle"] == "v1"
    _post(running_server + "/redo", {})
    with urllib.request.urlopen(running_server + "/spec.json") as r:
        assert json.loads(r.read())["suptitle"] == "v2"


def test_vector_export_routes_serve_downloadable_files(running_server):
    _post(running_server + "/action", {"type": "load_sample", "name": "sine"})
    _post(
        running_server + "/action",
        {"type": "add_layer", "layer_type": "line", "x": "x", "y": "y", "group": ""},
    )
    for path, ctype, magic in (
        ("/fig.pdf", "application/pdf", b"%PDF"),
        ("/fig.svg", "image/svg+xml", b"<?xml"),
    ):
        with urllib.request.urlopen(running_server + path) as r:
            assert r.status == 200
            assert r.headers["Content-Type"] == ctype
            assert r.read().startswith(magic)


def test_add_then_remove_layer_via_http(running_server):
    _post(running_server + "/action", {"type": "load_sample", "name": "sine"})
    _post(
        running_server + "/action",
        {"type": "add_layer", "layer_type": "line", "x": "x", "y": "y", "group": ""},
    )
    _post(
        running_server + "/action",
        {"type": "add_layer", "layer_type": "scatter", "x": "x", "y": "y", "group": ""},
    )
    with urllib.request.urlopen(running_server + "/spec.json") as r:
        spec = json.loads(r.read())
    assert [ly["type"] for ly in spec["panels"][0]["layers"]] == ["line", "scatter"]

    _post(running_server + "/action", {"type": "remove_layer", "layer_index": "0"})
    with urllib.request.urlopen(running_server + "/spec.json") as r:
        spec = json.loads(r.read())
    assert [ly["type"] for ly in spec["panels"][0]["layers"]] == ["scatter"]


def test_remove_layer_out_of_range_shows_error_not_crash(running_server):
    status = _post(
        running_server + "/action", {"type": "remove_layer", "layer_index": "9"}
    )
    assert status == 200
    with urllib.request.urlopen(running_server + "/") as r:
        assert b'class="error"' in r.read()


def test_reset_clears_state(running_server):
    _post(running_server + "/action", {"type": "set_suptitle", "text": "temp"})
    _post(running_server + "/reset", {})
    with urllib.request.urlopen(running_server + "/spec.json") as r:
        assert json.loads(r.read())["suptitle"] == ""


def test_raw_json_action(running_server):
    payload = json.dumps({"type": "SetTitle", "text": "raw-title"})
    _post(running_server + "/action/raw", {"json": payload})
    with urllib.request.urlopen(running_server + "/spec.json") as r:
        spec = json.loads(r.read())
    assert spec["panels"][0]["title"] == "raw-title"


def test_docs_route_serves_engine_reference(running_server):
    with urllib.request.urlopen(running_server + "/docs") as r:
        assert r.status == 200
        body = r.read().decode()
    assert "mudplot" in body
    assert "Layers" in body  # from mp.reference_markdown()
    assert 'class="navtab active" href="/docs"' in body


def test_legend_drag_then_reset_via_http(running_server):
    _post(running_server + "/action", {"type": "load_sample", "name": "sine"})
    _post(
        running_server + "/action",
        {
            "type": "add_layer",
            "layer_type": "line",
            "x": "x",
            "y": "y",
            "group": "series",
        },
    )
    _post(
        running_server + "/action",
        {"type": "set_legend_position", "x": "0.2", "y": "0.9", "panel": "0"},
    )
    with urllib.request.urlopen(running_server + "/spec.json") as r:
        spec = json.loads(r.read())
    assert spec["panels"][0]["legend"]["bbox_to_anchor"] == [0.2, 0.9]
    with urllib.request.urlopen(running_server + "/") as r:
        assert b'class="drag-handle legend"' in r.read()

    _post(running_server + "/action", {"type": "reset_legend_position", "panel": "0"})
    with urllib.request.urlopen(running_server + "/spec.json") as r:
        spec = json.loads(r.read())
    assert spec["panels"][0]["legend"]["bbox_to_anchor"] is None
    with urllib.request.urlopen(running_server + "/") as r:
        assert b'class="drag-handle legend"' not in r.read()


def test_invalid_action_does_not_crash_server(running_server):
    # missing required fields for add_layer
    status = _post(running_server + "/action", {"type": "add_layer"})
    assert status == 200  # redirect handled, error recorded not raised
    with urllib.request.urlopen(running_server + "/") as r:
        assert b'class="error"' in r.read()


@pytest.mark.parametrize(
    "payload",
    [
        "not json",
        '{"type":"SetSize","width":NaN,"height":2}',
        '{"type":"SetSize","width":1e400,"height":2}',
        r'{"type":"SetTitle","text":"\ud800","panel":0}',
        '{"type":"SetTitle","text":"A","text":"A"}',
        '{"type":"SetTitle","text":"A","text":"B"}',
        '{"type":"SetFont","params":{"size":11,"size":11}}',
        '{"type":"SetFont","params":{"size":11,"size":12}}',
        '{"type":"SetData","columns":{"unused":[{"key":1,"key":1}]}}',
        '{"type":"SetData","columns":{"unused":[{"key":1,"key":2}]}}',
        *(case["text"] for case in _REVIEW_JSON_BOUNDARIES["invalid_actions"]),
    ],
)
def test_malformed_raw_json_does_not_crash_server(running_server, payload):
    with urllib.request.urlopen(running_server + "/spec.json") as response:
        before = response.read()
    with urllib.request.urlopen(running_server + "/fig.png") as response:
        preview = response.read()
    status = _post(running_server + "/action/raw", {"json": payload})
    assert status == 200
    with urllib.request.urlopen(running_server + "/") as r:
        assert b'class="error"' in r.read()
    with urllib.request.urlopen(running_server + "/spec.json") as response:
        assert response.read() == before
    with urllib.request.urlopen(running_server + "/fig.png") as response:
        assert response.read() == preview


# --------------------------------------------------------------------------
# htmx: fragment responses (no redirect) + title/text-layer drag handles
# --------------------------------------------------------------------------


def _hx_post(url: str, fields: dict) -> bytes:
    data = urlencode(fields).encode()
    req = urllib.request.Request(
        url, data=data, method="POST", headers={"HX-Request": "true"}
    )
    with urllib.request.urlopen(req) as r:
        assert r.status == 200
        body = r.read()
    # An error comes first, so it stays visible above both scrolled columns.
    assert body.startswith((b'<aside class="inspector"', b'<div class="error"'))
    assert b'id="app-body"' not in body  # innerHTML must not nest the target
    return body


def test_htmx_request_gets_fragment_not_redirect(running_server):
    body = _hx_post(running_server + "/action", {"type": "set_suptitle", "text": "hi"})
    assert b"<!doctype html>" not in body
    assert b"hi" in body


def test_htmx_undo_redo_reset_return_fragments(running_server):
    _hx_post(running_server + "/action", {"type": "set_suptitle", "text": "v1"})
    body = _hx_post(running_server + "/undo", {})
    assert b"<!doctype html>" not in body
    _hx_post(running_server + "/redo", {})
    body = _hx_post(running_server + "/reset", {})
    with urllib.request.urlopen(running_server + "/spec.json") as r:
        assert json.loads(r.read())["suptitle"] == ""


def test_static_editor_scripts_are_served(running_server):
    for path in ("/static/htmx.min.js", "/static/editor.js"):
        with urllib.request.urlopen(running_server + path) as r:
            assert r.status == 200
            assert r.headers.get("Content-Type") == "application/javascript"
            script = r.read()
            assert len(script) > 1000
            if path.endswith("htmx.min.js"):
                assert b'version:"1.9.12"' in script


def test_title_position_drag_handle_appears_and_moves_title_via_http(running_server):
    _post(running_server + "/action", {"type": "load_sample", "name": "sine"})
    _post(
        running_server + "/action",
        {"type": "add_layer", "layer_type": "line", "x": "x", "y": "y", "group": ""},
    )
    payload = json.dumps({"type": "SetTitle", "text": "Hello", "panel": 0})
    _post(running_server + "/action/raw", {"json": payload})
    body = _hx_post(
        running_server + "/action",
        {"type": "set_title_position", "x": "0.5", "y": "0.9", "panel": "0"},
    ).decode()
    assert 'class="drag-handle title"' in body
    assert 'data-bbox="[' in body

    with urllib.request.urlopen(running_server + "/spec.json") as r:
        spec = json.loads(r.read())
    assert spec["panels"][0]["title_position"] == [0.5, 0.9]

    _post(running_server + "/action", {"type": "reset_title_position", "panel": "0"})
    with urllib.request.urlopen(running_server + "/") as r:
        assert b'class="drag-handle title"' not in r.read()


def test_annotation_layer_gets_a_draggable_handle_with_data_coords(running_server):
    _post(running_server + "/action", {"type": "load_sample", "name": "sine"})
    _post(
        running_server + "/action",
        {"type": "add_layer", "layer_type": "line", "x": "x", "y": "y", "group": ""},
    )
    body = _hx_post(
        running_server + "/action",
        {
            "type": "add_layer",
            "layer_type": "text",
            "text": "note",
            "x": "3",
            "y": "0.5",
        },
    ).decode()
    assert 'class="drag-handle layer-at"' in body
    assert 'data-xlim="[' in body
    assert 'data-field2="layer_index=1"' in body

    _hx_post(
        running_server + "/action",
        {
            "type": "set_layer_at",
            "panel": "0",
            "layer_index": "1",
            "x": "5",
            "y": "0.2",
        },
    )
    with urllib.request.urlopen(running_server + "/spec.json") as r:
        spec = json.loads(r.read())
    assert spec["panels"][0]["layers"][1]["at"] == [5.0, 0.2]


def test_set_layer_at_out_of_range_shows_error_not_crash(running_server):
    status = _post(
        running_server + "/action",
        {
            "type": "set_layer_at",
            "panel": "0",
            "layer_index": "9",
            "x": "1",
            "y": "1",
        },
    )
    assert status == 200
    with urllib.request.urlopen(running_server + "/") as r:
        assert b'class="error"' in r.read()


@pytest.mark.parametrize("name", FIGURE_SAMPLES)
def test_get_example_only_prefills_a_draft_and_preserves_state_history_png(
    running_server, name
):
    _post(running_server + "/action", {"type": "set_suptitle", "text": "keep current"})
    with urllib.request.urlopen(running_server + "/spec.json") as response:
        before = response.read()
    with urllib.request.urlopen(running_server + "/fig.png") as response:
        png = response.read()
    with urllib.request.urlopen(
        running_server + "/?" + urlencode({"example": name})
    ) as response:
        page = response.read().decode("utf-8")
    assert html.escape(mp.to_json(sample_figure(name))) in page
    assert "Draft not applied yet" in page
    assert "Action history · 1 actions" in page
    with urllib.request.urlopen(running_server + "/spec.json") as response:
        assert response.read() == before
    with urllib.request.urlopen(running_server + "/fig.png") as response:
        assert response.read() == png
    _post(running_server + "/undo", {})
    with urllib.request.urlopen(running_server + "/spec.json") as response:
        assert json.load(response)["suptitle"] == ""


@pytest.mark.parametrize(
    "query",
    [
        "example=unknown",
        "example=",
        "example=../../secret",
        "example=%FF",
        "example=response&example=endpoint",
        urlencode({"example": "알수없음"}),
        urlencode({str(index): "x" for index in range(9)}),
    ],
)
def test_bad_example_query_is_400_without_changing_current_figure(
    running_server, query
):
    with urllib.request.urlopen(running_server + "/spec.json") as response:
        before = response.read()
    with pytest.raises(urllib.error.HTTPError) as error:
        urllib.request.urlopen(running_server + "/?" + query)
    assert error.value.code == 400
    with urllib.request.urlopen(running_server + "/spec.json") as response:
        assert response.read() == before


@pytest.mark.parametrize("name", ["response-mobile", "endpoint-mobile"])
def test_complete_example_opens_through_existing_validated_import_and_stays_editable(
    running_server, name
):
    spec = sample_figure(name)
    _post(running_server + "/open", {"json": mp.to_json(spec)})
    with urllib.request.urlopen(running_server + "/spec.json") as response:
        assert mp.FigureSpec.from_dict(json.load(response)) == spec
    _post(
        running_server + "/action",
        {"type": "set_title", "text": "Edited example", "panel": "0"},
    )
    with urllib.request.urlopen(running_server + "/spec.json") as response:
        edited = json.load(response)
    assert edited["panels"][0]["title"] == "Edited example"
    assert edited["data"] == spec.data.to_dict()
    with urllib.request.urlopen(running_server + "/fig.svg") as response:
        assert b"<svg" in response.read()


def test_preview_generations_reject_old_images_and_keep_current_native_aspect(
    running_server,
):
    class PreviewImage(HTMLParser):
        src = ""

        def handle_starttag(self, tag, attributes):
            fields = dict(attributes)
            if tag == "img" and fields.get("alt") == "figure preview":
                self.src = fields["src"]

    def image_url(body):
        parser = PreviewImage()
        parser.feed(body.decode())
        assert parser.src
        return running_server + parser.src

    with urllib.request.urlopen(running_server + "/") as response:
        original = image_url(response.read())
    plot = mp.plot({"x": [-1, 0, 1], "y": [0.2, 0.5, 0.8]}).layout(1, 3).size(12, 3)
    for panel in range(3):
        plot.line("x", "y", panel=panel).axis_scale(
            "x", "asinh", options={"linear_width": panel + 1}, panel=panel
        )
    fragment = _hx_post(running_server + "/open", {"json": plot.to_json()})
    current = image_url(fragment)
    with urllib.request.urlopen(current) as response:
        png = response.read()
        generation = int(response.headers["X-Mudplot-View-Generation"])
        assert response.headers["Cache-Control"] == "no-store"
    width, height = struct.unpack(">II", png[16:24])
    assert abs(width / height - 4) < 0.01
    with urllib.request.urlopen(running_server + "/fig.png") as response:
        assert (
            response.read() == png
        )  # Legacy download remains the cached native image.
    with pytest.raises(urllib.error.HTTPError) as stale:
        urllib.request.urlopen(original)
    assert stale.value.code == 409
    for query in (
        "view_generation=bad",
        "view_generation=-1",
        "view_generation=",
        "view_generation=1&view_generation=2",
    ):
        with pytest.raises(urllib.error.HTTPError) as invalid:
            urllib.request.urlopen(running_server + "/fig.png?" + query)
        assert invalid.value.code == 400
    edited = _hx_post(
        running_server + "/action/raw",
        {
            "json": json.dumps(
                {
                    "type": "SetAxisScale",
                    "axis": "x",
                    "scale": "asinh",
                    "options": {"linear_width": 4},
                    "panel": 0,
                }
            )
        },
    )
    with urllib.request.urlopen(image_url(edited)) as response:
        assert int(response.headers["X-Mudplot-View-Generation"]) > generation
        assert struct.unpack(">II", response.read()[16:24]) == (width, height)
    with pytest.raises(urllib.error.HTTPError) as old:
        urllib.request.urlopen(current)
    assert old.value.code == 409


def test_open_spec_replaces_the_figure(running_server):
    spec = FigureSpec()
    spec.data.columns = {"a": [1, 2, 3], "b": [3, 2, 1]}
    spec.panels[0].layers.append(LayerSpec(type="line", x="a", y="b"))
    spec.suptitle = "opened"
    _post(running_server + "/open", {"json": json.dumps(spec.to_dict())})
    with urllib.request.urlopen(running_server + "/spec.json") as r:
        loaded = json.loads(r.read())
    assert loaded["suptitle"] == "opened"
    assert loaded["panels"][0]["layers"][0]["x"] == "a"


@pytest.mark.parametrize("htmx", [False, True])
def test_invalid_open_keeps_the_submitted_draft_for_correction(running_server, htmx):
    _post(running_server + "/action", {"type": "set_suptitle", "text": "keep current"})
    with urllib.request.urlopen(running_server + "/spec.json") as response:
        before = response.read()
    payload = '</textarea><script>alert("x")</script>'
    request = urllib.request.Request(
        running_server + "/open",
        data=urlencode({"json": payload}).encode(),
        headers={"HX-Request": "true"} if htmx else {},
    )
    with urllib.request.urlopen(request) as response:
        page = response.read().decode("utf-8")
    assert html.escape(payload) in page and payload not in page
    assert 'class="error"' in page and "Draft not applied yet" in page
    with urllib.request.urlopen(running_server + "/spec.json") as response:
        assert response.read() == before


def test_open_rejects_unknown_fields_even_with_legacy_form_opt_out(running_server):
    body = _hx_post(
        running_server + "/open",
        {"json": '{"theme":{"font":{"famliy":"serif"}}}', "strict_fields": "0"},
    )
    assert b"unknown field: theme.font.famliy" in body


def test_open_invalid_spec_reports_error_and_keeps_current_figure(running_server):
    _post(running_server + "/action", {"type": "set_suptitle", "text": "keep me"})
    for payload in (
        "not json at all",
        '{"dpi":NaN}',
        '{"dpi":100,"dpi":100}',
        '{"dpi":100,"dpi":200}',
        '{"theme":{"font":{"size":11,"size":11}}}',
        '{"theme":{"font":{"size":11,"size":12}}}',
        '{"data":{"columns":{"unused":[{"key":1,"key":1}]}}}',
        '{"data":{"columns":{"unused":[{"key":1,"key":2}]}}}',
        json.dumps({"panels": [{"layers": [{}]}]}),
        *(case["text"] for case in _REVIEW_JSON_BOUNDARIES["invalid_specs"]),
    ):
        _post(running_server + "/open", {"json": payload})
        with urllib.request.urlopen(running_server + "/") as r:
            page = r.read().decode()
        assert 'class="error"' in page
        with urllib.request.urlopen(running_server + "/spec.json") as r:
            assert json.loads(r.read())["suptitle"] == "keep me"
