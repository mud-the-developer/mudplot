"""Citation/href metadata on legend entries and titles.

The same spec renders differently per output format: plain text in raster
output, a clickable link in SVG, and real LaTeX macros in PGF (so the
*paper's* bibliography and hyperref resolve them at compile time).
"""

import matplotlib

matplotlib.use("Agg")

import re
import shutil
import subprocess
import sys
import warnings
import xml.etree.ElementTree as ET

import matplotlib.pyplot as plt
import mudplot as mp
import pytest
from mudplot.__main__ import main
from mudplot._render import _substitute_pgf_references

DOI = "https://doi.org/10.1145/358669.358692"
PAPER_A = "https://example.org/paper-a"
PAPER_B = "https://example.org/paper-b"
SVG = "{http://www.w3.org/2000/svg}"

# matplotlib's pgf backend measures text by running a real TeX engine, so
# .pgf export (unlike every other format) needs one installed.
needs_tex = pytest.mark.skipif(
    shutil.which(matplotlib.rcParams["pgf.texsystem"]) is None,
    reason="no TeX installation for .pgf export",
)


def _plot():
    return (
        mp.plot({"x": [1, 2, 3], "y": [1, 4, 9]})
        .line("x", "y", label="RANSAC", citation="fischler1981", href=DOI)
        .labels(title="Robust fitting")
        .title_reference(citation="hartley2003")
    )


def _grouped_plot():
    return mp.plot(
        {
            "snr": [1, 2, 3, 1, 2, 3],
            "bler": [0.9, 0.5, 0.1, 0.8, 0.4, 0.2],
            "method": ["RANSAC"] * 3 + ["J-Linkage"] * 3,
        }
    ).line(
        "snr",
        "bler",
        group="method",
        references={
            "RANSAC": mp.Reference(citation="fischler_1981", href=DOI),
            "J-Linkage": mp.Reference(citation="toldo_2008"),
        },
    )


def _save(make_plot, tmp_path, name):
    path = tmp_path / name
    plt.close(mp.save(make_plot().spec, str(path)))
    return path.read_text(encoding="utf-8")


@needs_tex
def test_pgf_export_emits_figcite_and_href_macros(tmp_path):
    pgf = _save(_plot, tmp_path, "fig.pgf")
    # the paper's own \figcite/\href, not a baked-in citation number
    assert "\\figcite{fischler1981}" in pgf
    assert "\\figcite{hartley2003}" in pgf
    assert f"\\href{{{DOI}}}{{" in pgf
    # the plain label survives, and no internal marker leaks into the output
    assert "RANSAC" in pgf
    assert "\u00ab" not in pgf and "\u00bb" not in pgf


def test_svg_export_makes_the_legend_entry_a_link(tmp_path):
    svg = _save(_plot, tmp_path, "fig.svg")
    assert DOI in svg
    # SVG has no bibliography to resolve a citation key against, so the key
    # must not be dumped into the visible text
    assert "fischler1981" not in svg


def test_unknown_pgf_reference_marker_is_left_unchanged():
    text = "before `99' after"
    assert _substitute_pgf_references(text, [("cite", "known")]) == text


def test_raster_export_keeps_labels_plain(tmp_path):
    spec = _plot().spec
    fig = mp.save(spec, str(tmp_path / "fig.png"))
    try:
        legend = fig.axes[0].get_legend()
        assert legend is not None
        labels = [t.get_text() for t in legend.get_texts()]
    finally:
        plt.close(fig)
    assert labels == ["RANSAC"]


@needs_tex
def test_pgf_raster_sidecars_use_the_final_basename(tmp_path):
    path = tmp_path / "heat.pgf"
    plot = mp.plot({}).matrix("m", [[1, 2], [3, 4]]).heatmap("m")
    plt.close(mp.save(plot.spec, path))

    sidecars = sorted(tmp_path.glob("heat-img*.png"))
    assert sidecars
    pgf = path.read_text(encoding="utf-8")
    assert all(sidecar.name in pgf for sidecar in sidecars)
    assert not list(tmp_path.glob(".heat*"))


@needs_tex
def test_references_do_not_disturb_layout(tmp_path):
    """The markers sit in the text matplotlib measures while laying out, so
    an over-long one silently wrecks the figure (a full URL collapsed the
    axes to zero size) -- a regression invisible in the file contents.
    """
    with warnings.catch_warnings():
        warnings.simplefilter("error", UserWarning)
        plt.close(mp.save(_plot().spec, str(tmp_path / "fig.pgf")))


@needs_tex
def test_grouped_references_do_not_disturb_layout(tmp_path):
    with warnings.catch_warnings():
        warnings.simplefilter("error", UserWarning)
        plt.close(mp.save(_grouped_plot().spec, str(tmp_path / "fig.pgf")))


def test_reference_metadata_round_trips_through_json():
    p = _plot()
    restored = mp.Plot.from_json(p.to_json())
    layer = restored.spec.panels[0].layers[0]
    assert (layer.citation, layer.href) == ("fischler1981", DOI)
    panel = restored.spec.panels[0]
    assert (panel.title_citation, panel.title_href) == ("hartley2003", None)


def test_tex_unsafe_reference_metadata_is_rejected():
    # substituted into .pgf source verbatim -> a trust boundary
    p = mp.plot({"x": [1], "y": [1]}).line(
        "x", "y", label="L", citation="a} \\input{/etc/passwd"
    )
    issues = mp.validate(p.spec)
    assert any("citation" in i for i in issues)
    with pytest.raises(ValueError):
        mp.render(p.spec)


