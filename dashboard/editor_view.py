"""Pure HTML rendering for the interactive editor.

No I/O here — every function takes plain data (the current spec, the action
log, an optional error, and a bit of last-render layout info) and returns an
HTML string. This keeps the view layer testable without spinning up a real
HTTP server, and keeps `editor_server.py` a thin wiring layer around it.

``render_page`` returns the full page (used for the initial ``GET /``);
``render_app_body`` returns just the inner content htmx swaps in after every
action, so edits update in place instead of a full page navigation.

English by default (per project convention); this is the human-facing UI.
"""

from __future__ import annotations

import html
import json
from dataclasses import dataclass
from pathlib import Path

from mudplot import LintReport
from mudplot._editor import form_data
from mudplot._layout import allocated_ids
from mudplot.actions import (
    ReplaceLayer,
    SetFacetTemplate,
    SetSharedGuides,
    action_to_dict,
)
from mudplot.capabilities import COORDINATE_PIPELINE, LAYER_TYPES, PROJECTIONS
from mudplot.spec import FigureSpec, PaletteSpec
from mudplot.theme import (
    AVAILABLE_JOURNALS,
    AVAILABLE_STROKES,
    AVAILABLE_THEMES,
    CATEGORICAL_PROFILES,
    PAPER_STYLES,
)

from .samples import FIGURE_SAMPLES, SAMPLES

__all__ = ["render_app_body", "render_docs_page", "render_page"]

_PALETTE_KINDS = ("qualitative", "sequential", "diverging")
LAYER_FORM_TYPES = {
    "series": ("line", "scatter", "bar", "errorbar", "band"),
    "annotation": ("text", "annotate"),
    "any-layer": LAYER_TYPES,
}
# focus-scroll:false: htmx otherwise scrolls the refocused element into
# view after a swap, yanking the sidebar away from where the user was.
_SWAP = "innerHTML focus-scroll:false"

_STYLE = """
:root {
  color-scheme: light;
  --bg: #f6f7f9; --panel: #ffffff; --border: #e4e6eb; --text: #1a1d23;
  --muted: #6b7280; --accent: #2563eb; --accent-ink: #ffffff;
  --danger-bg: #fef2f2; --danger-border: #fca5a5; --danger-ink: #991b1b;
  --radius: 10px;
}
* { box-sizing: border-box; }
body { font-family: -apple-system, "Segoe UI", Inter, Helvetica, Arial, sans-serif;
       margin: 0; color: var(--text); background: var(--bg); }
header { padding: .8rem 1.4rem; background: #14161a; color: white;
         display: flex; align-items: baseline; gap: 1rem; flex-wrap: wrap; }
header h1 { margin: 0; font-size: 1.05rem; font-weight: 600; }
header .sub { color: #9aa1ad; font-size: .8rem; flex: 1 1 auto; }
main { padding: 1rem; }
#app-body { display: grid; grid-template-columns: 320px minmax(0, 1fr); gap: 1rem;
       align-items: start; }
.inspector { height: calc(100dvh - 100px); overflow: auto; padding-right: .5rem; }
.workspace { min-width: 0; position: sticky; top: 1rem; }
.workspace > .panel:first-child { min-height: 65vh; background: #e9edf3;
       background-image: radial-gradient(#cbd2dc 1px, transparent 1px);
       background-size: 16px 16px; padding: 1.5rem; }
.workspace figure { display: grid; place-items: center; min-height: 55vh; }
.workspace .preview-wrap { box-shadow: 0 12px 40px #18243a20; }
details summary { cursor: pointer; font-size: .85rem; font-weight: 600;
       padding: .7rem 0; color: var(--text); }
details summary:focus-visible { outline: 2px solid var(--accent); }
@media (max-width: 800px) {
  #app-body { grid-template-columns: minmax(0, 1fr); }
  .workspace { grid-row: 1; position: static; }
  .inspector { height: auto; overflow: visible; }
  .workspace > .panel:first-child { min-height: 0; padding: .5rem; }
  .workspace figure { min-height: 0; }
  header .sub { display: none; }
}
.panel { background: var(--panel); border: 1px solid var(--border);
         border-radius: var(--radius); padding: .9rem 1rem; margin-bottom: .85rem;
         box-shadow: 0 1px 2px rgba(16,24,40,.04); }
.panel h2 { font-size: .82rem; margin: 0 0 .6rem; color: #374151;
            text-transform: uppercase; letter-spacing: .04em; font-weight: 700; }
label, .field-label { display: block; font-size: .78rem; color: var(--muted);
        margin: .55rem 0 .2rem; font-weight: 500; }
label > input, label > select, label > textarea { margin-top: .2rem; }
input, select, textarea { width: 100%; box-sizing: border-box; padding: .4rem .55rem;
       border: 1px solid #d1d5db; border-radius: 6px; font-size: .85rem;
       background: white; color: var(--text); }
input:focus, select:focus, textarea:focus { outline: 2px solid var(--accent);
       outline-offset: 1px; border-color: var(--accent); }
.check { color: var(--text); }
.check input[type="checkbox"] { width: auto; margin: 0 .4rem 0 0;
       vertical-align: -.1em; }
.findings { padding-left: 1.4rem; }
.findings li { padding: .7rem 0; border-bottom: 1px solid var(--border);
               overflow-wrap: anywhere; }
.findings p { margin: .4rem 0; }
textarea { font-family: ui-monospace, "SF Mono", monospace; min-height: 4.5rem; }
button, a.button-link { margin-top: .6rem; padding: .42rem .85rem; border: none;
         border-radius: 6px; background: var(--accent); color: var(--accent-ink);
         cursor: pointer; font-size: .82rem; font-weight: 600;
         transition: filter .1s ease; }
a.button-link { display: inline-block; text-decoration: none; }
button:hover, a.button-link:hover { filter: brightness(1.08); }
button.secondary, a.button-link.secondary { background: #eef0f3; color: var(--text);
         border: 1px solid #d7dae0; }
button.danger { background: #fff; color: #b91c1c; border: 1px solid #fca5a5; }
.row { display: flex; gap: .5rem; }
.row > * { flex: 1; }
.error, .notice { grid-column: 1 / -1; position: sticky; top: .5rem; z-index: 5;
         padding: .6rem .8rem; border-radius: var(--radius); font-size: .84rem;
         white-space: pre-wrap; overflow-wrap: anywhere; max-height: 40dvh;
         overflow: auto; box-shadow: 0 4px 16px rgba(16,24,40,.14);
         border: 1px solid var(--danger-border); background: var(--danger-bg);
         color: var(--danger-ink); }
.notice { border-color: #fcd34d; background: #fffbeb; color: #713f12; }
.error .notice { position: static; max-height: none; margin-top: .5rem;
         box-shadow: none; }
textarea.line { font-family: inherit; min-height: 0; resize: vertical;
         line-height: 1.35; field-sizing: content; }
.unapplied { border-color: #b45309; box-shadow: inset 3px 0 0 #b45309; }
.swatches { display: flex; gap: .35rem; align-items: center; }
.swatches input[type=color] { flex: 0 0 2.1rem; height: 2.1rem; padding: .15rem; }
.swatches input.automatic { opacity: .35; }
.series-row { padding: .45rem 0 .55rem; border-bottom: 1px solid #f0f1f3; }
.series-row strong { font-size: .82rem; overflow-wrap: anywhere; }
.series-row .row > label { margin-top: .25rem; }
.form-title { margin: 1.1rem 0 .3rem; font-size: .85rem; }
[hidden] { display: none !important; }
form:has(option[value="band"]:checked) .not-band,
form:not(:has(option:is([value="band"], [value="errorbar"]):checked)) .bounds,
form:not(:has(option[value="errorbar"]:checked)) .errors { display: none; }
figure { margin: 0; text-align: center; }
.preview-wrap { position: relative; display: inline-block; max-width: 100%;
       border: 1px solid var(--border); border-radius: 8px; overflow: visible;
       background: repeating-conic-gradient(
       #f0f1f3 0% 25%, white 0% 50%) 50% / 16px 16px; }
.preview-wrap img { display: block; max-width: 100%; border: 0;
             border-radius: 8px; background: white; }
.log { font-family: ui-monospace, "SF Mono", monospace; font-size: .72rem;
       color: #4b5563; max-height: 220px; overflow: auto; background: #fafbfc;
       padding: .6rem; border-radius: 8px; border: 1px solid var(--border); }
.log div { padding: .18rem 0; border-bottom: 1px solid #eef0f2; word-break: break-all; }
.log div:last-child { border-bottom: none; }
.hint { font-size: .74rem; color: var(--muted); margin-top: .35rem; line-height: 1.4; }
.samples { display: flex; flex-wrap: wrap; gap: .4rem; }
.samples button { margin-top: 0; }
.layer-row { display: flex; justify-content: space-between; align-items: center;
             gap: .5rem; padding: .35rem 0; border-bottom: 1px solid #f0f1f3;
             font-size: .8rem; }
.layer-row:last-child { border-bottom: none; }
.layer-row form { margin: 0; }
.layer-row button { margin-top: 0; padding: .2rem .55rem; font-size: .75rem; }
.layer-row code { background: #f0f1f3; padding: .05rem .35rem; border-radius: 4px; }
.btn-row { display: flex; gap: .5rem; flex-wrap: wrap; }
.panel-btn { min-width: 2.2rem; }
.panel-btn.active { background: var(--accent); color: var(--accent-ink); }
.btn-row form { margin: 0; }
.drag-handle { position: absolute; width: 20px; height: 20px; margin: -10px 0 0 -10px;
       padding: 0; border: 0; border-radius: 50%; display: flex;
       align-items: center; justify-content: center; cursor: grab; font-size: 11px;
       user-select: none; touch-action: none; color: white;
       box-shadow: 0 0 0 2px white, 0 1px 3px rgba(0,0,0,.35); }
.drag-handle:active { cursor: grabbing; }
.drag-handle:focus { outline: 2px solid #0a5; outline-offset: 1px; }
.drag-handle.legend { background: #2563eb; }
.drag-handle.title { background: #7c3aed; }
.drag-handle.layer-at { background: #059669; }
nav.tabs { display: flex; gap: 1.1rem; }
nav.tabs .navtab { color: #9aa1ad; text-decoration: none; font-size: .84rem;
       padding-bottom: .15rem; font-weight: 500; }
nav.tabs .navtab.active { color: white; border-bottom: 2px solid var(--accent); }
.docs { max-width: 880px; margin: 0 auto; padding: 1.4rem 1.6rem; background: white;
       border-radius: var(--radius); border: 1px solid var(--border); }
.docs h1, .docs h2, .docs h3 { color: #1f2430; }
.docs table { border-collapse: collapse; width: 100%; margin: .75rem 0 1.25rem; }
.docs th, .docs td { border: 1px solid #e4e6eb; padding: .4rem .6rem; text-align: left;
       font-size: .86em; }
"""

