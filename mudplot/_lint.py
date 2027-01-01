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

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, cast

from ._layout import resolve_policy
from ._series_style import companions, names_on_axis, unlisted_layers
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
    layer: int | None = None
    group: str | None = None
    legend_entry: int | None = None
    measured: bool | None = None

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


def _legend_entry_counts(spec: FigureSpec) -> list[int]:
    """Entries of every legend a reader gets: one per panel, or a shared one."""
    columns, shared = spec.data.columns, spec.shared_legend is not None
    counts: list[int] = []
    sources: dict[str, set] = {}
    for panel in spec.panels:
        if not panel.legend.show and not shared:
            continue
        unlisted = unlisted_layers(spec, panel)
        pairs = companions(panel, columns)
        found = []
        for index, layer in enumerate(panel.layers):
            owner = panel.layers[pairs[index]] if index in pairs else None
            if (
                index in unlisted
                or layer.label_at is not None
                or (owner is not None and (layer.group or layer.label == owner.label))
            ):
                continue
            if layer.group and layer.group in columns:
                referred = layer.references or {}
                found += [
                    (name, referred.get(name))
                    for name in {str(v) for v in columns[layer.group]}
                ]
            elif layer.label:
                found.append((layer.label, layer))
        counts.append(len(found))
        for name, source in found:
            known = sources.setdefault(name, set())
            if source is not None and (source.citation or source.href):
                known.add((source.citation or None, source.href or None))
    # One name with two sources keeps an entry for each.
    return [sum(max(len(s), 1) for s in sources.values())] if shared else counts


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


def _check_legend_size(counts: list[int], max_entries: int, issues: list) -> None:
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


def _omitted_groups(spec: FigureSpec, panel, layer) -> tuple[int, int]:
    """Groups and rows that an explicit order leaves out of this panel."""
    from ._facet import panel_columns
    from ._semantics import categorical, category_key

    roles = layer.semantics
    column, order = layer.group, layer.hue_order
    if roles is not None:
        if roles.hue_kind != "categorical":
            return 0, 0
        column, order = roles.hue, roles.hue_order
    if order is None or column not in spec.data.columns:
        return 0, 0
    kept = {category_key(level) for level in order if categorical(level)}
    left_out = [
        key
        for value in panel_columns(spec.data.columns, panel)[column]
        if categorical(value) and (key := category_key(value)) not in kept
    ]
    return len(set(left_out)), len(left_out)


def _check_layers(spec: FigureSpec, issues: list) -> None:
    """Options that quietly drop data or draw nothing."""
    for pi, panel in enumerate(spec.panels):
        unlisted = unlisted_layers(spec, panel)
        for li, layer in enumerate(panel.layers):

            def note(code, message, suggestion, pi=pi, li=li):
                issues.append(
                    LintIssue("warning", message, code, suggestion, panel=pi, layer=li)
                )

            groups, rows = _omitted_groups(spec, panel, layer)
            if groups:
                note(
                    "omitted-groups",
                    f"hue_order leaves out {groups} group(s) of this panel "
                    f"({rows} rows).",
                    "Add them to hue_order, or say in the caption that they are "
                    "not shown.",
                )
            mapped = layer.c is not None or (
                layer.semantics is not None
                and layer.semantics.hue is not None
                and layer.semantics.hue_kind == "numeric"
            )
            if (
                layer.colorbar
                and layer.type in ("barplot", "pointplot", "scatter")
                and not mapped
            ):
                note(
                    "missing-colorbar",
                    f"colorbar=True draws nothing: no numeric column colours this "
                    f"{layer.type}.",
                    'Map one with semantics={"hue": ..., "hue_kind": "numeric"}, or '
                    "remove colorbar.",
                )
            if (
                panel.legend.show
                and spec.shared_legend is None
                and li not in unlisted
                and names_on_axis(panel, layer, spec.data.columns)
            ):
                note(
                    "repeated-names",
                    f"The legend repeats the {layer.x!r} names that the axis "
                    "already shows.",
                    "Hide it with .legend(show=False), or leave the legend at its "
                    "default, which omits such names.",
                )