def test_grouped_reference_round_trips_through_json():
    p = _grouped_plot()
    restored = mp.Plot.from_json(p.to_json())
    refs = restored.spec.panels[0].layers[0].references
    assert refs is not None
    assert refs["RANSAC"].citation == "fischler_1981"
    assert refs["RANSAC"].href == DOI
    assert refs["J-Linkage"].citation == "toldo_2008"
    assert refs["J-Linkage"].href is None
    assert restored.to_json() == p.to_json()


def test_group_without_a_references_entry_gets_no_decoration():
    # J-Linkage has a citation but no href -> its legend text is plain
    p = _grouped_plot()
    fig = mp.render(p.spec)
    try:
        legend = fig.axes[0].get_legend()
        assert legend is not None
        labels = [t.get_text() for t in legend.get_texts()]
    finally:
        plt.close(fig)
    assert labels == ["RANSAC", "J-Linkage"]


@pytest.mark.parametrize(
    "citation", ["fischler_1981", "han:v2v_2019", "smith-2025-ai", "deepmimo_v3"]
)
def test_realistic_bibtex_keys_pass_validation(citation):
    # underscore/colon/dash are ordinary BibTeX-key characters; only
    # macro-injection-risk characters (braces, backslash, ...) are unsafe
    p = mp.plot({"x": [1], "y": [1]}).line("x", "y", citation=citation)
    assert mp.validate(p.spec) == []


@pytest.mark.parametrize(
    "href",
    [
        "https://example.org/paper_v2?x=1&format=pdf#section_2",
        "https://doi.org/10.1145/358669.358692",
        "https://example.org/a%20b?q=1~2",
        "mailto:author@example.org",
    ],
)
def test_realistic_urls_with_query_fragment_pass_validation(href):
    # hyperref reads \href{URL}{...}'s URL argument with special catcodes
    # (like \url), so ordinary URL punctuation renders correctly as-is
    p = mp.plot({"x": [1], "y": [1]}).line("x", "y", href=href)
    assert mp.validate(p.spec) == []


@needs_tex
def test_url_with_query_and_fragment_compiles_as_href(tmp_path):
    href = "https://example.org/paper_v2?x=1&format=pdf#section_2"

    def make():
        return mp.plot({"x": [1], "y": [1]}).line("x", "y", label="L", href=href)

    pgf = _save(make, tmp_path, "fig.pgf")
    assert f"\\href{{{href}}}{{" in pgf


@pytest.mark.parametrize(
    "href",
    [
        "javascript:alert(1)",
        "data:text/html,<script>alert(1)</script>",
        "file:///etc/passwd",
        "ftp://example.org/paper",
        "//example.org/paper",
        "/relative/paper",
        "https:///missing-host",
        "https://example.org:not-a-port/paper",
        "mailto:",
        "https://example.org/has space",
    ],
)
def test_href_rejects_active_non_web_relative_and_malformed_uris(href):
    p = mp.plot({"x": [1], "y": [1]}).line("x", "y", href=href)
    assert any("href" in issue for issue in mp.validate(p.spec))


def test_active_href_cannot_reach_standalone_svg(tmp_path):
    p = mp.plot({"x": [1], "y": [1]}).line(
        "x", "y", label="unsafe", href="javascript:alert(1)"
    )
    output = tmp_path / "unsafe.svg"
    with pytest.raises(ValueError, match="href"):
        p.save(output)
    assert not output.exists()


def test_brace_and_backslash_are_still_rejected_in_citation_and_href():
    p = mp.plot({"x": [1], "y": [1]}).line(
        "x", "y", citation="a} \\input{x", href="http://x/{y}"
    )
    issues = mp.validate(p.spec)
    assert any("citation" in i for i in issues)
    assert any("href" in i for i in issues)


def test_grouped_reference_entries_are_validated_too():
    p = mp.plot({"x": [1, 2], "y": [1, 2], "g": ["a", "b"]}).line(
        "x", "y", group="g", references={"a": mp.Reference(citation="a}bad")}
    )
    issues = mp.validate(p.spec)
    assert any("reference['a']" in i for i in issues)


def test_backend_capabilities_are_exposed():
    caps = mp.capabilities()["backends"]
    assert caps["pgf"] == {
        "vector": True,
        "citations": True,
        "hyperlinks": True,
        "requires_tex": True,
    }
    assert caps["png"]["citations"] is False
    assert caps["svg"]["hyperlinks"] is True
    assert caps["svg"]["citations"] is False