# The two editors serve the same external, CSP-safe interaction client.
_DRAG_JS = (Path(__file__).parent / "static" / "editor.js").read_text(encoding="utf-8")


def _nav_html(active: str) -> str:
    def tab(href: str, label: str, key: str) -> str:
        cls = " active" if key == active else ""
        current = ' aria-current="page"' if key == active else ""
        return f'<a class="navtab{cls}" href="{href}"{current}>{label}</a>'

    return (
        '<nav class="tabs">'
        + tab("/", "Editor", "editor")
        + tab("/docs", "Docs", "docs")
        + "</nav>"
    )


def _esc(s) -> str:
    return html.escape(str(s))


def _option(value: str, selected: str) -> str:
    sel = " selected" if value == selected else ""
    return f'<option value="{_esc(value)}"{sel}>{_esc(value)}</option>'


def _select(name: str, options, selected: str, extra: str = "") -> str:
    opts = "".join(_option(o, selected) for o in options)
    return f'<select name="{_esc(name)}" {extra}>{opts}</select>'


def _column_datalist(spec: FigureSpec, list_id: str) -> str:
    opts = "".join(f'<option value="{_esc(c)}">' for c in spec.data.columns)
    return f'<datalist id="{list_id}">{opts}</datalist>'


def _field(label: str, control: str) -> str:
    """A label bound to its control.

    Nesting gives the association implicitly, so there are no ids to keep
    unique across fragments that get swapped in and out -- without it a
    screen reader (and any assistive tech) reads an unlabelled input.
    """
    return f"<label>{label}{control}</label>"


def _line_field(label: str, name: str, value: str, extra: str = "") -> str:
    """One-line text that may hold line breaks; Enter applies it (editor.js)."""
    rows = value.count("\n") + 1
    # Some tools read the text inside a label as part of its name.
    return _field(
        label,
        f'<textarea class="line" name="{name}" rows="{rows}" '
        f'aria-label="{_esc(label)}" {extra}>{_textarea_value(value)}</textarea>',
    )


def _column_input(name: str, value: str, extra: str = "") -> str:
    return f'<input name="{name}" list="cols" value="{_esc(value)}" {extra}>'


def _check(label: str, name: str, checked: bool) -> str:
    return (
        f'<label class="check"><input type="checkbox" name="{name}" value="1"'
        f"{' checked' if checked else ''}>{_esc(label)}</label>"
    )


def _choice(name: str, options, selected: str, extra: str = "") -> str:
    """A select of ``[value, label]`` pairs; an unlisted value stays selectable."""
    if selected not in [value for value, _ in options]:
        options = [*options, [selected, selected]]
    items = "".join(
        f'<option value="{_esc(value)}"{" selected" if value == selected else ""}>'
        f"{_esc(label)}</option>"
        for value, label in options
    )
    return f'<select name="{name}" {extra}>{items}</select>'


def _error_banner(error: str | None) -> str:
    if not error:
        return ""
    return (
        f'<div class="error" role="alert"><strong>Not applied:</strong> {_esc(error)}'
        "\nThe figure is unchanged. Correct the value and apply it again.</div>"
    )


@dataclass(frozen=True)
class LayerDraft:
    origin: str
    fields: dict[str, str]
    editable: bool
    layer: int | None = None

    def for_form(self, origin: str) -> dict[str, str]:
        return self.fields if self.editable and self.origin == origin else {}


def _textarea_value(text: str) -> str:
    # HTML discards the first literal LF after the opening textarea tag.
    return "\n" + _esc(text)


def _rejected_layer_draft(draft: LayerDraft) -> str:
    fields = draft.fields
    if draft.origin == "replace-layer":
        text = fields.get("json", "")
    elif draft.origin == "any-layer":
        text = fields.get("layer_json", "")
    else:
        names = (
            *("layer_type", "x", "y", "yerr", "xerr", "y_lower", "y_upper"),
            *("group", "label", "citation", "href", "text"),
        )
        text = json.dumps(
            {key: fields[key] for key in names if key in fields},
            ensure_ascii=False,
            indent=2,
        )
    kind = fields.get("layer_type")
    return (
        '<div class="panel rejected-layer-draft">'
        + _field(
            "Rejected layer draft (read-only)",
            f'<textarea readonly spellcheck="false">{_textarea_value(text)}</textarea>',
        )
        + (
            f'<p class="hint">Submitted layer type: {_esc(kind or "(empty)")}</p>'
            if kind is not None
            else ""
        )
        + '<p class="hint">Open the current layer form before making another edit.</p>'
        + "</div>"
    )


def _draft_value(fields: dict[str, str], name: str, default: str = "") -> str:
    return f'value="{_esc(fields.get(name, default))}"'


def _hx_form(
    action: str, hidden: dict, body: str, button: str = "Apply", *, draft: str = ""
) -> str:
    """One form; ``draft`` names it when its hidden fields can change (editor.js)."""
    hidden_inputs = "".join(
        f'<input type="hidden" name="{_esc(k)}" value="{_esc(v)}">'
        for k, v in hidden.items()
    )
    draft_attr = f' data-draft="{_esc(draft)}"' if draft else ""
    return (
        f'<form method="post" action="{_esc(action)}" '
        f'hx-post="{_esc(action)}" hx-target="#app-body" '
        f'hx-swap="{_SWAP}"{draft_attr}>'
        f"{hidden_inputs}{body}"
        f'<button type="submit">{_esc(button)}</button>'
        "</form>"
    )


def _samples_panel() -> str:
    buttons = "".join(
        _hx_form(
            "/action",
            {"type": "load_sample", "name": name},
            "",
            name,
        ).replace("<button", '<button class="secondary"')
        for name in SAMPLES
    )
    figures = "".join(
        f'<a class="button-link secondary" href="/?example={_esc(name)}#open-figure">'
        f"{_esc(label)}</a>"
        for name, (label, _, _) in FIGURE_SAMPLES.items()
    )
    return (
        f'<div class="panel samples"><h2>Sample data</h2>{buttons}</div>'
        '<div class="panel"><h2>Complete figure drafts</h2>'
        '<p class="hint">Loads the Open form only. Your current figure stays '
        "unchanged until you press Open figure.</p>"
        f'<div class="btn-row">{figures}</div></div>'
    )


