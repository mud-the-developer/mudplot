"""A dependency-light local interactive editor server.

It uses stdlib ``http.server`` + ``mudplot[render]`` and one vendored,
dependency-free htmx file (``dashboard/static/htmx.min.js``, 0BSD licensed).
There is exactly one piece of session state (``EditorSession``), and it holds
nothing the engine doesn't already model — every edit is a dispatched
``Action``, same as the fluent API.

English by default (per project convention).
"""

from __future__ import annotations

import copy
import functools
import io
import ipaddress
import secrets
import socket
import threading
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import mudplot as mp
from mudplot import actions as A
from mudplot._editor import form_actions
from mudplot._mpl_context import matplotlib_context
from mudplot.capabilities import LAYER_TYPES
from mudplot.io import _loads_json
from mudplot.spec import ClusterCutSpec, ClusterSpec, FigureSpec, LayerSpec
from mudplot.store import Store
from mudplot.validate import assert_valid

from .editor_view import (
    _DRAG_JS,
    LAYER_FORM_TYPES,
    FindingLocation,
    LayerDraft,
    render_app_body,
    render_docs_page,
    render_page,
    render_preflight_page,
)
from .markdown_lite import markdown_to_html
from .samples import sample_columns, sample_figure

__all__ = ["EditorSession", "make_server", "serve"]

_HTMX_JS = (Path(__file__).parent / "static" / "htmx.min.js").read_bytes()
_MAX_BODY_BYTES = 16 * 1024 * 1024
# Forms that both editors offer and the core translates.
_SHARED_FORMS = {
    "add_layer",
    "update_layer",
    "update_legend",
    "set_shared_legend",
    "set_panel_tags",
    "set_series_styles",
    "set_layout_policy",
    "set_layout",
    "set_limits",
}
_CSP = (
    "default-src 'self'; img-src 'self'; script-src 'self'; "
    "style-src 'unsafe-inline'; object-src 'none'; form-action 'self'; "
    "base-uri 'none'; frame-ancestors 'none'"
)


def _is_loopback_address(host: str) -> bool:
    if host.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _is_loopback_host(host: str) -> bool:
    try:
        parsed = urlparse(f"//{host}")
        hostname = parsed.hostname
        _ = parsed.port
    except ValueError:
        return False
    return (
        hostname is not None
        and parsed.username is None
        and parsed.path == ""
        and parsed.query == ""
        and parsed.fragment == ""
        and _is_loopback_address(hostname)
    )


class _EditorStore(Store):
    """A store whose undo and redo treat the actions of one form as one step."""

    def __init__(self, state: FigureSpec | None = None) -> None:
        super().__init__(state)
        # Names the document, also after a restart; undo and redo keep it.
        self.document = secrets.token_hex(8)
        # History positions that belong to the step before them.
        self._joined: set[int] = set()

    def _dispatch(self, action: A.Action) -> None:
        start = len(self._history)
        self._joined = {i for i in self._joined if i < start}
        super()._dispatch(action)

    def dispatch_step(self, actions: list[A.Action]) -> None:
        start = len(self._history)
        for action in actions:
            self._dispatch(action)
        self._joined.update(range(start + 1, len(self._history)))

    def undo(self) -> FigureSpec:
        while len(self._history) - 1 in self._joined:
            super().undo()
        return super().undo()

    def redo(self) -> FigureSpec:
        super().redo()
        while self._redo_stack and len(self._history) in self._joined:
            super().redo()
        return self.state


def _error_text(error: Exception) -> str:
    """The reason in words; only an unexpected error shows its Python type."""
    if isinstance(error, KeyError):
        return f"the form is missing {error}"
    if isinstance(error, (ValueError, TypeError, IndexError)):
        return str(error)
    return f"{type(error).__name__}: {error}"