def test_pgf_export_without_tex_explains_itself(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("shutil.which", lambda _: None)
    spec = _plot().spec
    with pytest.raises(RuntimeError, match="needs a TeX installation"):
        mp.save(spec, str(tmp_path / "fig.pgf"))

    spec_path = tmp_path / "figure.json"
    mp.save_spec(spec, spec_path)
    assert main(["render", str(spec_path), str(tmp_path / "fig.pgf")]) == 1
    assert "error: .pgf export needs a TeX installation" in capsys.readouterr().err


# -- citation measurement policy (P0-3) --------------------------------------
#
# matplotlib lays a figure out *before* the document's own bibliography
# resolves \figcite{key}, so a compact numeric citation ("[12]") and an
# author-year one ("(Fischler and Bolles, 1981)") are measured identically
# by default -- WYSIWYG is only exact for the compact case.
# reference_style(measure_text=...) opts into measuring against a realistic
# example of the actual style instead.


def _legend_width(p):
    fig = mp.render(p.spec, fmt="pgf")
    try:
        fig.canvas.draw()
        legend = fig.axes[0].get_legend()
        assert legend is not None
        return legend.get_window_extent().width
    finally:
        plt.close(fig)


def test_reference_style_measure_text_widens_the_measured_legend():
    base = _plot()
    default_width = _legend_width(base)
    styled_width = _legend_width(
        base.reference_style(measure_text="(Fischler and Bolles, 1981)")
    )
    assert styled_width > default_width


@needs_tex
def test_reference_style_measure_text_never_leaks_into_pgf_output(tmp_path):
    measure_text = "(Fischler and Bolles, 1981)"
    p = _plot().reference_style(measure_text=measure_text)
    assert mp.validate(p.spec) == []
    pgf = _save(lambda: p, tmp_path, "fig.pgf")
    assert "\\figcite{fischler1981}" in pgf
    assert "Fischler and Bolles" not in pgf
    assert "\u00ab" not in pgf and "\u00bb" not in pgf


def test_reference_style_none_restores_the_compact_default():
    p = _plot().reference_style(measure_text="(long author-year style)")
    restored = p.reference_style(measure_text=None)
    assert restored.spec.reference_measure_text is None
    assert _legend_width(restored) == _legend_width(_plot())


def test_reference_style_measure_text_rejects_pgf_escaped_characters():
    p = _plot().reference_style(measure_text="a}bad\\input{x")
    issues = mp.validate(p.spec)
    assert any("reference_measure_text" in i for i in issues)


def test_reference_style_round_trips_through_json():
    p = _plot().reference_style(measure_text="(Author, Year)")
    restored = mp.Plot.from_json(p.to_json())
    assert restored.spec.reference_measure_text == "(Author, Year)"


@needs_tex
def test_measure_text_does_not_widen_a_wrapping_title_citation(tmp_path):
    """Regression: a long title (wrap=True) can split across several .pgf
    text blocks, so a measurement filler applied there can end up separated
    from its sentinel -- which would leak it into the final output instead
    of being stripped. ``_plot()`` already has both a legend citation and a
    ``.title_reference(citation="hartley2003")``; this is the one that
    previously broke when reference_style's filler wasn't title-scoped.
    """
    measure_text = "(Fischler and Bolles, 1981)"
    p = _plot().reference_style(measure_text=measure_text)
    pgf = _save(lambda: p, tmp_path, "fig.pgf")
    assert "\\figcite{fischler1981}" in pgf
    assert "\\figcite{hartley2003}" in pgf
    assert measure_text not in pgf
    assert "Fischler and Bolles" not in pgf


@needs_tex
def test_duplicate_visible_labels_with_distinct_citations_both_survive(
    tmp_path,
):
    p = (
        mp.plot({"x": [1, 2], "y": [3, 4]})
        .line("x", "y", label="Model", citation="citeA")
        .scatter("x", "y", label="Model", citation="citeB")
    )
    pgf = _save(lambda: p, tmp_path, "fig.pgf")
    assert "\\figcite{citeA}" in pgf
    assert "\\figcite{citeB}" in pgf


def _svg_legend_entries(svg):
    """Exported legend entries in DOM order: (visible text, link target or None)."""
    parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))
    root = ET.fromstring(svg, parser=parser)
    (legend,) = (
        node
        for node in root.iter(f"{SVG}g")
        if node.get("id", "").startswith("legend_")
    )
    entries = []
    for group in legend.iter(f"{SVG}g"):
        if not group.get("id", "").startswith("text_"):
            continue
        link = group.find(f"{SVG}a")
        # Matplotlib writes a path-rendered string as a comment beside its
        # glyphs; a linked entry must hold both inside the anchor.
        (label,) = (
            node.text.strip()
            for node in (group if link is None else link).iter()
            if node.tag is ET.Comment
        )
        href = None if link is None else link.get("{http://www.w3.org/1999/xlink}href")
        entries.append((label, href))
    return entries


def _same_label_plot(first, second):
    return (
        mp.plot({"x": [1, 2], "y": [3, 4], "z": [4, 3]})
        .line("x", "y", label="Model", href=first)
        .scatter("x", "z", label="Model", href=second)
    )


@pytest.mark.parametrize(
    "hrefs",
    [(PAPER_A, PAPER_B), (PAPER_B, PAPER_A), (PAPER_A, None), (None, PAPER_B)],
)
def test_svg_legend_entries_sharing_a_label_keep_their_own_links(tmp_path, hrefs):
    svg = _save(lambda: _same_label_plot(*hrefs), tmp_path, "fig.svg")
    assert _svg_legend_entries(svg) == [("Model", hrefs[0]), ("Model", hrefs[1])]


def test_svg_legend_links_follow_handles_across_twin_axes_and_deduplication(
    tmp_path,
):
    def plot():
        p = mp.plot({"x": [1, 2], "y": [3, 4], "z": [40, 30]})
        p.secondary_yaxis("Second")
        # Drawn first on y2, listed last: the primary axis leads the legend.
        p.line("x", "z", label="Model", href=PAPER_B, axis="y2")
        p.line("x", "y", label="Model", href=PAPER_A)
        # The same source and link again collapses into the entry above.
        p.scatter("x", "y", label="Model", href=PAPER_A)
        return p.line("x", "y", label="Model")

    assert _svg_legend_entries(_save(plot, tmp_path, "fig.svg")) == [
        ("Model", PAPER_A),
        ("Model", None),
        ("Model", PAPER_B),
    ]