def _theme_panel(spec: FigureSpec, generation: int) -> str:
    selected = spec.theme.name
    options = "".join(_option(name, selected) for name in AVAILABLE_THEMES)
    if selected not in AVAILABLE_THEMES:
        options = (
            '<option value="" disabled selected>Custom / choose a theme</option>'
            + options
        )
    theme_select = f'<select name="name" required>{options}</select>'
    theme_form = _hx_form(
        "/action",
        {"type": "set_theme", "view_generation": generation},
        _field("Theme", theme_select),
    )
    style_options = "".join(
        f'<option value="{_esc(key)}" data-description="{_esc(style.description)}">'
        f"{_esc(style.label)}</option>"
        for key, style in PAPER_STYLES.items()
    )
    style_select = (
        '<select id="paper-style" name="name" required '
        'aria-describedby="paper-style-hint">'
        '<option value="" disabled selected>Choose a style</option>'
        f"{style_options}</select>"
    )
    hint = "Keeps the palette and figure size."
    if spec.journal:
        hint += " The active journal overrides fonts and axis width."
    style_form = _hx_form(
        "/action",
        {"type": "set_style", "view_generation": generation},
        _field("Paper style", style_select)
        + '<div class="hint" id="paper-style-hint">'
        + '<span id="style-description" aria-live="polite">'
        + f"Changes the frame and font family.</span> {hint}</div>",
        button="Apply style",
    )
    weights = "".join(
        f'<option value="{name}"{" selected" if name == spec.theme.stroke else ""}>'
        f"{name.title()}</option>"
        for name in AVAILABLE_STROKES
    )
    placeholder = " selected" if spec.theme.stroke is None else ""
    stroke_form = _hx_form(
        "/action",
        {"type": "set_stroke", "view_generation": generation},
        _field(
            "Stroke weight",
            '<select name="name" required>'
            f'<option value="" disabled{placeholder}>Choose a weight</option>'
            f"{weights}</select>",
        )
        + '<div class="hint">Fine for dense plots, bold for sparse plots.</div>',
        button="Apply weight",
    )
    journal_opts = ("none", *AVAILABLE_JOURNALS)
    journal_select = _select("name", journal_opts, spec.journal or "none")
    journal_form = _hx_form(
        "/action",
        {"type": "set_journal", "view_generation": generation},
        _field("Journal", journal_select),
    )
    body = theme_form + style_form + stroke_form + journal_form
    return f'<div class="panel"><h2>Theme &amp; journal</h2>{body}</div>'


def _palette_panel(spec: FigureSpec, generation: int) -> str:
    p = spec.theme.palette
    kind_select = _select("kind", _PALETTE_KINDS, p.kind)
    body = (
        _field("Kind", kind_select)
        + _field(
            "Hue start",
            f'<input type="number" step="any" name="hue_start" '
            f'value="{p.hue_start!r}">',
        )
        + _field(
            "Chroma",
            f'<input type="number" step="any" name="chroma" value="{p.chroma!r}">',
        )
        + _field(
            "Lightness",
            f'<input type="number" step="any" name="lightness" '
            f'value="{p.lightness!r}">',
        )
    )
    cycle = None if p.colors is None else tuple(p.colors)
    selected = next(
        (
            key
            for key, profile in CATEGORICAL_PROFILES.items()
            if p.kind == "qualitative"
            and p.preset is None
            and cycle == profile.colors
            and (cycle is not None or p == PaletteSpec())
            and spec.theme.redundant_encoding == profile.redundant
        ),
        "",
    )
    options = "".join(
        f'<option value="{_esc(key)}"{" selected" if key == selected else ""}>'
        f"{_esc(profile.label)}</option>"
        for key, profile in CATEGORICAL_PROFILES.items()
    )
    selector = _field(
        "Categorical palette",
        '<select name="profile" required><option value="" disabled'
        f"{'' if selected else ' selected'}>Custom / choose a palette</option>"
        f"{options}</select>",
    )
    profiles = _hx_form(
        "/action",
        {"type": "set_palette_profile", "view_generation": generation},
        selector,
        button="Apply palette",
    )
    generator = _hx_form(
        "/action",
        {"type": "set_palette", "view_generation": generation},
        body,
        button="Generate palette",
    )
    return f'<div class="panel"><h2>Palette</h2>{profiles}{generator}</div>'


def _panels_panel(
    spec: FigureSpec, active: int, panel_fields: dict[str, int], panels: list[dict]
) -> str:
    """Grid size, plus which panel every other control edits."""
    # layout=None means "1 x n_panels" (the renderer's own default), so show
    # what will actually be drawn rather than a blank field.
    rows, cols = spec.layout or [1, max(len(spec.panels), 1)]
    size_body = (
        '<div class="row"><div>'
        + _field("Rows", f'<input type="number" min="1" name="rows" value="{rows}">')
        + "</div><div>"
        + _field("Columns", f'<input type="number" min="1" name="cols" value="{cols}">')
        + "</div></div>"
    )
    if len(spec.panels) > 1:
        # editor.js names the panels that a smaller grid would drop.
        size_body += (
            f'<div class="grid-loss" data-panels="{_esc(json.dumps(panels))}" hidden>'
            '<label class="check"><input type="checkbox" name="remove" value="1">'
            "<span></span></label></div>"
        )
    layout_form = _hx_form(
        "/action",
        {"type": "set_layout", "view_generation": panel_fields["view_generation"]},
        size_body,
        "Set grid",
    )
    projection_form = _hx_form(
        "/action",
        {"type": "set_projection", **panel_fields},
        _field(
            "Active panel projection",
            _select(
                "projection",
                PROJECTIONS,
                spec.panels[active].projection if spec.panels else "2d",
            ),
        ),
        "Set projection",
    )

    n = len(spec.panels)
    if n <= 1:
        picker = '<div class="hint">One panel. Add rows/columns to split it.</div>'
    else:
        buttons = "".join(
            _hx_form(
                "/select-panel",
                {"panel": i},
                "",
                f"{i}: {spec.panels[i].panel_id or '(anonymous)'}",
            ).replace(
                "<button",
                '<button aria-pressed="true" class="panel-btn active"'
                if i == active
                else '<button aria-pressed="false" class="panel-btn secondary"',
            )
            for i in range(n)
        )
        picker = (
            '<div role="group" aria-label="Active panel">'
            '<span class="field-label">Editing panel</span>'
            f'<div class="btn-row">{buttons}</div></div>'
        )
    return (
        f'<div class="panel"><h2>Panels</h2>{layout_form}{picker}'
        f"{projection_form}</div>"
    )


def _layout_panel(spec: FigureSpec, active: int, generation: int) -> str:
    """Typed public-action forms, not a second layout implementation."""
    panel = spec.panels[active]
    ids = [p.panel_id for p in spec.panels]

    def action_form(label, value):
        body = _field(
            label,
            '<textarea name="json" rows="6">'
            + _esc(json.dumps(value, indent=2))
            + "</textarea>",
        )
        return _hx_form("/action/raw", {"view_generation": generation}, body, label)

    forms = []
    if spec.panel_layout is not None:
        placements = {}
        for item in spec.panels:
            assert item.placement is not None
            placements[item.panel_id] = item.placement.to_dict()
        assert panel.placement is not None
        forms.append(
            action_form(
                "Apply complete panel layout",
                {
                    "type": "SetPanelLayout",
                    "layout": spec.panel_layout.to_dict(),
                    "placements": placements,
                },
            )
        )
        forms.append(
            action_form(
                "Move active panel",
                {
                    "type": "SetPanelPlacement",
                    "panel_id": panel.panel_id,
                    "placement": panel.placement.to_dict(),
                },
            )
        )
    mosaic_ids = allocated_ids(spec)
    forms.append(
        action_form(
            "Apply mosaic",
            {
                "type": "SetMosaic",
                "rows": [mosaic_ids],
                "width_ratios": [1] * len(ids),
            },
        )
    )
    forms.append(
        action_form(
            "Nest current grid",
            {
                "type": "NestLayout",
                "rows": 1,
                "cols": 2,
                "row": 0,
                "col": 0,
                "width_ratios": [3, 1],
            },
        )
    )
    if panel.panel_id is not None:
        forms.append(
            action_form(
                "Add inset panel",
                {
                    "type": "AddInset",
                    "parent": panel.panel_id,
                    "bounds": [0.1, 0.1, 0.3, 0.3],
                },
            )
        )
        forms.append(
            action_form(
                "Rename active panel",
                {
                    "type": "RenamePanel",
                    "panel_id": panel.panel_id,
                    "new_id": panel.panel_id,
                },
            )
        )
        forms.append(
            action_form(
                "Reorder panels",
                {
                    "type": "ReorderPanels",
                    "panel_ids": ids,
                },
            )
        )
        forms.append(
            action_form(
                "Remove active leaf panel",
                {
                    "type": "RemovePanel",
                    "panel_id": panel.panel_id,
                },
            )
        )
    return (
        '<details data-key="panel-layout">'
        "<summary>Layout · mosaic, nested, inset</summary>"
        '<div class="panel"><p class="hint">Edit these typed JSON actions. Mosaic rows '
        "use stable IDs or null empty positions; repeated IDs must form rectangles. "
        "Cell spans use zero-based row/col; inset bounds are parent-axes fractions. "
        "First choose mosaic/nest to assign anonymous panels IDs. All existing IDs "
        "must remain present unless explicitly removed. Nesting, reordering and "
        "placement preserve live facet ownership; removing a live cell leaves "
        "saved materialized views.</p>" + "".join(forms) + "</div></details>"
    )