class EditorSession:
    """One editor's worth of state: a Store plus the last render, if any.

    A thin imperative-shell wrapper -- all real state lives in the Store's
    FigureSpec; this caches the most recent render (PNG bytes + a bit of
    layout info the client needs to place draggable handles) so ``/fig.png``
    doesn't have to re-render on every request, and provides a lock since
    ThreadingHTTPServer handles each request on its own thread.
    """

    def __init__(self) -> None:
        self.store = _EditorStore()
        # Documents that Reset replaced, and those an Undo of Reset replaced.
        self._before: list[tuple[_EditorStore, int]] = []
        self._after: list[tuple[_EditorStore, int]] = []
        self.error: str | None = None
        self.lock = threading.Lock()
        self.png: bytes = b""
        self.layout: dict = {}
        # Which panel the side controls edit and the drag handles belong to.
        # UI state, not figure state, so it lives here rather than in the
        # spec (the spec must stay exactly what a script would produce).
        self.active_panel = 0
        self._response_generation = 0
        self._view_generation = 0
        self._figure_changes = 0
        self.refresh()

    @property
    def revision(self) -> str:
        """Names the document and its content; selecting a panel changes neither."""
        return f"{self.store.document}.{self._figure_changes}"

    def check_form(self, fields: dict[str, str]) -> None:
        """Refuse a form shown for another figure and turn to the panel it names."""
        if fields.get("revision") != self.revision:
            raise ValueError("Figure changed. Look at the current one first.")
        if "panel" in fields:
            panel = _int_field(fields, "panel")
            if panel != self.active_panel:
                self.select_panel(panel)
                if self.error:
                    raise ValueError(self.error)

    def _advance_response(self, *, view_changed: bool) -> None:
        # Order every action reply, but expire forms and images only on success.
        self._response_generation += 1
        if view_changed:
            self._view_generation = self._response_generation

    def select_panel(self, index: int) -> None:
        spec = self.store.state
        n = len(spec.panels)
        if not 0 <= index < max(n, 1):
            raise IndexError(f"no panel {index} (figure has {n})")
        try:
            png, layout = self._render_preview(spec, index)
        except Exception as e:
            self.error = _error_text(e)
            return
        self.active_panel = index
        self.png, self.layout, self.error = png, layout, None

    def _clamp_panel(self) -> int:
        """Keep the selection valid when the layout shrinks under it."""
        n = len(self.store.state.panels)
        if self.active_panel >= n:
            self.active_panel = max(n - 1, 0)
        return self.active_panel

    def action_log(self) -> list[dict]:
        return [A.action_to_dict(a) for a in self.store.history]

    def _commit_store(self, candidate: _EditorStore, active_panel: int) -> None:
        spec = candidate.state
        assert_valid(spec)
        previous = self.store.state.panels
        selected_id = (
            previous[active_panel].panel_id if active_panel < len(previous) else None
        )
        if selected_id is not None:
            active_panel = next(
                (
                    i
                    for i, panel in enumerate(spec.panels)
                    if panel.panel_id == selected_id
                ),
                active_panel,
            )
        active_panel = min(active_panel, max(len(spec.panels) - 1, 0))
        png, layout = self._render_preview(spec, active_panel)
        # A committed edit can change a series name even when 1 == 1.0.
        self._figure_changes += 1
        self.store = candidate
        self.active_panel = active_panel
        self.png, self.layout, self.error = png, layout, None

    def dispatch_safe(self, action) -> None:
        """Apply one action, or a list that undoes as one step."""
        candidate = copy.deepcopy(self.store)
        try:
            if isinstance(action, list):
                candidate.dispatch_step(action)
            else:
                candidate._dispatch(action)
            self._commit_store(candidate, self.active_panel)
            self._after.clear()
        except Exception as e:
            self.error = _error_text(e)

    def undo(self) -> None:
        try:
            if self._before and not self.store.history:
                current = self.store, self.active_panel
                self._commit_store(*self._before[-1])
                self._before.pop()
                self._after.append(current)
                return
            candidate = copy.deepcopy(self.store)
            candidate.undo()
            self._commit_store(candidate, self.active_panel)
        except Exception as e:
            self.error = _error_text(e)

    def redo(self) -> None:
        try:
            if self._after and not self.store._redo_stack:
                current = self.store, self.active_panel
                self._commit_store(*self._after[-1])
                self._after.pop()
                self._before.append(current)
                return
            candidate = copy.deepcopy(self.store)
            candidate.redo()
            self._commit_store(candidate, self.active_panel)
        except Exception as e:
            self.error = _error_text(e)

    def reset(self) -> None:
        """Start an empty figure; the next undo brings the replaced one back."""
        previous, panel = self.store, self.active_panel
        try:
            self._commit_store(_EditorStore(), 0)
            # Reset is a new edit, so steps undone before it cannot be redone.
            previous._redo_stack.clear()
            self._before.append((previous, panel))
            self._after.clear()
        except Exception as e:
            self.error = _error_text(e)

    def load_spec(self, text: str) -> None:
        """Open a saved .mplot.json atomically after validation and rendering."""
        try:
            spec = mp.from_json(text)
            self._commit_store(_EditorStore(spec), 0)
            self._before.clear()
            self._after.clear()
        except Exception as e:
            raise ValueError(f"invalid figure spec: {e}") from e

    def _render_preview(
        self, spec: FigureSpec, active_panel: int
    ) -> tuple[bytes, dict]:
        from mudplot._editor import render_preview

        png, layouts = render_preview(spec)
        return png, layouts[active_panel] if layouts else {}

    @matplotlib_context()
    def refresh(self) -> None:
        """Re-render the current figure, using a placeholder on failure."""
        import matplotlib.pyplot as plt

        spec = self.store.state
        try:
            self.png, self.layout = self._render_preview(spec, self.active_panel)
            self.error = None
            return
        except Exception as e:
            self.error = _error_text(e)
            self.layout = {}

        fig = self._error_figure(self.error)
        try:
            buf = io.BytesIO()
            fig.savefig(buf, format="png", dpi=150)
            self.png = buf.getvalue()
        finally:
            plt.close(fig)

    @matplotlib_context()
    def export(self, fmt: str) -> bytes:
        """Render the current spec to a vector format at its exact configured
        size -- the whole point of the engine, so the editor must not only
        hand out the screen-resolution PNG preview.
        """
        if fmt not in ("pdf", "svg"):
            raise ValueError(f"unsupported export format {fmt!r}")
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from mudplot._render import _save_figure, render

        spec = self.store.state
        assert_valid(spec)
        fig = render(spec, fmt=fmt)
        try:
            buf = io.BytesIO()
            _save_figure(fig, spec, buf, fmt)
        finally:
            plt.close(fig)
        return buf.getvalue()

    @staticmethod
    def _error_figure(message: str):
        import matplotlib.pyplot as plt

        fig, ax = plt.subplots(figsize=(4, 2.2))
        ax.axis("off")
        ax.text(
            0.5,
            0.5,
            f"render error:\n{message}",
            ha="center",
            va="center",
            wrap=True,
            fontsize=9,
            color="#8a2c22",
        )
        return fig