def test_svg_group_references_link_only_their_own_layer_entries(tmp_path):
    def plot():
        p = mp.plot(
            {
                "x": [1, 2, 1, 2],
                "y": [1, 2, 3, 4],
                "method": ["Model", "Model", "Baseline", "Baseline"],
            }
        )
        p.line(
            "x",
            "y",
            group="method",
            references={"Model": mp.Reference(href=PAPER_A)},
        )
        p.scatter("x", "y", label="Model")
        return p.scatter("x", "y", label="Baseline", href=PAPER_B)

    assert _svg_legend_entries(_save(plot, tmp_path, "fig.svg")) == [
        ("Model", PAPER_A),
        ("Baseline", None),
        ("Model", None),
        ("Baseline", PAPER_B),
    ]


def _native_reference_plot(kind):
    p = mp.plot(
        {
            "x": [1, 2, 3, 4],
            "y": [2, 3, 3, 4],
            "low": [1, 2, 2, 3],
            "err": [0.2] * 4,
            "method": ["Plain", "Plain", "Linked", "Linked"],
        }
    )

    def draw(**options):
        layer = getattr(p, kind)
        if kind == "band":
            return layer("x", "low", "y", fill={}, **options)
        if kind == "errorbar":
            return layer("x", "y", magnitudes={"y": ["err", "err"]}, **options)
        return layer("x", "y", geometry={}, **options)

    draw(
        group="method",
        hue_order=["Linked", "Absent", "Plain"],
        references={
            "Linked": mp.Reference(citation="groupcite", href=PAPER_A),
            "Absent": mp.Reference(citation="absentcite", href=DOI),
        },
        label="Ignored",
        citation="ignoredcite",
        href="https://example.org/ignored",
    )
    return draw(label="Standalone", citation="layercite", href=PAPER_B)


@needs_tex
@pytest.mark.parametrize("kind", ["bar", "barh", "errorbar", "band"])
def test_pgf_native_group_references_follow_visible_legend_entries(tmp_path, kind):
    pgf = _save(lambda: _native_reference_plot(kind), tmp_path, "fig.pgf")
    linked = rf"\href{{{PAPER_A}}}{{Linked}}~\figcite{{groupcite}}"
    standalone = rf"\href{{{PAPER_B}}}{{Standalone}}~\figcite{{layercite}}"
    assert pgf.index(linked) < pgf.index("Plain") < pgf.index(standalone)
    assert pgf.count(r"\figcite{") == pgf.count(r"\href{") == 2
    assert "Absent" not in pgf and "Ignored" not in pgf


@pytest.mark.parametrize("kind", ["bar", "barh", "errorbar", "band"])
def test_native_group_references_preserve_svg_links_and_plain_png(tmp_path, kind):
    plot = _native_reference_plot(kind)
    svg = _save(lambda: plot, tmp_path, "fig.svg")
    assert _svg_legend_entries(svg) == [
        ("Linked", PAPER_A),
        ("Plain", None),
        ("Standalone", PAPER_B),
    ]
    fig = mp.save(plot.spec, str(tmp_path / "fig.png"))
    try:
        texts = fig.axes[0].get_legend().get_texts()
        assert [(text.get_text(), text.get_url()) for text in texts] == [
            ("Linked", None),
            ("Plain", None),
            ("Standalone", None),
        ]
    finally:
        plt.close(fig)


@pytest.mark.parametrize("kind", ["bar", "barh", "errorbar", "band"])
def test_native_citation_slots_follow_drawn_groups_not_reserved_levels(kind):
    plot = _native_reference_plot(kind)
    report = plot.lint(visual=True, bib=mp.ReferenceCatalog())
    slots = {
        (issue.layer, issue.group): issue.legend_entry
        for issue in report
        if issue.code == "bib-missing"
    }
    assert slots[0, "Linked"] == 0
    assert slots[0, "Absent"] is None
    assert slots[1, None] == 2


def test_svg_legend_links_follow_handles_in_3d_panels(tmp_path):
    def plot():
        p = mp.plot({"x": [1, 2], "y": [3, 4], "z": [5, 6]}).projection3d()
        p.scatter3d("x", "y", "z", label="Model", href=PAPER_B)
        p.line3d("x", "y", "z", label="Model", href=PAPER_A)
        return p.line3d("x", "y", "z", label="Model")

    assert _svg_legend_entries(_save(plot, tmp_path, "fig.svg")) == [
        ("Model", PAPER_B),
        ("Model", PAPER_A),
        ("Model", None),
    ]


@pytest.mark.parametrize("fmt", ["pgf", "png"])
def test_same_label_links_stay_out_of_non_svg_legend_texts(fmt):
    fig = mp.render(_same_label_plot(PAPER_A, PAPER_B).spec, fmt=fmt)
    try:
        legend = fig.axes[0].get_legend()
        assert legend is not None
        labels = [text.get_text() for text in legend.get_texts()]
        assert [text.get_url() for text in legend.get_texts()] == [None, None]
    finally:
        plt.close(fig)
    if fmt == "pgf":
        # Each entry carries its own href sentinel for the LaTeX pass.
        assert len(set(labels)) == 2
        assert all("Model" in label and label != "Model" for label in labels)
    else:
        assert labels == ["Model", "Model"]