def _layer_panel(
    spec: FigureSpec, panel_fields: dict[str, int], fields: dict[str, str]
) -> str:
    type_select = _select(
        "layer_type", LAYER_FORM_TYPES["series"], fields.get("layer_type", "line")
    )
    dl = _column_datalist(spec, "cols")
    available = _esc(", ".join(spec.data.columns)) or "(none — load sample data first)"
    body = (
        _field("Layer type", type_select)
        + _field(
            "x column",
            f'<input name="x" list="cols" placeholder="x" {_draft_value(fields, "x")}>',
        )
        + '<div class="not-band">'
        + _field(
            "y column",
            f'<input name="y" list="cols" placeholder="y" {_draft_value(fields, "y")}>',
        )
        + '</div><div class="errors">'
        + _field("Error column (±)", _column_input("yerr", fields.get("yerr", "")))
        + _field("x error column (±)", _column_input("xerr", fields.get("xerr", "")))
        + '</div><div class="bounds">'
        + _field("Lower column", _column_input("y_lower", fields.get("y_lower", "")))
        + _field("Upper column", _column_input("y_upper", fields.get("y_upper", "")))
        + '</div><p class="hint errors">An error bar needs an error column, or a lower '
        "and an upper column with absolute values.</p>"
        + _field(
            "group column (optional)",
            '<input name="group" list="cols" placeholder="" '
            f"{_draft_value(fields, 'group')}>",
        )
        + _line_field("Legend label (optional)", "label", fields.get("label", ""))
        + _reference_fields(fields)
        + f"{dl}"
        f'<div class="hint">Available columns: {available}</div>'
    )
    form = _hx_form(
        "/action",
        {"type": "add_layer", "layer_origin": "series", **panel_fields},
        body,
        "Add layer",
        draft="add series",
    )
    return f'<div class="panel"><h2>Add layer</h2>{form}</div>'


def _reference_fields(fields: dict[str, str]) -> str:
    """Citation/link metadata, rendered per output format (see mudplot.PREAMBLE)."""
    return (
        _field(
            "Citation key (optional)",
            '<input name="citation" placeholder="fischler1981" '
            f"{_draft_value(fields, 'citation')}>",
        )
        + _field(
            "Link (optional)",
            '<input name="href" placeholder="https://doi.org/..." '
            f"{_draft_value(fields, 'href')}>",
        )
        + '<div class="hint">PGF export turns these into \\figcite{}/\\href{} for '
        "the paper to resolve; SVG makes a clickable link; PNG/PDF ignore them.</div>"
    )


def _annotation_panel(
    panel_fields: dict[str, int], fields: dict[str, str], form: dict
) -> str:
    def position(name: str, start: str) -> str:
        kind = "text" if name in form["dates"] else "number"
        return _field(
            name,
            f'<input type="{kind}" step="any" name="{name}" '
            f"{_draft_value(fields, name, start)}>",
        )

    body = (
        _field(
            "Kind",
            _select(
                "layer_type",
                LAYER_FORM_TYPES["annotation"],
                fields.get("layer_type", "text"),
            ),
        )
        + _line_field("Text", "text", fields.get("text", ""), 'placeholder="label"')
        + f'<div class="row">{position("x", form["center"][0])}'
        f"{position('y', form['center'][1])}</div>"
        '<div class="hint">Starts in the middle of the visible range, in data '
        "coordinates. Drag it into place on the preview afterwards.</div>"
    )
    added = _hx_form(
        "/action",
        {"type": "add_layer", "layer_origin": "annotation", **panel_fields},
        body,
        "Add annotation",
        draft="add annotation",
    )
    return f'<div class="panel"><h2>Add text / annotation</h2>{added}</div>'


def _layer_template(kind: str) -> str:
    """Example fields of the types that need more columns than x and y."""
    extra = {"band": {"y": "lower", "y2": "upper"}, "errorbar": {"yerr": "error"}}
    if kind not in extra:
        return ""
    text = json.dumps({"x": "x", "y": "y", **extra[kind]}, indent=2)
    return f' data-template="{_esc(text)}"'


def _all_layers_panel(panel_fields: dict[str, int], fields: dict[str, str]) -> str:
    selected = fields.get("layer_type")
    options = "".join(
        f'<option value="{_esc(name)}"{" selected" if name == selected else ""}'
        f"{_layer_template(name)}>{_esc(name)} — required: "
        f"{_esc(', '.join(meta['required']) or 'none')}</option>"
        for name, meta in LAYER_TYPES.items()
    )
    sample = '{\n  "x": "x",\n  "y": "y"\n}'
    text = fields.get("layer_json", sample)
    field_reference = "".join(
        '<div class="layer-field-reference">'
        f"<code>{_esc(name)}</code><br>"
        f"required: {_esc(', '.join(meta['required']) or 'none')}<br>"
        f"optional: {_esc(', '.join(meta['optional']) or 'none')}"
        "</div>"
        for name, meta in LAYER_TYPES.items()
    )
    body = (
        _field("Layer type", f'<select name="layer_type">{options}</select>')
        + _field(
            "Layer fields (JSON object)",
            f'<textarea name="layer_json" data-sample="{_esc(sample)}" '
            'spellcheck="false">'
            f"{_textarea_value(text)}</textarea>",
        )
        + '<div class="hint">The selected type is authoritative. Any '
        "<code>LayerSpec</code> field is accepted, including citation/href and "
        "array-valued at/to/levels/bins. Invalid or unknown fields are rejected."
        "</div>"
        + (
            '<details data-key="coordinate-pipeline"><summary>Coordinate '
            "pipeline</summary>"
        )
        + "<p>Include <code>&quot;transforms&quot;:[{&quot;role&quot;:"
        "&quot;x&quot;,&quot;name&quot;:&quot;log&quot;}]</code> "
        "in Layer fields. On one role choose identity, log, standardize, or log then "
        "standardize. Omit the field or use null to clear. Transforms run before "
        "the statistic; "
        "the layer move and panel scale remain separate.</p><ul>"
        + "".join(
            f"<li><code>{_esc(kind)}</code>: {_esc(', '.join(roles))}</li>"
            for kind, roles in COORDINATE_PIPELINE["roles"].items()
        )
        + "</ul></details>"
        + '<details data-key="layer-fields"><summary>Fields by layer type</summary>'
        + field_reference
        + "</details>"
    )
    form = _hx_form(
        "/action",
        {"type": "add_layer_json", "layer_origin": "any-layer", **panel_fields},
        body,
        "Add layer",
        draft="add any",
    )
    return f'<div class="panel"><h2>Any layer · advanced</h2>{form}</div>'


def _cluster_cut_panel(layout, panel_fields: dict[str, int]):
    controls = []
    for axis, item in layout.get("matrix_cuts", {}).items():
        name = "Row" if axis == "row" else "Column"
        hidden = {
            "type": "set_cluster_cut",
            "axis": axis,
            **panel_fields,
        }
        height = "" if item["height"] is None else item["height"]
        options = ['<option value="">No selected group</option>']
        for leaf in item["items"]:
            index = leaf["index"]
            selected = " selected" if index == item["anchor"] else ""
            options.append(
                f'<option value="{index}"{selected}>'
                f"{_esc(leaf['label'])} [{index}]</option>"
            )
        body = _field(
            f"{name} cut height",
            '<input type="number" min="0" step="any" '
            f'name="height" value="{height}" required>',
        )
        body += _field(
            f"{name} original index",
            '<select name="anchor">' + "".join(options) + "</select>",
        )
        controls.append(_hx_form("/action", hidden, body, f"Apply {name.lower()} cut"))
        partition = item["partition"]
        if partition is not None:
            selected = ", ".join(str(i) for i in partition["selected"]) or "None"
            controls.append(
                '<p class="hint" role="status">'
                f"{name} selected original indices: {selected}</p>"
            )
            controls.append(
                _hx_form(
                    "/action", {**hidden, "clear": "1"}, "", f"Clear {name.lower()} cut"
                )
            )
    if not controls:
        return ""
    return '<div class="panel"><h2>Cluster cuts</h2>' + "".join(controls) + "</div>"