# -- form field -> Action translation --------------------------------------
@functools.lru_cache(maxsize=1)
def _docs_page() -> str:
    """The engine reference as a full HTML page (cached: static per process,
    like the rest of ``mudplot.capabilities()``-derived content).
    """
    return render_docs_page(markdown_to_html(mp.reference_markdown()))


def _float_field(fields: dict, name: str) -> float:
    try:
        return float(fields[name])
    except (KeyError, TypeError, ValueError) as e:
        raise ValueError(f"{name} must be a number") from e


def _int_field(fields: dict, name: str, default=None) -> int:
    try:
        value = fields[name] if default is None else fields.get(name, default)
        return int(value)
    except (KeyError, TypeError, ValueError) as e:
        raise ValueError(f"{name} must be an integer") from e


def _limits_fields(fields: dict) -> list[float] | None:
    lo, hi = fields.get("lo"), fields.get("hi")
    if lo in (None, "") and hi in (None, ""):
        return None
    if lo in (None, "") or hi in (None, ""):
        raise ValueError("both lower and upper limits are required")
    return [_float_field(fields, "lo"), _float_field(fields, "hi")]


def _layer_from_json(fields: dict) -> LayerSpec:
    layer_type = fields.get("layer_type", "")
    if layer_type not in LAYER_TYPES:
        raise ValueError(
            f"unknown layer type {layer_type!r}; valid: {sorted(LAYER_TYPES)}"
        )
    try:
        values = _loads_json(fields.get("layer_json", "{}"))
    except (TypeError, ValueError, RecursionError) as e:
        raise ValueError(f"layer fields must be valid JSON: {e}") from e
    if not isinstance(values, dict):
        raise ValueError("layer fields must be a JSON object")

    missing = [
        name
        for name in LAYER_TYPES[layer_type]["required"]
        if name not in values or values[name] is None or values[name] == ""
    ]
    if missing:
        raise ValueError(f"{layer_type} requires field(s): {', '.join(missing)}")
    layer = LayerSpec.from_dict({**values, "type": layer_type})
    if not isinstance(layer, LayerSpec):  # defensive: generic SpecBase return
        raise TypeError("layer fields did not produce a LayerSpec")
    return layer