@pytest.mark.parametrize("bad_char", ["\x00", "\x07", "\x1b", "\x1f", "\x7f"])
def test_control_characters_rejected_in_citation_and_href(bad_char):
    p = mp.plot({"x": [1], "y": [1]}).line(
        "x", "y", citation=f"key{bad_char}", href=f"https://x.org/{bad_char}"
    )
    issues = mp.validate(p.spec)
    assert any("citation" in i for i in issues)
    assert any("href" in i for i in issues)


def test_cjk_title_and_legend_with_citation_renders_svg_and_png(tmp_path):
    p = (
        mp.plot({"x": [1, 2, 3], "y": [1, 4, 9]})
        .line("x", "y", label="강건 추정", citation="fischler1981", href=DOI)
        .labels(title="수렴성 분석")
        .title_reference(citation="hartley2003")
    )
    # Filter the expected UserWarning from DejaVu Sans missing Hangul glyphs
    # when saving PNG (SVG writes unicode text directly).
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="Glyph .* missing from font")
        svg = _save(lambda: p, tmp_path, "fig.svg")
        assert "강건 추정" in svg
        assert DOI in svg
        png_path = tmp_path / "fig.png"
        plt.close(mp.save(p.spec, str(png_path)))
        assert png_path.exists()


@needs_tex
def test_citation_macro_can_be_disabled_in_document(tmp_path):
    missing = _missing("tectonic", "tectonic")
    if missing:
        pytest.skip(f"needs {missing}")
    p = mp.plot({"x": [1, 2], "y": [3, 4]}).line(
        "x", "y", label="RANSAC", citation="fischler1981"
    )
    plt.close(mp.save(p.spec, str(tmp_path / "fig.pgf")))
    (tmp_path / "preamble.tex").write_text(r"""
\providecommand{\figcite}[1]{}
\usepackage{hyperref}
""")
    (tmp_path / "paper.tex").write_text(r"""
\documentclass{article}
\usepackage{pgf}
\input{preamble.tex}
\begin{document}
Test document without bibliography numbers.
\begin{figure}\centering
\input{fig.pgf}
\caption{No citations.}
\end{figure}
\end{document}
""")
    _compile_paper(tmp_path, "tectonic", "tectonic")
    text = _pdf_text(tmp_path / "paper.pdf")
    assert "RANSAC" in text
    assert "[1]" not in text


@needs_tex
def test_math_expressions_with_citations_compile_cleanly(tmp_path):
    missing = _missing("tectonic", "tectonic")
    if missing:
        pytest.skip(f"needs {missing}")
    p = (
        mp.plot({"x": [1, 2], "y": [3, 4]})
        .line(
            "x",
            "y",
            label=r"Estimator $\hat{\theta}$",
            citation="fischler1981",
        )
        .labels(title=r"Convergence of $\mathcal{L}(\theta)$")
        .title_reference(citation="hartley2003")
    )
    plt.close(mp.save(p.spec, str(tmp_path / "fig.pgf")))
    (tmp_path / "preamble.tex").write_text(mp.PREAMBLE)
    (tmp_path / "refs.bib").write_text(REFS_BIB)
    (tmp_path / "paper.tex").write_text(r"""
\documentclass{article}
\usepackage{pgf,amsmath,amssymb}
\input{preamble.tex}
\begin{document}
\begin{figure}\centering
\input{fig.pgf}
\caption{Math with citations.}
\end{figure}
\bibliographystyle{plain}
\bibliography{refs}
\end{document}
""")
    _compile_paper(tmp_path, "tectonic", "tectonic")
    text = _pdf_text(tmp_path / "paper.pdf")
    assert "Estimator" in text
    assert "Convergence" in text
    assert "[1]" in text and "[2]" in text


PAPER_TEX = r"""\documentclass[10pt]{article}
\usepackage{pgf}
\input{preamble.tex}
\begin{document}
Robust estimation is standard practice.
\begin{figure}\centering
\input{fig.pgf}
\caption{Errors of two estimators.}
\end{figure}
\bibliographystyle{plain}
\bibliography{refs}
\end{document}
"""

REFS_BIB = """@article{fischler1981, title={Random sample consensus},
  author={Fischler, M and Bolles, R}, journal={CACM}, year={1981}}
@book{hartley2003, title={Multiple View Geometry},
  author={Hartley, R and Zisserman, A}, year={2003}}
"""


PAPER_TEX_BIBLATEX = r"""\documentclass[10pt]{article}
\usepackage{pgf}
\usepackage[backend=biber,style=numeric]{biblatex}
\addbibresource{refs.bib}
\input{preamble.tex}
\begin{document}
Robust estimation is standard practice.
\begin{figure}\centering
\input{fig.pgf}
\caption{Errors of two estimators.}
\end{figure}
\printbibliography
\end{document}
"""