@dataclass(frozen=True)
class FindingLocation:
    panel: int
    layer: int | None
    group: str | None
    legend_entry: int | None

    def __str__(self) -> str:
        parts = [f"Panel {self.panel}"]
        if self.layer is not None:
            parts.append(f"layer {self.layer}")
        if self.group is not None:
            parts.append(f"group {self.group}")
        if self.legend_entry is not None:
            parts.append(f"legend entry {self.legend_entry}")
        return " · ".join(parts)


def _layer_fields_form(
    item: dict, form: dict, active: int, panel_fields: dict[str, int]
) -> str:
    """Everyday fields of one layer; only what differs is stored."""
    body = ""
    for field in item["fields"]:
        name, kind, value = field["name"], field["kind"], field["value"]
        if kind == "check":
            body += _check(field["label"], name, value)
            continue
        if kind == "text":
            body += _line_field(field["label"], name, value)
            continue
        if kind == "column":
            control = _column_input(name, value)
        else:
            control = (
                f'<input name="{name}" list="value-formats" value="{_esc(value)}">'
            )
        body += _field(field["label"], control)
        if kind == "format":
            body += (
                '<p class="hint">.1f writes 12.3, .1f% writes 12.3%, and .1% turns '
                "0.123 into 12.3%.</p>"
            )
    if not body:
        return ""
    index = item["index"]
    return (
        f'<details data-key="layer-fields-{active}-{index}">'
        f"<summary>Quick edit layer {index}</summary>"
        + _hx_form(
            "/action",
            {"type": "update_layer", "layer_index": index, **panel_fields},
            body,
            f"Update layer {index}",
            draft=f"layer {item['identity']}",
        )
        + "</details>"
    )


def _layers_panel(
    spec: FigureSpec,
    active: int,
    panel_fields: dict[str, int],
    focus: FindingLocation | None,
    draft: LayerDraft | None,
    form: dict,
) -> str:
    layers = spec.panels[active].layers if spec.panels else []
    if not layers:
        rows = '<div class="hint">(no layers yet)</div>'
    else:
        parts = []
        for i, layer in enumerate(layers):
            if layer.type in ("text", "annotate"):
                desc = f"{_esc(layer.type)} {_esc(layer.text or '')!r}"
            else:
                desc = (
                    f"{_esc(layer.type)} x={_esc(layer.x) or '-'} "
                    f"y={_esc(layer.y) or '-'}"
                    f"{f' group={_esc(layer.group)}' if layer.group else ''}"
                )
            parts.append(
                '<div class="layer-row">'
                f"<span>{i}: <code>{desc}</code></span>"
                + _hx_form(
                    "/action",
                    {"type": "remove_layer", "layer_index": i, **panel_fields},
                    "",
                    "Remove",
                ).replace("<button", '<button class="danger"')
                + "</div>"
                + _layer_fields_form(form["layers"][i], form, active, panel_fields)
            )
            draft_text = (
                draft.fields.get("json", "")
                if draft is not None and draft.editable and draft.layer == i
                else None
            )
            replacement = (
                draft_text
                if draft_text is not None
                else json.dumps(
                    action_to_dict(ReplaceLayer(i, layer, panel=active)),
                    ensure_ascii=False,
                    indent=2,
                )
            )
            focused = focus is not None and focus.layer == i
            hint = f'<p class="hint">Preflight: {_esc(focus)}</p>' if focused else ""
            open_attr = " open" if focused or draft_text is not None else ""
            autofocus = " autofocus" if focused else ""
            parts.append(
                f'<details data-key="replace-layer-{active}-{i}"{open_attr}>'
                f"<summary>Edit panel {active}, layer {i}</summary>{hint}"
                + _hx_form(
                    "/action/raw",
                    {
                        "layer_origin": "replace-layer",
                        "origin_layer": i,
                        **panel_fields,
                    },
                    _field(
                        f"Replace layer {i} · full typed action JSON",
                        f'<textarea id="edit-layer-{active}-{i}" name="json" '
                        f'rows="8" spellcheck="false"{autofocus}>'
                        f"{_textarea_value(replacement)}</textarea>",
                    )
                    + '<div class="hint">Authoritative existing-layer replacement; '
                    "indices and order stay fixed. Regression uses one confidence "
                    "and optional bootstrap {n_boot, seed}, partial "
                    "{columns, reference, method}, sampling {train, query}, "
                    "diagnostics {kind, trend}, components {fit, scatter, "
                    "show_fit, show_scatter}. Edit these inside regression. "
                    "Line predictor/resampling/calibration/family, units, semantics "
                    "and boxen.band_components/hue_components stay independent. "
                    "Coordinate pipeline: edit the ordered transforms list or use "
                    "null to clear. "
                    "This edit changes only this cell.</div>",
                    "Replace layer",
                )
                + "</details>"
            )
        formats = "".join(
            f'<option value="{_esc(text)}">' for text in form["choices"]["formats"]
        )
        rows = "".join(parts) + f'<datalist id="value-formats">{formats}</datalist>'
    return f'<div class="panel"><h2>Current layers</h2>{rows}</div>'


def _tags_form(form: dict, generation: int) -> str:
    tags, choices = form["tags"], form["choices"]
    own = (
        f'<p class="hint">These panels have a letter of their own: {tags["own"]}. '
        "No tags removes those letters too.</p>"
        if tags["own"]
        else ""
    )
    return '<h3 class="form-title">Panel tags</h3>' + _hx_form(
        "/action",
        {"type": "set_panel_tags", "view_generation": generation},
        _field("Tag style", _choice("style", choices["tag_styles"], tags["style"]))
        + _field(
            "Tag position",
            _choice("position", choices["tag_positions"], tags["position"]),
        )
        + _check("Bold tags", "bold", tags["bold"])
        + own,
        "Apply tags",
    )


def _shared_legend_form(form: dict, generation: int) -> str:
    legend = form["shared_legend"]
    return '<h3 class="form-title" id="shared-legend">Shared legend</h3>' + _hx_form(
        "/action",
        {"type": "set_shared_legend", "view_generation": generation},
        _check("One legend for all panels", "show", legend["show"])
        + _legend_fields("Shared legend", legend, form["choices"]["shared_locations"])
        + '<p class="hint">Replaces the legends of the single panels.</p>',
        "Apply shared legend",
    )


def _figure_panel(spec: FigureSpec, form: dict, generation: int) -> str:
    body = _line_field("Suptitle", "text", spec.suptitle)
    suptitle_form = _hx_form(
        "/action",
        {"type": "set_suptitle", "view_generation": generation},
        body,
        "Set suptitle",
    )
    size_body = (
        '<div class="row"><div>'
        + _field(
            "Width (in)",
            f'<input type="number" min="0.01" step="any" name="width" '
            f'value="{spec.size[0]!r}">',
        )
        + "</div><div>"
        + _field(
            "Height (in)",
            f'<input type="number" min="0.01" step="any" name="height" '
            f'value="{spec.size[1]!r}">',
        )
        + "</div></div>"
    )
    size_form = _hx_form(
        "/action",
        {"type": "set_size", "view_generation": generation},
        size_body,
        "Set size",
    )
    policy_form = _hx_form(
        "/action",
        {"type": "set_layout_policy", "view_generation": generation},
        _field(
            "Sizing policy",
            _choice("name", form["choices"]["policies"], form["policy"]),
        )
        + '<p class="hint">Saved in the figure and used by the preview, the exports '
        "and the preflight.</p>",
        "Apply sizing",
    )
    figure_forms = _tags_form(form, generation) + _shared_legend_form(form, generation)
    shared_action = json.dumps(
        action_to_dict(SetSharedGuides(spec.shared_guides)),
        ensure_ascii=False,
        indent=2,
    )
    shared_form = (
        '<details data-key="shared-guides">'
        "<summary>Figure-wide shared semantic guides</summary>"
        '<p class="hint">One authoritative request list. Membership is the stored '
        "SemanticSpec.scale_id, across every compatible member "
        "and empty facet template. "
        'Use guides: [{"scale_id": "your-scope"}]; null clears all requests. '
        "Each strict request also accepts location (outside right/top/bottom), title, "
        "frame and a finite [x,y] figure-fraction bbox_to_anchor. Dataset labels and "
        "unrelated scales remain panel-owned.</p>"
        + _hx_form(
            "/action/raw",
            {"view_generation": generation},
            _field(
                "SetSharedGuides · populated authoritative action",
                '<textarea name="json" rows="9" spellcheck="false">'
                + _esc(shared_action)
                + "</textarea>",
            ),
            "Set shared guides",
        )
        + "</details>"
    )
    template_form = ""
    if spec.facet_template is not None:
        template_action = json.dumps(
            action_to_dict(SetFacetTemplate(spec.facet_template.template)),
            ensure_ascii=False,
            indent=2,
        )
        template_form = (
            '<details data-key="live-facet-template">'
            "<summary>Whole live facet template</summary>"
            '<p class="hint">Saved panels are authoritative local views. This explicit '
            "whole-template action replaces every frozen cell and supersedes local "
            "overrides, preserving selectors, N13 IDs/placements "
            "and shared-guide membership. "
            "SetData and reopening never apply it automatically. Omitted same-channel "
            "orders retain reservations; reset_orders recaptures them. "
            "Edit the layers' transforms here to update all fixed cells.</p>"
            + _hx_form(
                "/action/raw",
                {"view_generation": generation},
                _field(
                    "SetFacetTemplate · populated authoritative action",
                    '<textarea name="json" rows="14" spellcheck="false">'
                    + _esc(template_action)
                    + "</textarea>",
                ),
                "Replace whole facet template",
            )
            + "</details>"
        )
    return (
        f'<div class="panel"><h2>Figure</h2>{suptitle_form}{size_form}'
        f"{policy_form}{figure_forms}"
        f"{shared_form}{template_form}</div>"
    )


