"""Figure lint / publication preflight (P2-4): a paper-figure *QA* pass,
distinct from :mod:`mudplot.validate` (which only checks structural
correctness -- "is `axis='y2'` legal on this layer type"). This checks
publication-quality *heuristics* -- "does this actually work as a
readable, greyscale/CVD-safe paper figure at its configured size" --
deliberately as non-blocking findings (ok/warning/error) an author reviews
and decides on, rather than `validate()`'s all-or-nothing raise.

This module itself needs nothing beyond the stdlib to *import* (matching
the rest of the dependency-free core); ``lint_figure()`` needs the colour engine
(numpy) the moment it actually runs the palette check, imported lazily
inside that one check only.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, cast

from .bib import ReferenceCatalog
from .spec import FigureSpec
from .theme import JOURNAL_PROFILES, JournalProfile

__all__ = ["LintIssue", "LintReport", "lint_figure"]

_LEVEL_SYMBOL = {"ok": "\u2713", "warning": "\u26a0", "error": "\u2717"}


@dataclass(frozen=True)
class LintIssue:
    level: str  # "ok" | "warning" | "error"
    message: str
    code: str = "style"
    suggestion: str = ""
    panel: int | None = None

    def __str__(self) -> str:
        return f"{_LEVEL_SYMBOL[self.level]} {self.message}"


@dataclass(frozen=True)
class LintReport:
    issues: tuple[LintIssue, ...]
    measurements: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        """JSON-safe findings with repair suggestions and physical measurements."""
        return {
            "ok": self.ok,
            "issues": [asdict(i) for i in self.issues],
            "measurements": self.measurements,
        }

    @property
    def ok(self) -> bool:
        """No ``error``-level issues (``warning``s don't fail a report --
        they're judgment calls to review, not hard failures)."""
        return not any(i.level == "error" for i in self.issues)

    def __iter__(self):
        return iter(self.issues)

    def __len__(self) -> int:
        return len(self.issues)

    def __str__(self) -> str:
        return "\n".join(str(i) for i in self.issues)


def _series_counts(spec: FigureSpec) -> list[int]:
    """Distinct colour-cycle series per panel (reuses the exact same
    counting logic the renderer uses to size its palette, so a lint
    finding always agrees with what actually gets drawn)."""
    from ._render import _count_colors
    from ._semantics import shared_scale_domains

    domains = shared_scale_domains(spec)
    return [
        _count_colors(FigureSpec(panels=[p], data=spec.data), domains=domains)
        for p in spec.panels
    ]


def _legend_entry_counts(spec: FigureSpec) -> list[int]:
    counts = []
    for panel in spec.panels:
        if not panel.legend.show:
            counts.append(0)
            continue
        n = 0
        for layer in panel.layers:
            if layer.group and layer.group in spec.data.columns:
                n += len({str(v) for v in spec.data.columns[layer.group]})
            elif layer.label:
                n += 1
        counts.append(n)
    return counts


def _max_group_size(spec: FigureSpec) -> int:
    sizes = [0]
    for panel in spec.panels:
        for layer in panel.layers:
            if layer.group and layer.group in spec.data.columns:
                sizes.append(len({str(v) for v in spec.data.columns[layer.group]}))
    return max(sizes)


def _check_geometry(
    spec: FigureSpec,
    profile: JournalProfile | None,
    journal_name: str | None,
    issues: list,
) -> None:
    if journal_name is None and profile is None:
        return
    from .tex import PT_PER_INCH, TEX_PRESETS

    name = profile.name if profile else journal_name
    col_pt = profile.columnwidth_pt if profile else None
    text_pt = profile.textwidth_pt if profile else None
    if col_pt is None or text_pt is None:
        ctx = TEX_PRESETS.get(journal_name) if journal_name else None
        if ctx is None:
            issues.append(
                LintIssue(
                    "warning",
                    f"no known TeX column geometry for journal {journal_name!r} "
                    f"(known: {sorted(TEX_PRESETS)}) -- skipping width check",
                )
            )
            return
        col_pt, text_pt = ctx.columnwidth_pt, ctx.textwidth_pt

    width_in = spec.size[0]
    col_in = col_pt / PT_PER_INCH
    full_in = text_pt / PT_PER_INCH
    if width_in <= col_in + 1e-9:
        issues.append(
            LintIssue(
                "ok",
                f"width fits {name} single column ({width_in:.2f}in <= {col_in:.2f}in)",
            )
        )
    elif width_in <= full_in + 1e-9:
        issues.append(
            LintIssue(
                "ok",
                f"width fits {name} full text width "
                f"({width_in:.2f}in <= {full_in:.2f}in), spans both columns",
            )
        )
    else:
        issues.append(
            LintIssue(
                "error",
                f"width {width_in:.2f}in exceeds {name}'s full text width "
                f"({full_in:.2f}in)",
            )
        )


def _check_dpi(spec: FigureSpec, profile: JournalProfile | None, issues: list) -> None:
    if profile is None:
        return
    if spec.dpi < profile.recommended_dpi:
        issues.append(
            LintIssue(
                "warning",
                f"dpi ({spec.dpi}) is below {profile.name}'s recommended "
                f"{profile.recommended_dpi} DPI for raster submission",
            )
        )
    else:
        issues.append(
            LintIssue(
                "ok",
                f"dpi ({spec.dpi}) meets {profile.name} recommendation "
                f"({profile.recommended_dpi} DPI)",
            )
        )


def _check_font_sizes(spec: FigureSpec, min_pt: float, issues: list) -> None:
    f = spec.theme.font
    sizes = {
        "body": f.size,
        "label": f.label_size,
        "title": f.title_size,
        "tick": f.tick_size,
    }
    too_small = {k: v for k, v in sizes.items() if v < min_pt}
    if too_small:
        detail = ", ".join(f"{k}={v:g}pt" for k, v in sorted(too_small.items()))
        issues.append(LintIssue("warning", f"text below {min_pt:g}pt: {detail}"))
    else:
        issues.append(LintIssue("ok", f"all text >= {min_pt:g}pt"))


def _check_palette(spec: FigureSpec, issues: list) -> None:
    n = max(_series_counts(spec), default=1)
    if n < 2:
        return  # nothing to distinguish -- palette safety is moot
    from .color import palette as P

    pal_spec = spec.theme.palette
    try:
        # Mirrors mudplot.theme._palette_rc()'s own construction exactly, so
        # a lint finding never disagrees with what render() actually draws.
        if pal_spec.preset:
            pal = P.preset_qualitative(pal_spec.preset, n, cvd_safe=pal_spec.cvd_safe)
        else:
            pal = P.qualitative(
                n,
                lightness=pal_spec.lightness,
                chroma=pal_spec.chroma,
                hue_start=pal_spec.hue_start,
                cvd_safe=pal_spec.cvd_safe,
            )
        report = pal.report()
    except Exception as e:  # pragma: no cover -- defensive, not expected
        issues.append(LintIssue("warning", f"could not evaluate palette safety: {e}"))
        return
    if report.get("cvd_safe"):
        issues.append(
            LintIssue("ok", f"palette passes CVD-safety threshold ({n} series)")
        )
    else:
        issues.append(
            LintIssue(
                "warning",
                f"palette does not pass the measured CVD-safety threshold for "
                f"{n} series -- see Palette.report()",
            )
        )
    if report.get("grayscale_safe"):
        issues.append(LintIssue("ok", "palette distinguishable in true greyscale"))
    else:
        issues.append(
            LintIssue("warning", "palette colours become ambiguous in true greyscale")
        )


def _check_redundant_encoding(spec: FigureSpec, issues: list) -> None:
    has_grouped = _max_group_size(spec) > 1
    if not has_grouped:
        return
    if spec.theme.redundant_encoding:
        issues.append(
            LintIssue(
                "ok",
                "grouped series have redundant marker/line-style/hatch encoding",
            )
        )
    else:
        issues.append(
            LintIssue(
                "warning",
                "grouped series rely on colour alone (theme.redundant_encoding is "
                "off) -- ambiguous for CVD viewers/greyscale print",
            )
        )


def _check_marker_style_repetition(spec: FigureSpec, issues: list) -> None:
    if not spec.theme.redundant_encoding:
        return  # already flagged by _check_redundant_encoding
    n = _max_group_size(spec)
    cycle_len = min(len(spec.theme.markers) or 1, len(spec.theme.line_styles) or 1)
    if n > cycle_len:
        issues.append(
            LintIssue(
                "warning",
                f"{n} series in one group exceeds the marker/line-style cycle "
                f"length ({cycle_len}) -- some series become ambiguous in "
                "greyscale once colour is removed",
            )
        )
    elif n > 1:
        issues.append(
            LintIssue("ok", "grouped series stay distinguishable in greyscale")
        )


def _check_legend_size(spec: FigureSpec, max_entries: int, issues: list) -> None:
    counts = _legend_entry_counts(spec)
    worst = max(counts, default=0)
    if worst == 0:
        return
    if worst > max_entries:
        issues.append(
            LintIssue(
                "warning",
                f"legend contains {worst} entries (> {max_entries}) -- consider "
                "splitting into panels or using direct labelling",
            )
        )
    else:
        issues.append(LintIssue("ok", f"legend size ({worst} entries) is reasonable"))


def _check_references(spec: FigureSpec, issues: list) -> None:
    from .validate import validate

    ref_problems = [
        p for p in validate(spec) if "citation" in p or "href" in p or "reference" in p
    ]
    if ref_problems:
        for p in ref_problems:
            issues.append(LintIssue("error", p))
    else:
        issues.append(LintIssue("ok", "citation/href metadata is well-formed"))


def _citation_sites(spec: FigureSpec) -> Iterator[tuple[int, str, str | None]]:
    for pi, panel in enumerate(spec.panels):
        yield pi, f"panel {pi} title", panel.title_citation
        for li, layer in enumerate(panel.layers):
            where = f"panel {pi} layer {li}"
            yield pi, where, layer.citation
            if layer.references:
                for group, ref in sorted(layer.references.items()):
                    yield pi, f"{where} reference[{group!r}]", ref.citation


def _check_bib(spec: FigureSpec, catalog: ReferenceCatalog, issues: list) -> None:
    unused_duplicates = set(catalog.duplicate_keys)
    for panel, where, citation in _citation_sites(spec):
        if not isinstance(citation, str):
            continue  # absent, or already diagnosed by structural validation
        for part in citation.split(","):
            key = part.strip()
            if not key:
                continue
            if key in catalog.duplicate_keys:
                unused_duplicates.discard(key)
                code = "bib-duplicate"
                message = f"duplicate BibTeX key {key!r}"
                suggestion = "Give each bibliography entry a unique key."
            elif key not in catalog:
                code = "bib-missing"
                message = f"missing BibTeX key {key!r}"
                suggestion = "Correct the citation or add the key to the bibliography."
            else:
                continue
            issues.append(
                LintIssue("error", f"{where}: {message}", code, suggestion, panel)
            )
    for key in sorted(unused_duplicates):
        issues.append(
            LintIssue(
                "error",
                f"bibliography: duplicate BibTeX key {key!r} (unused)",
                "bib-duplicate",
                "Give each bibliography entry a unique key.",
            )
        )


def lint_figure(
    spec: FigureSpec,
    *,
    journal: str | JournalProfile | None = None,
    min_font_pt: float | None = None,
    max_legend_entries: int | None = None,
    visual: bool = False,
    layout_policy: str | None = None,
    bib: ReferenceCatalog | str | Path | None = None,
) -> LintReport:
    """Run a publication-preflight pass over ``spec``.

    Unlike :func:`mudplot.validate.validate` (structural correctness,
    all-or-nothing), this returns a mix of ``ok``/``warning``/``error``
    findings for an author to review -- most are judgment calls (a legend
    with 9 entries might be exactly right for a particular figure), not
    hard failures. ``report.ok`` is ``False`` only if an ``error``-level
    issue was found (e.g. the figure doesn't fit the named journal's page,
    or a reference field is malformed).

    ``journal`` names a preset from ``mp.JOURNAL_PROFILES`` (e.g. ``"ieee"``,
    ``"nature"``, ``"acm"``, ``"revtex"``) or passes a :class:`~mudplot.JournalProfile`
    to check the figure's configured physical size, DPI, and font limits
    against; omit it to auto-detect from ``spec.journal`` (if set) or skip
    journal-specific checks.

    ``bib`` checks citation keys against a ``ReferenceCatalog`` or a UTF-8
    ``.bib`` path. Missing citations and duplicate definitions are errors.
    """
    if layout_policy is not None and not visual:
        raise ValueError("layout_policy requires visual=True")
    if layout_policy is not None:
        from ._quality import prepare

        spec = prepare(spec, layout_policy)
    target = journal if journal is not None else spec.journal
    if isinstance(target, JournalProfile):
        profile: JournalProfile | None = target
        journal_name: str | None = target.name
    elif isinstance(target, str):
        journal_name = target
        profile = JOURNAL_PROFILES.get(target.lower())
    else:
        profile = None
        journal_name = None

    effective_min_font = (
        min_font_pt
        if min_font_pt is not None
        else (profile.min_font_pt if profile else 5.0)
    )
    effective_max_legend = (
        max_legend_entries
        if max_legend_entries is not None
        else (profile.max_legend_entries if profile else 8)
    )

    issues: list[LintIssue] = []
    _check_geometry(spec, profile, journal_name, issues)
    _check_dpi(spec, profile, issues)
    _check_font_sizes(spec, effective_min_font, issues)
    _check_palette(spec, issues)
    _check_redundant_encoding(spec, issues)
    _check_marker_style_repetition(spec, issues)
    _check_legend_size(spec, effective_max_legend, issues)
    _check_references(spec, issues)
    if bib is not None:
        if not isinstance(bib, ReferenceCatalog):
            bib = ReferenceCatalog.from_bib(bib)
        _check_bib(spec, bib, issues)
    measurements = {}
    if visual:
        import matplotlib.pyplot as plt

        from ._quality import assess
        from ._render import render

        figure = render(spec, layout_policy=layout_policy)
        try:
            visual_font = (
                effective_min_font if min_font_pt is not None or profile else 8.0
            )
            result = assess(figure, spec, min_font_pt=visual_font)
            issues.extend(result.issues)
            measurements = result.measurements
            if layout_policy is not None:
                measurements["repairs"] = cast(Any, figure).mudplot_quality["repairs"]
        finally:
            plt.close(figure)
    return LintReport(tuple(issues), measurements)