# The doc's own P1-5 guidance: a single (fast, self-contained) engine on
# every commit is enough day to day -- tectonic fetches whatever packages it
# needs on its own, so it's the only combination that ever runs in the main
# CI workflow (see `_missing` below). The other three (real TeX Live engines
# x classic BibTeX vs. modern biblatex/biber) are real, valuable coverage --
# they've caught engine-specific regressions in other TeX-adjacent tools
# before -- but installing a full TeX Live is too slow to justify on every
# push; they're wired up here so a nightly/release workflow *can* run them
# (see .github/workflows/tex-matrix.yml) and simply skip (via `_missing`)
# anywhere those engines aren't installed, exactly like `needs_tex` already
# does for the base .pgf-export tests above.
_TEX_MATRIX = [
    pytest.param("tectonic", "tectonic", id="tectonic"),
    pytest.param("pdflatex", "bibtex", id="pdflatex+bibtex"),
    pytest.param("lualatex", "bibtex", id="lualatex+bibtex"),
    pytest.param("lualatex", "biber", id="lualatex+biblatex"),
]


def _ghostscript() -> str | None:
    """Resolve the real Unix/Windows executable, including TeX Live's shim."""
    for name in ("gs", "gswin64c", "gswin32c", "rungs"):
        executable = shutil.which(name)
        if executable is not None:
            return executable
    return None


def _missing(engine: str, bibtool: str) -> list[str]:
    tools = ["tectonic"] if engine == "tectonic" else [engine, bibtool]
    missing = [t for t in tools if shutil.which(t) is None]
    if _ghostscript() is None:
        missing.append("gs")
    return missing


@pytest.mark.parametrize("available", ["gs", "gswin64c", "gswin32c", "rungs", None])
def test_ghostscript_detection_and_matrix_requirements(monkeypatch, available):
    def which(name):
        if name in {"tectonic", "lualatex", "biber", available}:
            return f"C:/tools/{name}.exe"
        return None

    monkeypatch.setattr(shutil, "which", which)
    expected = None if available is None else f"C:/tools/{available}.exe"
    assert _ghostscript() == expected
    missing = ["gs"] if available is None else []
    assert _missing("tectonic", "tectonic") == missing
    assert _missing("lualatex", "biber") == missing


def test_ghostscript_prefers_standard_name(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda name: f"C:/tools/{name}.exe")
    assert _ghostscript() == "C:/tools/gs.exe"


def _run(cmd: list[str], cwd) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=300)


def _assert_paper_pass(proc, cmd, cwd, phase: str, log_name: str) -> None:
    if proc.returncode == 0:
        return

    def excerpt(text: str, limit: int = 2400) -> str:
        if len(text) <= limit:
            return text
        half = limit // 2
        return f"{text[:half]}\n[... omitted ...]\n{text[-half:]}"

    try:
        with (cwd / log_name).open("rb") as log_file:
            head = log_file.read(4096)
            end = log_file.seek(0, 2)
            if end > len(head):
                log_file.seek(max(len(head), end - 4096))
                head += b"\n[... omitted ...]\n" + log_file.read(4096)
            log = head.decode("utf-8", errors="replace")
    except OSError:
        log = "(not available)"

    first_error = ""
    for stream in (proc.stdout, proc.stderr, log):
        match = re.search(
            r"(?im)^(?:!\s|[^\n]+:\d+:\s|(?:fatal )?error:\s)"
            r"[^\n]*",
            stream,
        )
        if match is not None:
            first_error = stream[match.start() : match.start() + 800].rstrip()
            break
    assert proc.returncode == 0, (
        f"TeX pass {phase}: {' '.join(cmd)} (exit {proc.returncode})\n"
        f"First error context:\n{first_error or '(not found)'}\n"
        f"stdout:\n{excerpt(proc.stdout)}\n"
        f"stderr:\n{excerpt(proc.stderr)}\n"
        f"{log_name}:\n{excerpt(log)}"
    )


def _compile_paper(tmp_path, engine: str, bibtool: str) -> None:
    """Run whichever engine/bibliography-tool pass sequence ``paper.tex``
    actually needs -- each combination has its own real-world compile
    sequence (classic BibTeX interleaves one bibtex pass; biblatex/biber
    needs its own pass instead; tectonic resolves everything in one call).
    """
    if engine == "tectonic":
        cmd = ["tectonic", "--keep-intermediates", "--print", "paper.tex"]
        proc = subprocess.run(
            cmd,
            cwd=tmp_path,
            capture_output=True,
            text=True,
            timeout=600,
        )
        _assert_paper_pass(proc, cmd, tmp_path, "1/1", "paper.log")
        assert "Citation" not in proc.stderr or "undefined" not in proc.stderr
        return
    latex = [
        engine,
        "-interaction=nonstopmode",
        "-halt-on-error",
        "-file-line-error",
        "paper.tex",
    ]
    passes = [latex, [bibtool, "paper"], latex, latex]
    for number, cmd in enumerate(passes, 1):
        proc = _run(cmd, tmp_path)
        log_name = "paper.blg" if number == 2 else "paper.log"
        _assert_paper_pass(proc, cmd, tmp_path, f"{number}/4", log_name)