def _labels_panel(
    spec: FigureSpec,
    active: int,
    panel_fields: dict[str, int],
    focus: FindingLocation | None,
) -> str:
    if not spec.panels:
        return ""
    panel = spec.panels[active]
    forms = []
    for key, label, value in (
        ("title", "Panel title", panel.title),
        ("x", "X-axis label", panel.x.label),
        ("y", "Y-axis label", panel.y.label),
    ):
        fields = {"type": "set_title", **panel_fields}
        if key != "title":
            fields.update(type="set_axis_label", axis=key)
        target = f'id="edit-title-{active}"' if key == "title" else ""
        if key == "title" and focus is not None and focus.layer is None:
            target += " autofocus"
        body = _line_field(label, "text", value, target)
        if key == "title":
            body += _reference_fields_prefilled(panel)
        forms.append(_hx_form("/action", fields, body, "Apply"))
    return (
        '<div class="panel"><h2>Titles &amp; axes</h2>'
        f'<p class="hint">Editing panel {active + 1}. Empty text clears a label. '
        "Shift+Enter starts a new line.</p>" + "".join(forms) + "</div>"
    )


def _axis_controls_panel(
    spec: FigureSpec, active: int, panel_fields: dict[str, int], dates: dict
) -> str:
    if not spec.panels:
        return ""
    panel = spec.panels[active]

    def limits_inputs(name, axis) -> str:
        date = dates.get(name)
        if date is None:
            kind, hint = 'type="number" step="any"', ""
            limits = axis.limits or ("", "")
        else:
            kind, limits = 'placeholder="2024-01-31"', date["limits"]
            hint = (
                f'<p class="hint">Dates in {_esc(date["zone"])}, such as 2024-01-31 or '
                "2024-01-31T09:30.</p>"
            )
        controls = ""
        for label, key, value in zip(
            ("Lower limit", "Upper limit"), ("lo", "hi"), limits, strict=True
        ):
            control = f'<input {kind} name="{key}" value="{_esc(value)}">'
            controls += f"<div>{_field(label, control)}</div>"
        return f'<div class="row">{controls}</div>{hint}'

    forms = []
    axes = [("x", panel.x), ("y", panel.y)]
    if panel.y2 is not None:
        axes.append(("y2", panel.y2))
    if panel.z is not None:
        axes.append(("z", panel.z))
    for name, axis in axes:
        forms.append(f'<div class="field-label">{name.upper()} axis</div>')
        if name in ("y2", "z"):
            forms.append(
                _hx_form(
                    "/action",
                    {"type": "set_axis_label", "axis": name, **panel_fields},
                    _line_field("Label", "text", axis.label),
                    "Apply label",
                )
            )
        forms.append(
            _hx_form(
                "/action",
                {"type": "set_scale", "axis": name, **panel_fields},
                _field(
                    "Scale",
                    _select(
                        "scale",
                        ("linear", "log", "symlog", "asinh", "logit")
                        if panel.projection == "2d" and name != "z"
                        else ("linear", "log"),
                        axis.scale,
                    ),
                ),
                "Apply scale",
            )
        )
        forms.append(
            _hx_form(
                "/action",
                {"type": "set_limits", "axis": name, **panel_fields},
                limits_inputs(name, axis),
                "Apply limits",
            )
        )

    if panel.projection == "2d":
        if panel.y2 is None:
            forms.append(
                _hx_form(
                    "/action",
                    {"type": "set_secondary_axis", **panel_fields},
                    "",
                    "Enable secondary axis",
                )
            )
        else:
            forms.append(
                _hx_form(
                    "/action",
                    {"type": "clear_secondary_axis", **panel_fields},
                    "",
                    "Remove secondary axis",
                )
            )
    if panel.projection == "3d" and panel.z is None:
        forms.append(
            _hx_form(
                "/action", {"type": "set_z_axis", **panel_fields}, "", "Set up z axis"
            )
        )

    return (
        '<div class="panel"><h2>Axis scales &amp; limits</h2>'
        '<p class="hint">Leave both limits blank for automatic limits.</p>'
        + "".join(forms)
        + "</div>"
    )


def _reference_fields_prefilled(panel) -> str:
    return _field(
        "Citation key (optional)",
        f'<input name="citation" value="{_esc(panel.title_citation or "")}">',
    ) + _field(
        "Link (optional)",
        f'<input name="href" value="{_esc(panel.title_href or "")}">',
    )


def _legend_fields(name: str, legend: dict, locations) -> str:
    moved = (
        '<p class="hint">The legend was dragged or placed by hand. Choosing another '
        "location ends that.</p>"
        if legend["moved"]
        else ""
    )
    return (
        _field(f"{name} location", _choice("location", locations, legend["location"]))
        + _line_field(f"{name} title", "title", legend["title"])
        + _field(
            f"{name} columns",
            f'<input type="number" name="ncols" min="1" max="8" step="1" '
            f'placeholder="automatic" value="{legend["ncols"]}">',
        )
        + _check(f"{name} frame", "frame", legend["frame"])
        + moved
    )


def _legend_panel(form: dict, panel_fields: dict[str, int]) -> str:
    legend = form["legend"]
    hints = ""
    if form["shared_legend"]["show"]:
        hints += (
            '<p class="hint">This figure draws one shared legend, so the legend of '
            'a single panel is not shown. Change it under <a href="#shared-legend">'
            "Shared legend</a>.</p>"
        )
    body = (
        _check("Show legend", "show", legend["show"])
        + _legend_fields("Legend", legend, form["choices"]["legend_locations"])
        + hints
    )
    applied = _hx_form(
        "/action", {"type": "update_legend", **panel_fields}, body, "Apply legend"
    )
    if legend["moved"]:
        applied += _hx_form(
            "/action",
            {"type": "reset_legend_position", **panel_fields},
            "",
            "Reset position",
        ).replace("<button", '<button class="secondary"')
    return f'<div class="panel"><h2>Legend</h2>{applied}</div>'


def _series_panel(form: dict, generation: int) -> str:
    """Colour and marker by series name, the same in every panel."""
    if not form["series"]:
        return (
            '<div class="panel"><h2>Series colours</h2><p class="hint">No named series '
            "yet. Give a layer a group column or a legend label.</p></div>"
        )
    rows = ""
    for i, item in enumerate(form["series"]):
        name = _esc(item["name"])
        color = (
            '<span class="swatches"><input type="color" value="#808080" '
            f'aria-label="Pick the colour of {name}"><input class="color-text" '
            f'name="color_{i}" value="{_esc(item["color"])}" placeholder="automatic" '
            f'data-draft="color {name}" aria-label="Colour of {name}"></span>'
            if item["has_color"]
            else '<span class="hint">Coloured by its data.</span>'
        )
        marker = (
            "<div>"
            + _choice(
                f"marker_{i}",
                form["choices"]["markers"],
                item["marker"],
                f'data-draft="marker {name}" aria-label="Marker of {name}"',
            )
            + "</div>"
            if item["has_marker"]
            else ""
        )
        rows += (
            f'<div class="series-row"><input type="hidden" name="name_{i}" '
            f'value="{name}"><strong>{name}</strong>'
            f'<div class="row"><div>{color}</div>{marker}</div></div>'
        )
    body = rows + (
        '<p class="hint">Applies to every panel. Use a name such as teal or a code '
        "such as #1975FB; empty means the palette decides.</p>"
    )
    styled = _hx_form(
        "/action",
        {"type": "set_series_styles", "view_generation": generation},
        body,
        "Apply series looks",
        draft="series",
    )
    return f'<div class="panel"><h2>Series colours</h2>{styled}</div>'


