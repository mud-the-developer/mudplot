"""Theme presets and translation from ThemeSpec -> matplotlib rcParams.

The intuitive, grouped ``ThemeSpec`` (see ``mudplot.spec``) is the user-facing
model. This module owns the *only* place where those human-named options are
turned into matplotlib's flat ``rcParams`` dotted keys, keeping that
non-intuitive layer contained.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .spec import (
    CONTRAST_6,
    EQUAL_BLUE_6,
    EQUAL_LIGHTNESS_6,
    LIGHTSTEP_6,
    LIGHTSTEP_GRAY_6,
    AxesSpec,
    FontSpec,
    GridSpec,
    LayerSpec,
    PaletteSpec,
    PanelSpec,
    ThemeSpec,
    TicksSpec,
    _new_figure_theme,
)

__all__ = [
    "AVAILABLE_JOURNALS",
    "AVAILABLE_STROKES",
    "AVAILABLE_STYLES",
    "AVAILABLE_THEMES",
    "JOURNAL_PROFILES",
    "JOURNAL_SIZES",
    "JournalProfile",
    "get_journal_profile",
    "journal_overrides",
    "spec_to_rcparams",
    "theme_preset",
]


@dataclass(frozen=True, slots=True)
class CategoricalProfile:
    label: str
    colors: tuple[str, ...] | None
    redundant: bool = True


# These are authoring choices, not new values in FigureSpec.palette.preset.
# A 0.1 reader sees only literal colours and the normal encoding fields.
CATEGORICAL_PROFILES = {
    "contrast": CategoricalProfile("Colour: Contrast 6", CONTRAST_6),
    "equal-lightness-blue": CategoricalProfile(
        "Colour: equal lightness (blue first)", EQUAL_BLUE_6
    ),
    "equal-lightness": CategoricalProfile("Colour: equal lightness", EQUAL_LIGHTNESS_6),
    "mono-pattern": CategoricalProfile("B&W: one grey with patterns", ("#848484",)),
    "mono-lightstep": CategoricalProfile(
        "B&W: Lightstep 6 greys with patterns", LIGHTSTEP_GRAY_6
    ),
    "mono-tones": CategoricalProfile(
        "B&W: Lightstep 6 tones only", LIGHTSTEP_GRAY_6, False
    ),
    "lightstep": CategoricalProfile("Colour: Lightstep 6 with patterns", LIGHTSTEP_6),
    "legacy": CategoricalProfile("Colour: original generator", None),
}


@dataclass(frozen=True, slots=True)
class _PaperStyle:
    label: str
    description: str
    family: str
    axes: AxesSpec
    ticks: TicksSpec
    grid: GridSpec = field(default_factory=GridSpec)


# These are recipes, not new theme names. Save resolved fields so an older
# reader needs neither the catalogue nor a matching set of style defaults.
PAPER_STYLES = {
    "classic": _PaperStyle(
        "Classic",
        "Serif, fine left and bottom axes",
        "STIXGeneral",
        AxesSpec(line_width=0.65),
        TicksSpec(major_size=2.4, width=0.65),
    ),
    "technical": _PaperStyle(
        "Technical",
        "Serif, boxed axes with inward ticks on all sides",
        "STIXGeneral",
        AxesSpec(line_width=0.65, spines="LRTB"),
        TicksSpec(direction="in", major_size=3.3, width=0.65, top=True, right=True),
    ),
    "modern": _PaperStyle(
        "Modern",
        "Sans serif, baseline and light horizontal guides",
        "sans-serif",
        AxesSpec(line_width=0.55, spines="B"),
        TicksSpec(major_size=2.2, width=0.55),
        GridSpec(show=True, axis="y", alpha=0.22),
    ),
    "minimal": _PaperStyle(
        "Minimal",
        "Sans serif, baseline and labels without tick strokes",
        "sans-serif",
        AxesSpec(line_width=0.6, spines="B"),
        TicksSpec(major_size=0.0, minor_size=0.0, width=0.6),
    ),
    "editorial": _PaperStyle(
        "Editorial",
        "Serif, top and bottom rules with horizontal guides",
        "STIXGeneral",
        AxesSpec(line_width=0.75, spines="TB"),
        TicksSpec(major_size=0.0, minor_size=0.0, width=0.75),
        GridSpec(show=True, axis="y", alpha=0.30),
    ),
}
AVAILABLE_STYLES = tuple(PAPER_STYLES)


@dataclass(frozen=True, slots=True)
class _StrokeProfile:
    """Line weights in graphics points, independent of frame and typeface."""

    line: float
    error: float
    bar: float
    axes: float
    ticks: float
    hatch: float
    grid: float


STROKE_PROFILES = {
    "fine": _StrokeProfile(0.9, 0.7, 0.55, 0.5, 0.4, 0.35, 0.25),
    "regular": _StrokeProfile(1.2, 0.9, 0.8, 0.65, 0.55, 0.45, 0.35),
    "bold": _StrokeProfile(1.6, 1.2, 1.1, 0.9, 0.8, 0.65, 0.45),
}
AVAILABLE_STROKES = tuple(STROKE_PROFILES)

_BAR_EDGE = "#000000"


def _curve_width(layer: LayerSpec, theme: ThemeSpec, default: float = 1.25) -> float:
    if layer.line_width is not None:
        return layer.line_width
    return STROKE_PROFILES[theme.stroke].line if theme.stroke else default


def _error_strokes(layer: LayerSpec, theme: ThemeSpec, default: float | None = None):
    width = STROKE_PROFILES[theme.stroke].error if theme.stroke else default
    return (
        width if layer.error_line_width is None else layer.error_line_width,
        width if layer.capthick is None else layer.capthick,
    )


def _error_points(marker: str | None, line_style: str | None) -> dict:
    """How ``errorbar`` draws its points; ``fmt`` cannot hold a name like ``$M$``."""
    if line_style is None and not (marker or "").startswith("$"):
        return {"fmt": marker}
    return {"fmt": "", "marker": marker, "linestyle": line_style or "none"}


def _bar_line_width(theme: ThemeSpec) -> float:
    return STROKE_PROFILES[theme.stroke].bar if theme.stroke else 0.8


def _histogram_width(layer: LayerSpec, theme: ThemeSpec, default: float | None = None):
    if layer.line_width is not None:
        return layer.line_width
    if theme.stroke is None:
        return default
    weights = STROKE_PROFILES[theme.stroke]
    if layer.histogram is None or layer.histogram.element == "bars":
        return weights.bar
    return weights.line


def _bar_outline(layer: LayerSpec, fill, theme: ThemeSpec):
    edge = layer.edge_color
    if edge is None:
        edge = "none" if isinstance(fill, str) and fill.lower() == "none" else _BAR_EDGE
    width = _bar_line_width(theme) if layer.line_width is None else layer.line_width
    return edge, width


def _bar_width(pitch: float, dodged: bool, gap: float | None = None) -> float:
    """Reserve a fraction of each slot before drawing the centred outlines."""
    if gap is None:
        if not dodged:
            return pitch
        gap = 0.12
    return pitch * (1 - gap)


def _lightstep_cues(theme: ThemeSpec) -> bool:
    """Lightstep profiles persist as an exact 0.1 ink cycle and encoding flag."""
    inks = theme.palette.colors
    return (
        theme.redundant_encoding
        and inks is not None
        and len(inks) == len(LIGHTSTEP_6)
        and tuple(inks) in (LIGHTSTEP_6, LIGHTSTEP_GRAY_6)
    )


def _raw_legend_source(layer: LayerSpec) -> tuple | None:
    """The same raw series can be drawn once as a line and again as points."""
    if (
        layer.type in {"line", "scatter", "line3d", "scatter3d"}
        and layer.label
        and layer.group is None
        and layer.semantics is None
    ):
        return (
            layer.axis,
            layer.x,
            layer.y,
            layer.z,
            layer.label,
            layer.citation,
            layer.href,
        )
    return None


def _layer_cue_slots(theme: ThemeSpec, panel: PanelSpec) -> dict[int, int]:
    """Separately labelled 2-D series share a cue cycle; a lone series stays plain."""
    if not _lightstep_cues(theme):
        return {}
    indices = (
        i
        for i, layer in enumerate(panel.layers)
        if layer.label
        and layer.group is None
        and layer.semantics is None
        and layer.c is None
        and layer.type
        in {
            "line",
            "scatter",
            "lineplot",
            "pointplot",
            "bar",
            "barh",
            "barplot",
            "countplot",
        }
    )
    sources = {}
    slots = {}
    for i in indices:
        source = _raw_legend_source(panel.layers[i])
        slots[i] = sources.setdefault(i if source is None else source, len(sources))
    return slots if len(sources) > 1 else {}


# --------------------------------------------------------------------------
# Named presets  -> ThemeSpec
# --------------------------------------------------------------------------
def theme_preset(name: str) -> ThemeSpec:
    """Return a ThemeSpec for a named preset."""
    if name == "paper":
        return _new_figure_theme()
    if name == "paper-grid":
        t = _new_figure_theme("paper-grid")
        t.grid.show = True
        return t
    if name == "minimal":
        t = _new_figure_theme("minimal")
        t.axes.spines = "LB"
        t.ticks.direction = "out"
        return t
    if name == "publication":
        t = ThemeSpec(name="publication", palette=PaletteSpec(preset="soft"))
        t.font = FontSpec(size=9.5, title_size=10.5, label_size=9.5, tick_size=8.0)
        t.axes = AxesSpec(line_width=0.65, spines="LB", spine_offset=3.0)
        t.grid = GridSpec(show=True, axis="y", line_width=0.5, alpha=0.22)
        t.ticks = TicksSpec(major_size=2.5, width=0.65)
        # Retain redundant encoding, but use less dense fill patterns.
        t.hatches = ["", "/", "\\", ".", "o", "-"]
        return t
    if name == "boxed":
        t = _new_figure_theme("boxed")
        t.axes.spines = "LRTB"
        t.ticks.direction = "in"
        t.ticks.top = True
        t.ticks.right = True
        return t
    raise ValueError(f"unknown theme preset: {name!r}")


AVAILABLE_THEMES = ("paper", "paper-grid", "minimal", "boxed", "publication")
CONTEXT_SCALES = {"paper": 1.0, "notebook": 1.15, "talk": 1.40, "poster": 1.75}


# --------------------------------------------------------------------------
# Publication constraint profiles (P2-3)
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class JournalProfile:
    """Publication-constraint and style profile for a journal.

    Pairs a style (fonts, linewidths, default figure size) with target TeX
    geometry (column/text widths) and publication preflight rules (minimum
    font size, recommended raster DPI, grayscale policy) into one coherent
    profile.
    """

    name: str
    columnwidth_pt: float
    textwidth_pt: float
    columns: int = 2
    font_family: str = "serif"  # matplotlib "font.family" value
    # Fallback names for that family (matplotlib "font.serif"/"font.sans-serif")
    font_names: tuple[str, ...] = ("Times New Roman", "Times", "DejaVu Serif")
    base_font_pt: float = 8.0
    tick_font_pt: float = 7.0
    min_font_pt: float = 6.0
    line_width_pt: float = 0.5
    figure_size_in: list[float] = field(default_factory=lambda: [3.3, 2.5])
    recommended_dpi: int = 300
    max_legend_entries: int = 8
    grayscale_policy: str = "redundant"

    def to_dict(self) -> dict:
        return {
            "figure_size_in": list(self.figure_size_in),
            "base_font_pt": self.base_font_pt,
            "tick_font_pt": self.tick_font_pt,
            "min_font_pt": self.min_font_pt,
            "line_width_pt": self.line_width_pt,
            "columnwidth_pt": self.columnwidth_pt,
            "textwidth_pt": self.textwidth_pt,
            "columns": self.columns,
            "font_family": self.font_family,
            "recommended_dpi": self.recommended_dpi,
            "max_legend_entries": self.max_legend_entries,
            "grayscale_policy": self.grayscale_policy,
        }


JOURNAL_PROFILES: dict[str, JournalProfile] = {
    "nature": JournalProfile(
        name="nature",
        columnwidth_pt=250.38425196850392,  # 88 mm
        textwidth_pt=512.1496062992127,  # 180 mm
        font_family="sans-serif",
        font_names=("Arial", "Helvetica", "DejaVu Sans"),
        base_font_pt=7.0,
        tick_font_pt=6.0,
        min_font_pt=5.0,
        figure_size_in=[3.5, 2.625],
    ),
    "ieee": JournalProfile(
        name="ieee",
        columnwidth_pt=252.0,
        textwidth_pt=516.0,
        base_font_pt=8.0,
        tick_font_pt=7.0,
        min_font_pt=6.0,
        figure_size_in=[3.3, 2.5],
    ),
    "acm": JournalProfile(
        name="acm",
        columnwidth_pt=241.0,
        textwidth_pt=506.0,
        font_names=("Linux Libertine", "Times New Roman", "DejaVu Serif"),
        base_font_pt=9.0,
        tick_font_pt=8.0,
        min_font_pt=6.0,
        figure_size_in=[3.33, 2.5],
    ),
    "revtex": JournalProfile(
        name="revtex",
        columnwidth_pt=246.0,
        textwidth_pt=510.0,
        base_font_pt=8.0,
        tick_font_pt=7.0,
        min_font_pt=6.0,
        figure_size_in=[3.4, 2.5],
    ),
}


def get_journal_profile(name: str | JournalProfile) -> JournalProfile:
    """Return the :class:`JournalProfile` for a named journal preset."""
    if isinstance(name, JournalProfile):
        return name
    if not isinstance(name, str):
        raise TypeError(
            f"journal must be a name or JournalProfile, got {type(name).__name__}"
        )
    prof = JOURNAL_PROFILES.get(name.lower())
    if prof is None:
        raise ValueError(
            f"unknown journal profile {name!r}; choose from {sorted(JOURNAL_PROFILES)}"
        )
    return prof


AVAILABLE_JOURNALS = tuple(JOURNAL_PROFILES)

# Default figure size (inches) per journal. Applied to the *spec* itself
# (by the ``SetJournal`` reducer case), not via rcParams — see the note on
# ``journal_overrides`` above for why.
JOURNAL_SIZES: dict[str, list[float]] = {
    name: prof.figure_size_in for name, prof in JOURNAL_PROFILES.items()
}


# --------------------------------------------------------------------------
# Journal overrides (applied on top of a theme's rcParams)
# --------------------------------------------------------------------------
def journal_overrides(journal: str | None) -> dict:
    """rcParams overrides for a journal preset (fonts/linewidths only).

    Figure *size* is intentionally **not** an rcParam here: ``render()``
    always passes ``figsize=`` explicitly to ``plt.subplots()``, which would
    silently shadow a rcParams-only size override. See ``JOURNAL_SIZES`` /
    ``mudplot.actions.SetJournal`` for how the default size is actually
    applied (through the spec, not rcParams).

    This registry (a *style*: fonts/linewidths/default figure size, applied
    via ``.journal(name)``) is unified with ``mudplot.tex.TEX_PRESETS`` (a
    TeX document class's *column geometry*, applied via
    ``.tex_size(name, ...)``/``.preview(tex=name)``) via
    ``JOURNAL_PROFILES``. See ``mudplot.capabilities()["journal_profiles"]``
    for the machine-readable summary.
    """
    if journal is None:
        return {}
    prof = get_journal_profile(journal)
    family_key = "font.serif" if prof.font_family == "serif" else "font.sans-serif"
    return {
        "font.family": prof.font_family,
        family_key: list(prof.font_names),
        "font.size": prof.base_font_pt,
        "axes.labelsize": prof.base_font_pt,
        "axes.titlesize": prof.base_font_pt + 1,  # a touch larger than body text
        "xtick.labelsize": prof.tick_font_pt,
        "ytick.labelsize": prof.tick_font_pt,
        "legend.fontsize": prof.tick_font_pt,
        "axes.linewidth": prof.line_width_pt,
    }


# --------------------------------------------------------------------------
# ThemeSpec -> rcParams
# --------------------------------------------------------------------------
def _font_rc(f: FontSpec) -> dict:
    rc = {
        "font.family": f.family,
        "font.size": f.size,
        "axes.titlesize": f.title_size,
        "axes.labelsize": f.label_size,
        "xtick.labelsize": f.tick_size,
        "ytick.labelsize": f.tick_size,
        "legend.fontsize": f.tick_size,
        "text.usetex": f.use_tex,
    }
    return rc


def _axes_rc(a: AxesSpec) -> dict:
    return {
        "axes.linewidth": a.line_width,
        "axes.spines.left": "L" in a.spines,
        "axes.spines.right": "R" in a.spines,
        "axes.spines.top": "T" in a.spines,
        "axes.spines.bottom": "B" in a.spines,
    }


def _grid_rc(g: GridSpec) -> dict:
    return {
        "axes.grid": g.show,
        "axes.grid.axis": g.axis,
        "axes.grid.which": "major",
        "grid.linewidth": g.line_width,
        "grid.alpha": g.alpha,
    }


def _ticks_rc(t: TicksSpec) -> dict:
    return {
        "xtick.direction": t.direction,
        "ytick.direction": t.direction,
        "xtick.major.size": t.major_size,
        "ytick.major.size": t.major_size,
        "xtick.minor.size": t.minor_size,
        "ytick.minor.size": t.minor_size,
        "xtick.major.width": t.width,
        "ytick.major.width": t.width,
        "xtick.minor.visible": t.minor_visible,
        "ytick.minor.visible": t.minor_visible,
        "xtick.labelbottom": True,
        "xtick.labeltop": False,
        "ytick.labelleft": True,
        "ytick.labelright": False,
        "xtick.top": t.top,
        "ytick.right": t.right,
    }


def _palette_colors(p: PaletteSpec, n: int) -> list[str]:
    if p.colors is not None:
        from ._scalar_display import palette_issues

        if problems := palette_issues(p):
            raise ValueError("; ".join(problems))
        count = max(n, len(p.colors))
        return [p.colors[i % len(p.colors)] for i in range(count)]

    from .color import palette as P

    if p.kind == "qualitative":
        if p.preset is not None:
            pal = P.preset_qualitative(p.preset, max(n, 1), cvd_safe=p.cvd_safe)
        else:
            pal = P.qualitative(
                max(n, 1),
                lightness=p.lightness,
                chroma=p.chroma,
                hue_start=p.hue_start,
                cvd_safe=p.cvd_safe,
            )
    elif p.kind == "sequential":
        pal = P.sequential(max(n, 2))
    elif p.kind == "diverging":
        pal = P.diverging(max(n, 2))
    else:
        raise ValueError(f"unknown palette kind: {p.kind!r}")
    return list(pal.hex)


def _palette_rc(p: PaletteSpec, n: int = 10) -> dict:
    from cycler import cycler

    return {"axes.prop_cycle": cycler("color", _palette_colors(p, n))}


def spec_to_rcparams(
    theme: ThemeSpec, journal: str | None = None, n_colors: int = 10
) -> dict:
    """Flatten a ThemeSpec (+ optional journal) into matplotlib rcParams."""
    rc: dict = {
        "legend.frameon": False,
        "savefig.bbox": "tight",
        "savefig.pad_inches": 0.05,
    }
    rc.update(_font_rc(theme.font))
    if theme.context is not None:
        factor = CONTEXT_SCALES[theme.context]
        for key in (
            "font.size",
            "axes.titlesize",
            "axes.labelsize",
            "xtick.labelsize",
            "ytick.labelsize",
            "legend.fontsize",
        ):
            rc[key] *= factor
    rc.update(_axes_rc(theme.axes))
    rc.update(_grid_rc(theme.grid))
    rc.update(_ticks_rc(theme.ticks))
    rc.update(_palette_rc(theme.palette, n=n_colors))
    if theme.name == "publication":
        rc.update(
            {
                "axes.axisbelow": True,
                "axes.edgecolor": "#64748b",
                "axes.labelcolor": "#334155",
                "axes.titlepad": 12.0,
                "axes.labelpad": 7.0,
                "grid.color": "#94a3b8",
                "text.color": "#1f2937",
                "xtick.color": "#475569",
                "ytick.color": "#475569",
                "xtick.major.pad": 5.0,
                "ytick.major.pad": 5.0,
                "hatch.linewidth": 0.45,
            }
        )
    if theme.stroke is not None:
        weights = STROKE_PROFILES[theme.stroke]
        rc["lines.linewidth"] = weights.line
        rc["hatch.linewidth"] = weights.hatch
        rc["xtick.minor.width"] = rc["ytick.minor.width"] = theme.ticks.width
    rc.update(journal_overrides(journal))
    return rc