@needs_tex
@pytest.mark.parametrize("engine,bibtool", _TEX_MATRIX)
def test_exported_pgf_compiles_into_a_real_paper(tmp_path, engine, bibtool):
    """The end-to-end claim: a .pgf figure's citations resolve against the
    *document's* bibliography, producing real numbers in the final PDF --
    across both bibliography conventions (classic BibTeX and biblatex/
    biber) and multiple TeX engines, not just whichever one happens to be
    installed on a given machine.

    Generating the .pgf needs *a* TeX engine (matplotlib measures text with
    it, via ``needs_tex``/``mpl.rcParams["pgf.texsystem"]``) -- independent
    of which engine/bibliography tool then compiles the final paper.
    """
    missing = _missing(engine, bibtool)
    if missing:
        pytest.skip(f"needs {missing} for {engine}+{bibtool}")

    plt.close(mp.save(_plot().spec, str(tmp_path / "fig.pgf")))
    (tmp_path / "preamble.tex").write_text(mp.PREAMBLE, encoding="utf-8")
    (tmp_path / "refs.bib").write_text(REFS_BIB, encoding="utf-8")
    template = PAPER_TEX_BIBLATEX if bibtool == "biber" else PAPER_TEX
    (tmp_path / "paper.tex").write_text(template, encoding="utf-8")

    _compile_paper(tmp_path, engine, bibtool)

    text = _pdf_text(tmp_path / "paper.pdf")
    # the numbers inside the figure are assigned by the document, and are the
    # same ones its References list uses
    assert "RANSAC [1]" in text
    assert "Robust fitting [2]" in text
    # biblatex's default numeric style abbreviates a given name without a
    # following space ("MFischler"), unlike classic BibTeX's plain.bst
    # ("M Fischler") -- a real, expected typographic difference between the
    # two bibliography conventions, not a citation-resolution discrepancy.
    author1, author2 = (
        ("MFischler", "RHartley") if bibtool == "biber" else ("M Fischler", "R Hartley")
    )
    assert f"[1] {author1}" in text and f"[2] {author2}" in text


# LuaLaTeX (and, with some font setups, XeLaTeX) shapes text through real
# OpenType font features, so a common ligature like "fi" can come back from
# the compiled PDF as one Unicode ligature glyph (ﬁ) instead of the two
# separate letters -- observed on a from-scratch Ubuntu TeX Live install,
# not reproduced with this project's other TeX installs, so it's a font/
# platform difference in *how* "fi" is encoded in the output, not a
# citation-resolution discrepancy (the actual claim this test makes).
_LIGATURES = {
    "\ufb00": "ff",
    "\ufb01": "fi",
    "\ufb02": "fl",
    "\ufb03": "ffi",
    "\ufb04": "ffl",
}