def _position_panel(spec: FigureSpec, active: int, panel_fields: dict[str, int]) -> str:
    """Drag-to-position toggles for the legend and the panel title."""
    panel = spec.panels[active] if spec.panels else None
    leg_active = panel is not None and panel.legend.bbox_to_anchor is not None
    title_active = panel is not None and panel.title_position is not None

    def row(label: str, kind: str, is_set: bool, default_xy=(0.8, 0.5)) -> str:
        enable = _hx_form(
            "/action",
            {
                "type": f"set_{kind}_position",
                "x": f"{default_xy[0]:g}",
                "y": f"{default_xy[1]:g}",
                **panel_fields,
            },
            "",
            "Enable" if not is_set else "Re-centre",
        ).replace("<button", '<button class="secondary"')
        reset = (
            _hx_form(
                "/action",
                {"type": f"reset_{kind}_position", **panel_fields},
                "",
                "Reset",
            )
            if is_set
            else ""
        )
        # a group of buttons, not one control: labelled as a group rather
        # than with a <label>, which must point at a single form element
        return (
            f'<div role="group" aria-label="{_esc(label)} position">'
            f'<span class="field-label">{label}</span>'
            f'<div class="btn-row">{enable}{reset}</div></div>'
        )

    body = row("Legend", "legend", leg_active)
    if panel is None or panel.projection != "3d":
        body += row("Title", "title", title_active, default_xy=(0.5, 0.9))
    body += (
        '<div class="hint">Once enabled, drag the coloured handle on the '
        "preview, or click it and use the arrow keys (Shift = bigger step). "
        "Titles support Cartesian/polar axes fractions; text/annotation data "
        "dragging supports Cartesian 2-D panels. 3-D title/data dragging is "
        "unavailable.</div>"
    )
    return f'<div class="panel"><h2>Position (drag on preview)</h2>{body}</div>'


def _history_panel() -> str:
    def btn(action: str, label: str) -> str:
        return _hx_form(action, {}, "", label).replace(
            "<button ", '<button class="secondary" ', 1
        )

    buttons = btn("/undo", "Undo") + btn("/redo", "Redo") + btn("/reset", "Reset")
    return (
        f'<div class="panel"><h2>History</h2><div class="btn-row">{buttons}</div>'
        '<p class="hint">Reset starts an empty figure. Undo brings the last one '
        "back.</p></div>"
    )


def _advanced_panel(draft: str | None, generation: int) -> str:
    example = (
        "{&quot;type&quot;: &quot;SetTitle&quot;, &quot;text&quot;: &quot;t&quot;}"
    )
    body = _field(
        f"Raw JSON action (agent-facing) &mdash; e.g. <code>{example}</code>",
        f'<textarea name="json">\n{_esc(draft or "")}</textarea>',
    )
    form = _hx_form(
        "/action/raw",
        {"advanced": "1", "view_generation": generation},
        body,
        "Dispatch JSON action",
    )
    return f'<div class="panel"><h2>Advanced</h2>{form}</div>'


def _open_panel(draft_json: str | None) -> str:
    """Open a saved .mplot.json (the same file the Export card writes)."""
    body = _field(
        "Spec file",
        '<input type="file" accept=".json,.mplot.json,application/json" '
        'id="spec-file">',
    ) + _field(
        "Spec JSON",
        '<textarea name="json" id="spec-json" placeholder="...or paste the '
        f'spec JSON here">\n{_esc(draft_json or "")}</textarea>',
    )
    form = _hx_form("/open", {}, body, "Open figure").replace(
        "<form ", '<form hx-replace-url="/" ', 1
    )
    return (
        '<div class="panel"><h2>Open</h2>'
        + form
        + (
            '<p class="hint" role="status">Draft not applied yet.</p>'
            if draft_json is not None
            else ""
        )
        + '<div class="hint">Unknown model fields are rejected. '
        "Replaces the current figure. Undo history starts "
        "fresh, so export first if the current one matters.</div></div>"
    )


def _preflight_panel(generation: int) -> str:
    return (
        '<details class="panel" data-key="preflight"><summary>Publication preflight'
        '</summary><form method="post" action="/preflight" data-draft="preflight">'
        f'<input type="hidden" name="view_generation" value="{generation}">'
        + _field(
            "BibTeX source (optional)",
            '<textarea name="bib" rows="3" spellcheck="false" '
            'placeholder="Paste .bib contents, not a file path"></textarea>',
        )
        + '<p class="hint">Check the figure at export size. Bibliography text '
        'is used for this check only.</p><button type="submit">Run preflight'
        "</button></form></details>"
    )


def render_preflight_page(report: LintReport, generation: int, has_bib: bool) -> str:
    rows = []
    order = {"error": 0, "warning": 1, "ok": 2}
    for issue in sorted(report, key=lambda item: order[item.level]):
        status = "Not measured" if issue.measured is False else issue.level.capitalize()
        locate = ""
        if issue.panel is not None:
            target = FindingLocation(
                issue.panel, issue.layer, issue.group, issue.legend_entry
            )
            hidden = "".join(
                f'<input type="hidden" name="{key}" value="{_esc(value)}">'
                for key, value in (
                    ("panel", issue.panel),
                    ("layer", issue.layer),
                    ("group", issue.group),
                    ("legend_entry", issue.legend_entry),
                )
                if value is not None
            )
            locate = (
                '<form method="post" action="/preflight/locate">'
                f'<input type="hidden" name="view_generation" value="{generation}">'
                f'{hidden}<button class="secondary" type="submit">Find in editor: '
                f"{_esc(target)}</button></form>"
            )
        suggestion = f"<p>{_esc(issue.suggestion)}</p>" if issue.suggestion else ""
        rows.append(
            f'<li data-code="{_esc(issue.code)}"><strong>{_esc(status)}</strong> '
            f"<code>{_esc(issue.code)}</code><p>{_esc(issue.message)}</p>"
            f"{suggestion}{locate}</li>"
        )
    bib_note = "BibTeX keys checked." if has_bib else "No bibliography supplied."
    verdict = "No error-level findings." if report.ok else "Errors found."
    measurements = _esc(json.dumps(report.measurements, ensure_ascii=False, indent=2))
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>Publication preflight · mudplot</title><style>{_STYLE}</style>"
        '</head><body><main class="docs"><a href="/">Back to editor</a>'
        f"<h1>Publication preflight</h1><p><strong>{verdict}</strong> Review "
        "warnings and unmeasured checks separately.</p>"
        f"<p>{bib_note} Locations use zero-based indices. Checking does not change "
        'the figure.</p><ol class="findings">'
        + "".join(rows)
        + "</ol><details><summary>Measurements (JSON)</summary>"
        f"<pre>{measurements}</pre></details></main></body></html>"
    )


def _export_panel() -> str:
    links = "".join(
        f'<a class="button-link secondary" href="{href}" download="{name}">{label}</a>'
        for href, name, label in (
            ("/fig.pdf", "figure.pdf", "PDF (vector)"),
            ("/fig.svg", "figure.svg", "SVG (vector)"),
            ("/fig.png", "figure.png", "PNG"),
            ("/spec.json", "figure.mplot.json", "Spec (.json)"),
        )
    )
    return (
        '<div class="panel"><h2>Export</h2>'
        f'<div class="btn-row">{links}</div>'
        '<div class="hint">PDF/SVG are rendered at the exact configured '
        "figure size for TeX placement; the PNG is the preview raster.</div>"
        "</div>"
    )


def _action_log_html(action_log: list[dict]) -> str:
    if not action_log:
        return '<div class="log">(no actions yet)</div>'
    rows = "".join(f"<div>{_esc(json.dumps(a))}</div>" for a in reversed(action_log))
    return f'<div class="log">{rows}</div>'