def _build_action(
    action_type: str, fields: dict, spec: FigureSpec
) -> A.Action | list[A.Action]:
    if action_type in _SHARED_FORMS:
        actions = form_actions(spec, {**fields, "type": action_type})
        return actions[0] if len(actions) == 1 else actions
    if action_type == "set_cluster_cut":
        panel = _int_field(fields, "panel", 0)
        axis = fields.get("axis")
        if axis not in ("row", "col") or not 0 <= panel < len(spec.panels):
            raise ValueError("cut requires an existing row or column tree")
        layers = spec.panels[panel].layers
        if len(layers) != 1 or layers[0].type != "clustermap":
            raise ValueError("cut requires an existing clustermap")
        layer = layers[0]
        cluster = layer.cluster or ClusterSpec()
        cut = (
            None
            if fields.get("clear") == "1"
            else ClusterCutSpec(
                _float_field(fields, "height"),
                _int_field(fields, "anchor") if fields.get("anchor") else None,
            )
        )
        return A.ReplaceLayer(
            0, replace(layer, cluster=replace(cluster, **{axis + "_cut": cut})), panel
        )
    if action_type == "load_sample":
        return A.SetData(sample_columns(fields["name"]))
    if action_type == "set_theme":
        return A.SetTheme(fields["name"])
    if action_type == "set_style":
        return A.SetStyle(fields["name"])
    if action_type == "set_stroke":
        return A.SetStroke(fields["name"])
    if action_type == "set_journal":
        name = fields.get("name", "none")
        return A.SetJournal(None if name == "none" else name)
    if action_type == "set_palette_profile":
        return A.SetPalette(profile=fields["profile"])
    if action_type == "set_palette":
        return A.SetPalette(
            kind=fields.get("kind"),
            params={
                "colors": None,
                "preset": None,
                "hue_start": _float_field(fields, "hue_start"),
                "chroma": _float_field(fields, "chroma"),
                "lightness": _float_field(fields, "lightness"),
            },
        )
    if action_type == "add_layer_json":
        return A.AddLayer(
            _layer_from_json(fields), panel=_int_field(fields, "panel", 0)
        )
    if action_type == "remove_layer":
        return A.RemoveLayer(
            _int_field(fields, "layer_index"),
            panel=_int_field(fields, "panel", 0),
        )
    if action_type == "set_projection":
        return A.SetProjection(
            fields.get("projection", "2d"),
            panel=_int_field(fields, "panel", 0),
        )
    if action_type == "set_suptitle":
        return A.SetSuptitle(fields.get("text", ""))
    if action_type == "set_title":
        return A.SetTitle(
            fields.get("text", ""),
            panel=_int_field(fields, "panel", 0),
            citation=fields.get("citation") or None,
            href=fields.get("href") or None,
        )
    if action_type == "set_axis_label":
        return A.SetAxisLabel(
            fields["axis"],
            fields.get("text", ""),
            panel=_int_field(fields, "panel", 0),
        )
    if action_type == "set_scale":
        return A.SetScale(
            fields["axis"],
            fields.get("scale", "linear"),
            panel=_int_field(fields, "panel", 0),
        )
    if action_type == "set_secondary_axis":
        return A.SetSecondaryAxis(
            label=fields.get("label", ""),
            scale=fields.get("scale", "linear"),
            limits=_limits_fields(fields),
            panel=_int_field(fields, "panel", 0),
        )
    if action_type == "clear_secondary_axis":
        return A.SetSecondaryAxis(label=None, panel=_int_field(fields, "panel", 0))
    if action_type == "set_z_axis":
        return A.SetZAxis(
            label=fields.get("label", ""),
            scale=fields.get("scale", "linear"),
            limits=_limits_fields(fields),
            panel=_int_field(fields, "panel", 0),
        )
    if action_type == "set_size":
        return A.SetSize(_float_field(fields, "width"), _float_field(fields, "height"))
    if action_type in ("set_legend_position", "reset_legend_position"):
        panel = _int_field(fields, "panel", 0)
        cur = spec.panels[panel].legend
        bbox = (
            None
            if action_type == "reset_legend_position"
            else [_float_field(fields, "x"), _float_field(fields, "y")]
        )
        return A.SetLegend(
            show=cur.show,
            title=cur.title,
            location=cur.location,
            frame=cur.frame,
            panel=panel,
            bbox_to_anchor=bbox,
            ncols=cur.ncols,
            handler=cur.handler,
        )
    if action_type in ("set_title_position", "reset_title_position"):
        panel = _int_field(fields, "panel", 0)
        position = (
            None
            if action_type == "reset_title_position"
            else [_float_field(fields, "x"), _float_field(fields, "y")]
        )
        return A.SetTitlePosition(position, panel=panel)
    if action_type == "set_layer_at":
        return A.SetLayerAt(
            _int_field(fields, "layer_index"),
            [_float_field(fields, "x"), _float_field(fields, "y")],
            panel=_int_field(fields, "panel", 0),
        )
    raise ValueError(f"unknown editor action type {action_type!r}")