def _about_references(problem: str) -> bool:
    return any(word in problem for word in ("citation", "href", "reference"))


def _check_references(problems: list[str], issues: list) -> None:
    """``problems`` are what structural validation says about the references."""
    if problems:
        issues.extend(
            LintIssue("error", problem, "invalid-spec") for problem in problems
        )
    else:
        issues.append(LintIssue("ok", "citation/href metadata is well-formed"))


def _citation_sites(spec: FigureSpec):
    for pi, panel in enumerate(spec.panels):
        yield pi, None, None, f"panel {pi} title", panel.title_citation
        for li, layer in enumerate(panel.layers):
            where = f"panel {pi} layer {li}"
            yield pi, li, None, where, layer.citation
            for group, ref in sorted((layer.references or {}).items()):
                yield pi, li, group, f"{where} reference[{group!r}]", ref.citation


def _check_bib(spec, catalog: ReferenceCatalog, issues, slots) -> None:
    unused_duplicates = set(catalog.duplicate_keys)
    for panel, layer, group, where, citation in _citation_sites(spec):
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
            slot = slots.get((panel, layer, group))
            location = where if slot is None else f"{where} legend entry {slot}"
            issues.append(
                LintIssue(
                    "error",
                    f"{location}: {message}",
                    code,
                    suggestion,
                    panel,
                    layer,
                    group,
                    slot,
                )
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

    ``visual=True`` measures the drawn figure with its stored layout policy;
    ``layout_policy`` picks another one or ``"off"``.
    """
    from .validate import validate

    if layout_policy is not None and not visual:
        raise ValueError("layout_policy requires visual=True")
    problems = validate(spec)
    if problems and (visual or not all(map(_about_references, problems))):
        # Nothing else about a figure that cannot be drawn is worth a check.
        return LintReport(
            tuple(
                LintIssue(
                    "error",
                    problem,
                    "invalid-spec",
                    "Correct it first; the figure cannot be drawn.",
                )
                for problem in problems
            )
        )
    # A stored policy changes the drawing only, so static checks ignore it.
    policy = resolve_policy(spec, layout_policy) if visual else None
    if policy is not None:
        from ._quality import prepare

        spec = prepare(spec, policy)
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
    if not visual:  # The drawing has the real legends.
        _check_legend_size(_legend_entry_counts(spec), effective_max_legend, issues)
    _check_layers(spec, issues)
    _check_references(problems, issues)
    measurements = {}
    slots = {}
    try:
        from ._lint_marks import assess_marks, configured_marks
    except ModuleNotFoundError as exc:
        if exc.name != "numpy":
            raise
        extra = "render" if visual else "color"
        raise ImportError(
            f"mark checks require NumPy; install 'mudplot[{extra}]'"
        ) from exc

    if visual:
        try:
            import matplotlib.pyplot as plt
        except ModuleNotFoundError as exc:
            if exc.name != "matplotlib":
                raise
            raise ImportError(
                "visual lint requires Matplotlib; install 'mudplot[render]'"
            ) from exc

        from ._lint_artists import RenderTrace
        from ._quality import assess, legend_sizes
        from ._render import _LINT_TRACE, render

        trace = RenderTrace()
        token = _LINT_TRACE.set(trace)
        try:
            figure = render(spec, layout_policy=policy or "off")
        finally:
            _LINT_TRACE.reset(token)
        try:
            visual_font = (
                effective_min_font if min_font_pt is not None or profile else 8.0
            )
            result = assess(figure, spec, min_font_pt=visual_font, trace=trace)
            issues.extend(result.issues)
            _check_legend_size(legend_sizes(figure), effective_max_legend, issues)
            measurements = result.measurements
            slots = trace.check_marks(spec, figure, issues)
            if policy is not None:
                measurements["repairs"] = cast(Any, figure).mudplot_quality["repairs"]
        finally:
            plt.close(figure)
    else:
        assess_marks(configured_marks(spec), issues, "Configured")
    if bib is not None:
        if not isinstance(bib, ReferenceCatalog):
            bib = ReferenceCatalog.from_bib(bib)
        _check_bib(spec, bib, issues, slots)
    return LintReport(tuple(issues), measurements)