def _drag_handle_html(
    *,
    kind: str,
    label: str,
    symbol: str,
    img_x: float,
    img_y: float,
    extra_data: dict,
    fields: dict,
) -> str:
    data_attrs = " ".join(f'data-{k}="{_esc(v)}"' for k, v in extra_data.items())
    field_attrs = " ".join(
        f'data-field{i}="{_esc(k)}={_esc(v)}"'
        for i, (k, v) in enumerate(fields.items())
    )
    # Stable across swaps, so keyboard focus can be restored onto the same
    # handle after the edit it just dispatched replaced the whole overlay.
    identity = extra_data.get("panel-id", fields.get("panel", 0))
    handle_id = f"{kind}:{fields.get('layer_index', '')}:{identity}"
    instruction = f"Move {label}; drag or use arrow keys"
    return (
        f'<button type="button" class="drag-handle {kind}" '
        f'aria-label="{_esc(instruction)}" data-handle-id="{_esc(handle_id)}" '
        f'data-imgx="{img_x:.17g}" data-imgy="{img_y:.17g}" '
        f'style="left:{img_x * 100:g}%; top:{(1 - img_y) * 100:g}%" '
        f"{data_attrs} {field_attrs} "
        f'title="{_esc(instruction)}">{symbol}</button>'
    )


def _preview_handles_html(
    spec: FigureSpec, layout: dict, active: int, view_generation: int = 0
) -> str:
    """Overlay the exact native artist anchors extracted with the saved PNG."""
    handles = []
    for entry in layout.get("handles", []):
        kind = entry["kind"]
        panel = spec.panels[active]
        if kind == "legend" and panel.legend.bbox_to_anchor is None:
            continue
        if kind == "title" and panel.title_position is None:
            continue
        fields = {
            "type": "set_layer_at" if kind == "layer-at" else f"set_{kind}_position",
            "panel": active,
        }
        extra = {
            "space": "figure" if kind == "legend" else "axes",
            "post-url": "/action",
        }
        if panel.panel_id is not None:
            extra["panel-id"] = panel.panel_id
        extra["bbox"] = json.dumps(
            layout["figure_bbox"] if kind == "legend" else layout["panel_bbox"]
        )
        if kind == "layer-at":
            fields["layer_index"] = entry["layer_index"]
            extra.update(
                {
                    "data": "1",
                    "xlim": json.dumps(entry["xlim"]),
                    "ylim": json.dumps(entry["ylim"]),
                    "xscale": entry["xscale"],
                    "yscale": entry["yscale"],
                }
            )
            extra["bbox"] = json.dumps(entry["bbox"])
        fields["view_generation"] = view_generation
        handles.append(
            _drag_handle_html(
                kind=kind,
                label=entry.get("label", "panel title" if kind == "title" else kind),
                symbol="T" if kind == "title" else "✥" if kind == "legend" else "•",
                img_x=entry["imgx"],
                img_y=entry["imgy"],
                extra_data=extra,
                fields=fields,
            )
        )
    return "".join(handles)


def render_app_body(
    spec: FigureSpec,
    action_log: list[dict],
    layout: dict | None = None,
    *,
    error: str | None = None,
    active_panel: int = 0,
    draft_json: str | None = None,
    action_draft: str | None = None,
    layer_draft: LayerDraft | None = None,
    view_generation: int = 0,
    focus: FindingLocation | None = None,
) -> str:
    """The inner ``#app-body`` content: everything htmx swaps after an
    action, and what ``render_page`` embeds for the first load.

    ``active_panel`` is which panel the side controls edit; it is editor
    state, not figure state, so it is passed in rather than read off the
    spec.
    """
    layout = layout or {}
    active = min(active_panel, max(len(spec.panels) - 1, 0))
    panel_fields = {"panel": active, "view_generation": view_generation}
    form = layout.get("form") or form_data(spec, active)
    open_attr = " open" if draft_json is not None else ""
    advanced_attr = " open" if action_draft is not None else ""
    series = layer_draft.for_form("series") if layer_draft is not None else {}
    annotation = layer_draft.for_form("annotation") if layer_draft is not None else {}
    any_layer = layer_draft.for_form("any-layer") if layer_draft is not None else {}
    any_layer_attr = " open" if any_layer else ""
    rejected_html = (
        _rejected_layer_draft(layer_draft)
        if layer_draft is not None and not layer_draft.editable
        else ""
    )
    left = (
        '<details data-key="samples"><summary>Start from a sample</summary>'
        + _samples_panel()
        + "</details>"
        + _figure_panel(spec, form, view_generation)
        + _panels_panel(spec, active, panel_fields, form["panels"])
        + _layout_panel(spec, active, view_generation)
        + _labels_panel(spec, active, panel_fields, focus)
        + _axis_controls_panel(spec, active, panel_fields, form["dates"])
        + _legend_panel(form, panel_fields)
        + _theme_panel(spec, view_generation)
        + _palette_panel(spec, view_generation)
        + _series_panel(form, view_generation)
        + _layer_panel(spec, panel_fields, series)
        + _annotation_panel(panel_fields, annotation, form)
        + f'<details data-key="all-layers"{any_layer_attr}>'
        "<summary>Add any layer</summary>"
        + _all_layers_panel(panel_fields, any_layer)
        + "</details>"
        + _layers_panel(spec, active, panel_fields, focus, layer_draft, form)
        + _cluster_cut_panel(layout, panel_fields)
        + _position_panel(spec, active, panel_fields)
        + _history_panel()
        + f'<details data-key="advanced"{advanced_attr}>'
        "<summary>Advanced · JSON actions</summary>"
        + _advanced_panel(action_draft, view_generation)
        + "</details>"
        + _export_panel()
        + f'<details id="open-figure" data-key="open"{open_attr}>'
        "<summary>Open a saved figure</summary>"
        + _open_panel(draft_json)
        + "</details>"
    )
    handles_html = _preview_handles_html(spec, layout, active, view_generation)
    drag_status = (
        f'<p class="hint" role="status">{_esc(layout["data_drag_reason"])}</p>'
        if layout.get("data_drag_reason")
        else ""
    )
    right = (
        '<div class="panel"><h2>Preview</h2><figure><div class="preview-wrap">'
        f'<img src="/fig.png?view_generation={view_generation}" alt="figure preview">'
        f"{handles_html}</div></figure>"
        f"{drag_status}"
        '<p class="hint">Preview fits this workspace. Check exported dimensions '
        "and the actual-size reading examples separately.</p></div>"
        + _preflight_panel(view_generation)
        + '<details class="panel" data-key="history"><summary>Action history · '
        f"{len(action_log)} actions</summary>"
        f"{_action_log_html(action_log)}</details>"
    )
    # editor.js keeps typed text with its panel by these names, which outlive
    # a change of the order.
    names = allocated_ids(spec)
    panels = f'data-panels="{_esc(json.dumps(names))}"'
    if names:
        panels += f' data-panel="{_esc(names[active])}"'
    return (
        f"{_error_banner(error)}"
        f'<aside class="inspector" aria-label="Figure properties" {panels}>'
        f"{rejected_html}{left}</aside>"
        f'<section class="workspace" aria-label="Figure canvas">{right}</section>'
    )


def render_page(
    spec: FigureSpec,
    action_log: list[dict],
    layout: dict | None = None,
    *,
    error: str | None = None,
    active_panel: int = 0,
    draft_json: str | None = None,
    action_draft: str | None = None,
    layer_draft: LayerDraft | None = None,
    view_generation: int = 0,
    focus: FindingLocation | None = None,
) -> str:
    """Render the full editor page (used for the initial ``GET /`` only)."""
    body = render_app_body(
        spec,
        action_log,
        layout,
        error=error,
        active_panel=active_panel,
        draft_json=draft_json,
        action_draft=action_draft,
        layer_draft=layer_draft,
        view_generation=view_generation,
        focus=focus,
    )
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="htmx-config"
      content='{{"selfRequestsOnly":true,"allowScriptTags":false,"allowEval":false}}'>
<title>mudplot editor</title>
<script src="/static/htmx.min.js"></script>
<style>{_STYLE}</style>
</head>
<body hx-history="false">
<header>
  <h1>mudplot editor</h1>
  <div class="sub">Figure studio · Edit, refine, export</div>
  {_nav_html("editor")}
</header>
<main><div id="app-body">{body}</div></main>
<script src="/static/editor.js"></script>
</body>
</html>"""


def render_docs_page(body_html: str) -> str:
    """Wrap the engine reference (already-rendered HTML body) in the same
    page shell/nav as the editor, as a separate tab rather than a separate
    process/command.
    """
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>mudplot docs</title>
<style>{_STYLE}</style>
</head>
<body>
<header>
  <h1>mudplot editor</h1>
  <div class="sub">Engine reference, generated live from
  <code>mudplot.reference_markdown()</code> — never hand-written, never stale.</div>
  {_nav_html("docs")}
</header>
<main style="display:block">
  <div class="docs">{body_html}</div>
</main>
</body>
</html>"""