def _parse_form(body: bytes) -> dict:
    parsed = parse_qs(
        body.decode("utf-8"), keep_blank_values=True, max_num_fields=1_000
    )
    # A browser sends line breaks as CRLF; the figure stores plain ones.
    return {k: v[0].replace("\r\n", "\n") for k, v in parsed.items()}


_ADD_LAYER_FORMS = {
    "series": "add_layer",
    "annotation": "add_layer",
    "any-layer": "add_layer_json",
}


def _layer_form_origin(
    session: EditorSession, fields: dict[str, str]
) -> tuple[FigureSpec, int]:
    session.check_form(fields)
    return session.store.state, _int_field(fields, "panel")


class _Handler(BaseHTTPRequestHandler):
    session: EditorSession  # set by make_server()

    def log_message(self, format: str, *args) -> None:  # quieter test/dev output
        pass

    def end_headers(self) -> None:
        self.send_header("Content-Security-Policy", _CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        # Native same-origin POST keeps Origin; external navigation gets no referrer.
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _reject_untrusted_request(self, *, mutation: bool = False) -> bool:
        host = self.headers.get("Host", "")
        if not _is_loopback_host(host):
            self.send_error(403, "non-loopback Host is not allowed")
            return True
        if mutation:
            origin = self.headers.get("Origin")
            if self.headers.get("Sec-Fetch-Site") == "cross-site" or (
                origin is not None and origin != f"http://{host}"
            ):
                self._fail(403, "cross-origin mutations are not allowed")
                return True
        return False

    def _fail(self, status: int, reason: str, detail: str | None = None) -> None:
        """Refuse a request; the page shows the reason of its own requests."""
        if self.headers.get("HX-Request") != "true":
            self.send_error(status, reason, detail)
            return
        text = reason if detail is None else f"{reason}: {detail}"
        data = text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _send_html(
        self, body: str, status: int = 200, *, view_generation: int | None = None
    ) -> None:
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        if view_generation is not None:
            self.send_header("X-Mudplot-View-Generation", str(view_generation))
        self.end_headers()
        self.wfile.write(data)

    def _send_bytes(
        self, data: bytes, content_type: str, *, view_generation: int | None = None
    ) -> None:
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        if view_generation is not None:
            self.send_header("X-Mudplot-View-Generation", str(view_generation))
        self.end_headers()
        self.wfile.write(data)

    def _redirect_home(self) -> None:
        self.send_response(303)
        self.send_header("Location", "/")
        self.end_headers()

    def _read_body(self) -> bytes:
        if self.headers.get_all("Transfer-Encoding"):
            raise ValueError("Transfer-Encoding is not supported; send Content-Length")
        lengths = self.headers.get_all("Content-Length", [])
        if len(lengths) > 1:
            raise ValueError("multiple Content-Length headers are not allowed")
        try:
            length = int(lengths[0]) if lengths else 0
        except (TypeError, ValueError) as e:
            raise ValueError("Content-Length must be an integer") from e
        if length < 0:
            raise ValueError("Content-Length must not be negative")
        if length > _MAX_BODY_BYTES:
            raise ValueError("request body exceeds the 16 MiB limit")
        body = self.rfile.read(length) if length else b""
        if len(body) != length:
            raise ValueError("incomplete request body")
        return body

    def _respond_after_action(
        self,
        session: EditorSession,
        *,
        draft_json: str | None = None,
        action_draft: str | None = None,
        layer_draft: LayerDraft | None = None,
    ) -> None:
        """htmx requests get a fragment; ordinary form posts redirect unless
        a rejected draft needs to be displayed for correction.
        """
        session._advance_response(view_changed=session.error is None)
        if self.headers.get("HX-Request") == "true":
            fragment = render_app_body(
                session.store.state,
                session.action_log(),
                session.layout,
                error=session.error,
                active_panel=session._clamp_panel(),
                view_generation=session._view_generation,
                revision=session.revision,
                draft_json=draft_json,
                action_draft=action_draft,
                layer_draft=layer_draft,
            )
            self._send_html(fragment, view_generation=session._response_generation)
        elif (
            draft_json is not None
            or action_draft is not None
            or layer_draft is not None
        ):
            self._send_html(
                render_page(
                    session.store.state,
                    session.action_log(),
                    session.layout,
                    error=session.error,
                    active_panel=session._clamp_panel(),
                    view_generation=session._view_generation,
                    revision=session.revision,
                    draft_json=draft_json,
                    action_draft=action_draft,
                    layer_draft=layer_draft,
                )
            )
        else:
            self._redirect_home()

    def do_GET(self) -> None:
        if self._reject_untrusted_request():
            return
        parsed = urlparse(self.path)
        path = parsed.path
        session = self.session
        if path == "/":
            try:
                query = parse_qs(
                    parsed.query,
                    keep_blank_values=True,
                    max_num_fields=8,
                    encoding="utf-8",
                    errors="strict",
                )
                names = query.get("example", [])
                if len(names) > 1:
                    raise ValueError("ambiguous figure example")
                draft = mp.to_json(sample_figure(names[0])) if names else None
            except ValueError:
                self._send_html("<p>Invalid figure example request.</p>", status=400)
                return
            with session.lock:
                page = render_page(
                    session.store.state,
                    session.action_log(),
                    session.layout,
                    error=session.error,
                    active_panel=session._clamp_panel(),
                    view_generation=session._view_generation,
                    revision=session.revision,
                    draft_json=draft,
                )
            self._send_html(page)
        elif path == "/docs":
            self._send_html(_docs_page())
        elif path == "/static/htmx.min.js":
            self._send_bytes(_HTMX_JS, "application/javascript")
        elif path == "/static/editor.js":
            self._send_bytes(_DRAG_JS.encode("utf-8"), "application/javascript")
        elif path == "/fig.png":
            try:
                with session.lock:
                    query = parse_qs(
                        parsed.query,
                        keep_blank_values=True,
                        max_num_fields=8,
                        encoding="utf-8",
                        errors="strict",
                    )
                    requested = query.get("view_generation", [])
                    if len(requested) > 1:
                        raise ValueError("ambiguous preview generation")
                    expected = (
                        _int_field({"view_generation": requested[0]}, "view_generation")
                        if requested
                        else None
                    )
                    if expected is not None and expected < 0:
                        raise ValueError("view_generation must be nonnegative")
                    generation = session._view_generation
                    stale = expected is not None and expected != generation
                    png = session.png
            except ValueError as error:
                self.send_error(400, str(error))
                return
            if stale:
                self.send_error(
                    409, "stale preview generation; reload the current view"
                )
                return
            # Immutable PNG and generation were captured together. Never hold the
            # session lock during a potentially slow client body write.
            self._send_bytes(png, "image/png", view_generation=generation)
        elif path in ("/fig.pdf", "/fig.svg"):
            fmt = path.rsplit(".", 1)[1]
            with session.lock:
                try:
                    data = session.export(fmt)
                except Exception as e:
                    self.send_error(400, f"{type(e).__name__}: {e}")
                    return
            ctype = "application/pdf" if fmt == "pdf" else "image/svg+xml"
            self._send_bytes(data, ctype)
        elif path == "/spec.json":
            with session.lock:
                text = mp.to_json(session.store.state)
            self._send_bytes(text.encode("utf-8"), "application/json")
        else:
            self.send_error(404, "not found")

    def _preflight(self, fields: dict) -> None:
        session = self.session
        with session.lock:
            revision = session.revision
            if fields.get("revision") != revision:
                self.send_error(409, "Figure changed. Run preflight again.")
                return
            spec = session.store.state
        try:
            text = fields.get("bib", "")
            bib = mp.ReferenceCatalog.from_bib_text(text) if text.strip() else None
            with matplotlib_context():
                report = mp.lint_figure(spec, visual=True, bib=bib)
        except (ValueError, TypeError, ImportError, OSError) as exc:
            self.send_error(400, "Preflight could not measure this figure", str(exc))
            return
        self._send_html(render_preflight_page(report, revision, bib is not None))

    def _locate_finding(self, fields: dict) -> None:
        # A report refers to the input snapshot, never to a matching display name.
        session = self.session
        with session.lock:
            if fields.get("revision") != session.revision:
                self.send_error(409, "This report is stale. Run preflight again.")
                return
            try:
                panel = _int_field(fields, "panel")
                spec = session.store.state
                if not 0 <= panel < len(spec.panels):
                    raise ValueError("No such panel")
                layer = None
                if "layer" in fields:
                    layer = _int_field(fields, "layer")
                    if not 0 <= layer < len(spec.panels[panel].layers):
                        raise ValueError("No such layer")
                entry = None
                if "legend_entry" in fields:
                    entry = _int_field(fields, "legend_entry")
                    if entry < 0:
                        raise ValueError("No such legend entry")
                if panel != session.active_panel:
                    session.select_panel(panel)
                    if session.error:
                        raise ValueError(session.error)
                    session._advance_response(view_changed=True)
                page = render_page(
                    spec,
                    session.action_log(),
                    session.layout,
                    active_panel=panel,
                    view_generation=session._view_generation,
                    revision=session.revision,
                    focus=FindingLocation(panel, layer, fields.get("group"), entry),
                )
            except (ValueError, TypeError, IndexError) as exc:
                self.send_error(400, "Cannot locate this finding", str(exc))
                return
        self._send_html(page)

    def do_POST(self) -> None:
        if self._reject_untrusted_request(mutation=True):
            return
        path = urlparse(self.path).path
        session = self.session
        try:
            fields = _parse_form(self._read_body())
        except (UnicodeDecodeError, ValueError) as e:
            self._fail(400, str(e))
            return
        if path == "/preflight":
            self._preflight(fields)
            return
        if path == "/preflight/locate":
            self._locate_finding(fields)
            return
        if path == "/action":
            action_type = fields.pop("type", "")
            with session.lock:
                origin = fields.get("layer_origin")
                valid_origin = _ADD_LAYER_FORMS.get(origin or "") == action_type
                editable = False
                try:
                    if origin is not None:
                        if not valid_origin:
                            raise ValueError("Unknown layer form origin.")
                        spec, _ = _layer_form_origin(session, fields)
                        kind = fields.get("layer_type", "")
                        if kind not in LAYER_FORM_TYPES[origin]:
                            raise ValueError(
                                f"Unknown layer type {kind!r} for this form."
                            )
                        editable = True
                    else:
                        if "revision" in fields:
                            session.check_form(fields)
                        spec = session.store.state
                    # Unbound clients can still omit the panel. Rendered
                    # controls submit their own panel and revision.
                    fields.setdefault("panel", str(session.active_panel))
                    action = _build_action(action_type, fields, spec)
                    session.dispatch_safe(action)
                except Exception as e:
                    session.error = _error_text(e)
                layer_draft = None
                if session.error and origin is not None:
                    draft_origin = (
                        origin
                        if valid_origin
                        else {
                            "add_layer": "add-layer",
                            "add_layer_json": "any-layer",
                        }.get(action_type)
                    )
                    if draft_origin is not None:
                        layer_draft = LayerDraft(draft_origin, fields, editable)
                self._respond_after_action(session, layer_draft=layer_draft)
        elif path == "/action/raw":
            with session.lock:
                draft = fields.get("json", "{}")
                origin = fields.get("layer_origin")
                origin_layer = None
                try:
                    # The form origin binds recovery, not the editable action target.
                    if origin is not None:
                        if origin != "replace-layer":
                            raise ValueError("Unknown layer form origin.")
                        spec, panel = _layer_form_origin(session, fields)
                        index = _int_field(fields, "origin_layer")
                        if not 0 <= index < len(spec.panels[panel].layers):
                            raise ValueError(
                                "Layer form no longer names an existing layer."
                            )
                        origin_layer = index
                    elif "revision" in fields:
                        session.check_form(fields)
                    data = _loads_json(draft)
                    action = A.action_from_dict(data)
                    session.dispatch_safe(action)
                except Exception as e:
                    session.error = _error_text(e)
                layer_draft = (
                    LayerDraft(
                        "replace-layer", fields, origin_layer is not None, origin_layer
                    )
                    if session.error and origin is not None
                    else None
                )
                action_draft = (
                    draft
                    if session.error
                    and origin is None
                    and "advanced" in fields
                    and fields.get("revision", session.revision) == session.revision
                    else None
                )
                self._respond_after_action(
                    session, action_draft=action_draft, layer_draft=layer_draft
                )
        elif path == "/undo":
            with session.lock:
                session.undo()
                self._respond_after_action(session)
        elif path == "/redo":
            with session.lock:
                session.redo()
                self._respond_after_action(session)
        elif path == "/open":
            with session.lock:
                draft = fields.get("json", "")
                try:
                    session.load_spec(draft)
                except Exception as e:
                    session.error = _error_text(e)
                self._respond_after_action(
                    session,
                    draft_json=draft if session.error else None,
                )
        elif path == "/select-panel":
            with session.lock:
                try:
                    session.select_panel(_int_field(fields, "panel", 0))
                except Exception as e:
                    session.error = _error_text(e)
                self._respond_after_action(session)
        elif path == "/reset":
            with session.lock:
                session.reset()
                self._respond_after_action(session)
        else:
            self._fail(404, "not found")


class _IPv6ThreadingHTTPServer(ThreadingHTTPServer):
    address_family = socket.AF_INET6


def make_server(
    host: str = "127.0.0.1", port: int = 8765, session: EditorSession | None = None
) -> ThreadingHTTPServer:
    """Build (but don't start) an editor HTTP server."""
    if not _is_loopback_address(host):
        raise ValueError("dashboard editor only accepts a loopback bind address")
    bound_session = session or EditorSession()
    handler_cls = type("_BoundHandler", (_Handler,), {"session": bound_session})
    server_type = _IPv6ThreadingHTTPServer if ":" in host else ThreadingHTTPServer
    return server_type((host, port), handler_cls)


def serve(host: str = "127.0.0.1", port: int = 8765) -> None:
    """Start the editor and block until interrupted (Ctrl+C)."""
    server = make_server(host, port)
    display_host = f"[{host}]" if ":" in host else host
    url = f"http://{display_host}:{port}/"
    print(f"mudplot editor running at {url} (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