def _pdf_text(pdf) -> str:
    """Text of a compiled PDF, whitespace-normalised (ghostscript ships with
    every TeX install, so no extra tooling) and with common ligatures
    expanded back to plain ASCII letters (see ``_LIGATURES``).
    """
    executable = _ghostscript()
    assert executable is not None, "Ghostscript executable unavailable"
    proc = subprocess.run(
        [
            executable,
            "-q",
            "-dNOPAUSE",
            "-dBATCH",
            "-sDEVICE=txtwrite",
            "-sOutputFile=-",
            str(pdf),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    assert proc.returncode == 0, proc.stderr[-3000:]
    text = proc.stdout
    for ligature, expanded in _LIGATURES.items():
        text = text.replace(ligature, expanded)
    return " ".join(text.split())


def test_pdf_text_uses_utf8_independently_of_windows_locale(monkeypatch):
    run = subprocess.run
    payload = "  θ ﬁ\t中文\n".encode()

    def ghostscript_output(cmd, **kwargs):
        assert "-sDEVICE=txtwrite" in cmd
        kwargs.setdefault("encoding", "cp949")
        return run(
            [sys.executable, "-c", f"import sys; sys.stdout.buffer.write({payload!r})"],
            **kwargs,
        )

    monkeypatch.setattr(shutil, "which", lambda name: "gs")
    monkeypatch.setattr(subprocess, "run", ghostscript_output)
    assert _pdf_text("paper.pdf") == "θ fi 中文"


def _native_paper_links(pdf):
    """Inspect these uncompressed LuaLaTeX papers, not arbitrary PDFs.

    Resolve page -> annotation -> action references, including shared URI
    actions. Native xref offsets avoid interpreting embedded font streams.
    """
    import re

    trailer = re.search(rb"startxref\s+(\d+)\s+%%EOF\s*$", pdf)
    assert trailer is not None
    xref = int(trailer.group(1))
    lines = pdf[xref:].splitlines()
    assert lines[0] == b"xref"
    offsets = {}
    index = 1
    while lines[index] != b"trailer":
        first, count = map(int, lines[index].split())
        index += 1
        for number, line in enumerate(lines[index : index + count], first):
            offset, generation, state = line.split()
            if state == b"n":
                offsets[(number, int(generation))] = int(offset)
        index += count
    ordered = sorted(offsets.items(), key=lambda item: item[1])
    objects = {}
    for position, (key, offset) in enumerate(ordered):
        end = ordered[position + 1][1] if position + 1 < len(ordered) else xref
        header, _, body = pdf[offset:end].partition(b"obj")
        assert tuple(map(int, header.split())) == key
        objects[key] = body.rsplit(b"endobj", 1)[0].strip()

    def resolve(value):
        seen = set()
        while match := re.fullmatch(rb"(\d+)\s+(\d+)\s+R", value.strip()):
            key = tuple(map(int, match.groups()))
            assert key not in seen
            seen.add(key)
            value = objects[key]
        return value

    links = []
    reference = rb"\d+\s+\d+\s+R"
    for page in objects.values():
        if not re.search(rb"/Type\s*/Page\b", page):
            continue
        annotations = re.search(rb"/Annots\s*(\[[^\]]*\]|" + reference + rb")", page)
        if annotations is None:
            continue
        array = resolve(annotations.group(1))
        for reference_value in re.findall(reference, array):
            annotation = resolve(reference_value)
            if not re.search(rb"/Subtype\s*/Link\b", annotation):
                continue
            action = re.search(rb"/A\s*(<<.*?>>|" + reference + rb")", annotation)
            assert action is not None
            action_value = resolve(action.group(1))
            if not re.search(rb"/S\s*/URI\b", action_value):
                continue
            uri = re.search(
                rb"/URI\s*(\((?:\\.|[^\\)])*\)|" + reference + rb")", action_value
            )
            rectangle = re.search(rb"/Rect\s*\[([^\]]*)\]", annotation)
            assert uri is not None and rectangle is not None
            literal = resolve(uri.group(1))
            assert literal.startswith(b"(") and literal.endswith(b")")
            url = re.sub(rb"\\([\\()])", rb"\1", literal[1:-1]).decode("utf-8")
            links.append((url, tuple(map(float, rectangle.group(1).split()))))
    return links


@pytest.mark.skipif(
    bool(_missing("lualatex", "bibtex")),
    reason="native multiline reference compilation needs LuaLaTeX/BibTeX/Ghostscript",
)
@pytest.mark.parametrize(
    "title",
    [
        "Scientific reference Σ²\nOriginal observations",
        "Scientific reference Σ² with original observations and deliberately "
        "long descriptive wording that wraps on the finite figure canvas",
    ],
    ids=["explicit-newline", "native-autowrap"],
)
def test_multiline_references_compile_with_one_citation_and_real_links(tmp_path, title):
    from pathlib import Path

    from matplotlib import font_manager

    contrast = "https://example.org/observed-cohort"
    title_href = "https://example.org/wrapped-title"
    plot = (
        mp.plot({"x": [1, 2, 3], "y": [1, 4, 9]})
        .size(4, 5)
        .line(
            "x",
            "y",
            label="Observed\ncohort",
            citation="fischler1981",
            href=DOI,
        )
        .line("x", "y", label="Href-only\ncontrast", href=contrast)
        .line("x", "y", label="Citation only", citation="hartley2003")
        .line(
            "x",
            "y",
            label="Single-line reference",
            citation="fischler1981",
            href=DOI,
        )
        .labels(title=title)
        .title_reference(citation="hartley2003", href=title_href)
        .reference_style(measure_text="(Author, 2025)")
        .legend(location="outside bottom")
    )
    original = plot.to_json()
    fontdir = Path(font_manager.findfont("DejaVu Sans")).parent.as_posix() + "/"
    fonts = (
        "\\usepackage{fontspec}\n"
        rf"\setsansfont{{DejaVuSans.ttf}}[Path={fontdir}]"
        "\n"
        rf"\setmainfont{{DejaVuSerif.ttf}}[Path={fontdir}]"
        "\n"
    )
    with matplotlib.rc_context(
        {"pgf.texsystem": "lualatex", "pgf.rcfonts": False, "pgf.preamble": fonts}
    ):
        plt.close(plot.save(str(tmp_path / "fig.pgf")))
    assert plot.to_json() == original
    (tmp_path / "preamble.tex").write_text(mp.PREAMBLE, encoding="utf-8")
    (tmp_path / "refs.bib").write_text(REFS_BIB, encoding="utf-8")
    (tmp_path / "paper.tex").write_text(
        "\\documentclass{article}\n"
        "\\pdfvariable objcompresslevel=0\n"
        "\\usepackage[paperwidth=7in,paperheight=9in,margin=.5in]{geometry}\n"
        "\\usepackage{pgf}\n"
        "\\def\\mathdefault#1{#1}\n"
        # Font paths can contain underscores (for example in uv's cache).
        # Read the paths before the underscore package changes their catcode.
        + fonts
        + "\\usepackage[strings]{underscore}\n\\input{preamble.tex}\n"
        "\\newcounter{figurecitations}\n"
        "\\renewcommand{\\figcite}[1]{\\stepcounter{figurecitations}\\cite{#1}}\n"
        "\\begin{document}\n"
        "\\input{fig.pgf}\n"
        "\\typeout{FIGURE-CITATIONS:\\arabic{figurecitations}}\n"
        "Glyph check: Σ ².\n"
        "\\bibliographystyle{plain}\\bibliography{refs}\n"
        "\\end{document}\n",
        encoding="utf-8",
    )
    _compile_paper(tmp_path, "lualatex", "bibtex")
    text = _pdf_text(tmp_path / "paper.pdf")
    assert " ".join(title.split()) in text
    assert "Observed cohort" in text and "Href-only contrast" in text
    assert "Single-line reference" in text and "Citation only" in text
    assert "(Author, 2025)" not in text
    assert "Σ" in text and "²" in text and "[1]" in text and "[2]" in text
    log = (tmp_path / "paper.log").read_text(encoding="utf-8")
    assert "FIGURE-CITATIONS:4" in log
    assert "Missing character" not in log
    pdf = (tmp_path / "paper.pdf").read_bytes()
    assert b"/URI" in pdf
    assert DOI.encode() in pdf and contrast.encode() in pdf
    title_links = [rect for url, rect in _native_paper_links(pdf) if url == title_href]
    assert len(title_links) >= 2
    assert all(x1 > x0 and y1 > y0 for x0, y0, x1, y1 in title_links)
    # Distinct actual link rectangles at different native baselines prove that
    # wrapping retained clickable coverage, even if URI actions are deduplicated.
    assert len({round((rect[1] + rect[3]) / 2, 6) for rect in title_links}) >= 2
